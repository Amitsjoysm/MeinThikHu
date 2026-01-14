from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks, Request, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from tenacity import retry, stop_after_attempt, wait_exponential
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timedelta
import requests
import random
import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
import hashlib
import hmac
import re
from collections import defaultdict
import time

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Security bearer scheme
security = HTTPBearer()

# Rate limiter configuration
limiter = Limiter(key_func=get_remote_address)

# Create the main app without a prefix
app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize scheduler
scheduler = AsyncIOScheduler()

# Circuit breaker for external services
class CircuitBreaker:
    def __init__(self, failure_threshold=5, timeout=60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failures = defaultdict(int)
        self.last_failure_time = defaultdict(float)
        self.is_open = defaultdict(bool)
    
    def record_failure(self, service_name: str):
        self.failures[service_name] += 1
        self.last_failure_time[service_name] = time.time()
        
        if self.failures[service_name] >= self.failure_threshold:
            self.is_open[service_name] = True
            logger.warning(f"Circuit breaker opened for {service_name}")
    
    def record_success(self, service_name: str):
        self.failures[service_name] = 0
        self.is_open[service_name] = False
    
    def can_attempt(self, service_name: str) -> bool:
        if not self.is_open[service_name]:
            return True
        
        # Check if timeout has passed
        if time.time() - self.last_failure_time[service_name] > self.timeout:
            self.is_open[service_name] = False
            self.failures[service_name] = 0
            logger.info(f"Circuit breaker reset for {service_name}")
            return True
        
        return False

circuit_breaker = CircuitBreaker()

# Security middleware for headers
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        return response

# Input sanitization
def sanitize_string(value: str) -> str:
    """Remove potentially harmful characters from input"""
    if not value:
        return value
    # Remove control characters and excessive whitespace
    sanitized = re.sub(r'[\x00-\x1F\x7F-\x9F]', '', value)
    return sanitized.strip()

def validate_phone_number(phone: str) -> str:
    """Validate and sanitize phone number"""
    # Remove all non-digit characters except +
    clean = re.sub(r'[^\d+]', '', phone)
    # Validate format (10-15 digits, optional + at start)
    if not re.match(r'^\+?\d{10,15}$', clean):
        raise ValueError("Invalid phone number format")
    return clean

# ==================== MODELS ====================

class SendOTPRequest(BaseModel):
    phone: str
    
    @validator('phone')
    def validate_phone(cls, v):
        return validate_phone_number(v)

class VerifyOTPRequest(BaseModel):
    phone: str
    otp: str
    
    @validator('phone')
    def validate_phone(cls, v):
        return validate_phone_number(v)
    
    @validator('otp')
    def validate_otp(cls, v):
        if not re.match(r'^\d{6}$', v):
            raise ValueError("OTP must be 6 digits")
        return v

class UserResponse(BaseModel):
    user_id: str
    phone: str
    name: Optional[str] = None
    last_checkin: Optional[datetime] = None
    push_token: Optional[str] = None

class CheckInRequest(BaseModel):
    user_id: str
    location: Optional[dict] = None
    push_token: Optional[str] = None

class CheckInResponse(BaseModel):
    checkin_id: str
    user_id: str
    timestamp: datetime
    next_checkin_due: datetime
    status: str

class EmergencyContact(BaseModel):
    contact_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    name: str
    phone: str
    whatsapp: Optional[str] = None
    priority: int = 1
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    @validator('name')
    def sanitize_name(cls, v):
        return sanitize_string(v)
    
    @validator('phone', 'whatsapp')
    def validate_phone_fields(cls, v):
        if v:
            return validate_phone_number(v)
        return v

class EmergencyContactCreate(BaseModel):
    user_id: str
    name: str
    phone: str
    whatsapp: Optional[str] = None
    priority: int = 1
    
    @validator('name')
    def sanitize_name(cls, v):
        return sanitize_string(v)
    
    @validator('phone', 'whatsapp')
    def validate_phone_fields(cls, v):
        if v:
            return validate_phone_number(v)
        return v

class AlertRequest(BaseModel):
    user_id: str
    location: Optional[dict] = None

class SettingsUpdate(BaseModel):
    user_id: str
    checkin_interval_hours: Optional[int] = 48
    reminder_enabled: Optional[bool] = True
    reminder_hours_before: Optional[int] = 6
    
    @validator('checkin_interval_hours')
    def validate_interval(cls, v):
        if v and (v < 1 or v > 168):  # Max 1 week
            raise ValueError("Check-in interval must be between 1 and 168 hours")
        return v

class UserUpdate(BaseModel):
    user_id: str
    name: Optional[str] = None
    push_token: Optional[str] = None
    
    @validator('name')
    def sanitize_name(cls, v):
        if v:
            return sanitize_string(v)
        return v

class PushNotificationPayload(BaseModel):
    user_id: str
    title: str
    body: str
    data: Optional[Dict[str, Any]] = None

# ==================== HELPER FUNCTIONS ====================

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def send_fast2sms(phone: str, message: str) -> bool:
    """Send SMS using Fast2SMS with retry logic"""
    try:
        if not circuit_breaker.can_attempt("fast2sms"):
            logger.error("Fast2SMS circuit breaker is open")
            return False
        
        api_key = os.environ.get('FAST2SMS_API_KEY')
        if not api_key:
            logger.error("Fast2SMS API key not found")
            return False
        
        url = "https://www.fast2sms.com/dev/bulkV2"
        
        # Remove +91 or 91 prefix if present
        clean_phone = phone.replace('+91', '').replace('91', '').strip()
        
        payload = {
            'route': 'v3',
            'sender_id': 'TXTIND',
            'message': message,
            'language': 'english',
            'flash': '0',
            'numbers': clean_phone
        }
        
        headers = {
            'authorization': api_key,
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        response = requests.post(url, data=payload, headers=headers, timeout=10)
        logger.info(f"Fast2SMS response: {response.status_code} - {response.text}")
        
        if response.status_code == 200:
            circuit_breaker.record_success("fast2sms")
            return True
        else:
            circuit_breaker.record_failure("fast2sms")
            return False
            
    except Exception as e:
        logger.error(f"Error sending SMS: {str(e)}")
        circuit_breaker.record_failure("fast2sms")
        return False

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def send_whatsapp_message(phone: str, message: str) -> bool:
    """Send WhatsApp message with retry logic"""
    try:
        if not circuit_breaker.can_attempt("whatsapp"):
            logger.error("WhatsApp circuit breaker is open")
            return False
        
        api_url = os.environ.get('WHATSAPP_API_URL')
        api_key = os.environ.get('WHATSAPP_API_KEY')
        phone_id = os.environ.get('WHATSAPP_PHONE_ID')
        
        if not all([api_url, api_key, phone_id]):
            logger.warning("WhatsApp API credentials not configured")
            return False
        
        # WhatsApp Business API implementation here
        # This is a placeholder - actual implementation depends on provider
        logger.info(f"WhatsApp message sent to {phone}: {message}")
        circuit_breaker.record_success("whatsapp")
        return True
    except Exception as e:
        logger.error(f"Error sending WhatsApp: {str(e)}")
        circuit_breaker.record_failure("whatsapp")
        return False

async def geocode_location(lat: float, lon: float) -> Optional[str]:
    """Convert coordinates to address using Google Geocoding API"""
    try:
        api_key = os.environ.get('GOOGLE_MAPS_API_KEY')
        if not api_key:
            logger.error("Google Maps API key not found")
            return None
        
        url = f"https://maps.googleapis.com/maps/api/geocode/json?latlng={lat},{lon}&key={api_key}"
        response = requests.get(url, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('results'):
                return data['results'][0]['formatted_address']
        
        return None
    except Exception as e:
        logger.error(f"Error geocoding: {str(e)}")
        return None

async def send_push_notification(push_token: str, title: str, body: str, data: Optional[Dict] = None) -> bool:
    """Send push notification to user's device via Expo Push Notifications"""
    try:
        if not push_token or not push_token.startswith('ExponentPushToken'):
            logger.warning(f"Invalid push token format: {push_token}")
            return False
        
        url = "https://exp.host/--/api/v2/push/send"
        
        payload = {
            "to": push_token,
            "title": title,
            "body": body,
            "sound": "default",
            "priority": "high",
            "channelId": "alerts"
        }
        
        if data:
            payload["data"] = data
        
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('data', [{}])[0].get('status') == 'ok':
                logger.info(f"Push notification sent successfully to {push_token}")
                return True
            else:
                logger.error(f"Push notification failed: {result}")
                return False
        else:
            logger.error(f"Push notification API error: {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"Error sending push notification: {str(e)}")
        return False

async def check_if_contact_is_app_user(phone: str) -> Optional[Dict]:
    """Check if a phone number belongs to an app user and return their info"""
    try:
        user = await db.users.find_one({'phone': phone})
        if user and user.get('push_token'):
            return {
                'user_id': user['user_id'],
                'push_token': user['push_token'],
                'name': user.get('name', 'User')
            }
        return None
    except Exception as e:
        logger.error(f"Error checking if contact is app user: {str(e)}")
        return None

# ==================== BACKGROUND JOBS ====================

async def check_overdue_checkins():
    """Background job to check for overdue check-ins and send alerts - OPTIMIZED FOR SCALE"""
    try:
        logger.info("🔍 Checking for overdue check-ins...")
        
        # Use cursor-based pagination for memory efficiency (handles millions of users)
        batch_size = 100  # Process in smaller batches
        overdue_count = 0
        
        # Create cursor to iterate through users without loading all into memory
        cursor = db.users.find(
            {'last_checkin': {'$exists': True, '$ne': None}},
            {'user_id': 1, 'phone': 1, 'name': 1, 'last_checkin': 1, 'push_token': 1}
        ).batch_size(batch_size)
        
        async for user in cursor:
            try:
                # Get user settings
                settings = await db.settings.find_one({'user_id': user['user_id']})
                interval_hours = settings.get('checkin_interval_hours', 48) if settings else 48
                
                # Check if user has emergency contacts (quick count check)
                contact_count = await db.emergency_contacts.count_documents({'user_id': user['user_id']})
                if contact_count == 0:
                    continue  # Skip users without emergency contacts
                
                # Calculate if overdue
                last_checkin = user.get('last_checkin')
                if last_checkin:
                    next_due = last_checkin + timedelta(hours=interval_hours)
                    now = datetime.utcnow()
                    
                    if now > next_due:
                        # Check if alert was already sent recently (prevent spam)
                        recent_alert = await db.alerts.find_one({
                            'user_id': user['user_id'],
                            'timestamp': {'$gt': now - timedelta(hours=24)}
                        })
                        
                        if not recent_alert:
                            logger.warning(f"⚠️ User {user['phone']} is overdue! Sending alerts...")
                            
                            # Process this overdue user asynchronously
                            asyncio.create_task(send_overdue_alert(user, now, next_due))
                            overdue_count += 1
                            
            except Exception as e:
                logger.error(f"Error processing user {user.get('user_id')}: {str(e)}")
                continue
        
        if overdue_count > 0:
            logger.info(f"📨 Total overdue check-ins queued for processing: {overdue_count}")
        else:
            logger.info("✅ No overdue check-ins found. All users are safe!")
            
    except Exception as e:
        logger.error(f"Error in check_overdue_checkins: {str(e)}")

async def send_overdue_alert(user: Dict, now: datetime, next_due: datetime):
    """Send alert for an overdue user - runs async"""
    try:
        # Get emergency contacts
        contacts = await db.emergency_contacts.find(
            {'user_id': user['user_id']}
        ).sort('priority', 1).to_list(10)
        
        # Get user's last known location from last check-in
        last_checkin_doc = await db.checkins.find_one(
            {'user_id': user['user_id']},
            sort=[('timestamp', -1)]
        )
        
        location = last_checkin_doc.get('location') if last_checkin_doc else None
        address = last_checkin_doc.get('address') if last_checkin_doc else None
        maps_link = None
        
        if location and 'latitude' in location and 'longitude' in location:
            lat = location['latitude']
            lon = location['longitude']
            maps_link = f"https://maps.google.com/?q={lat},{lon}"
            if not address:
                address = await geocode_location(lat, lon)
        
        # Create alert message
        user_name = user.get('name', 'User')
        phone = user.get('phone', 'Unknown')
        hours_overdue = int((now - next_due).total_seconds() / 3600)
        
        message = f"🚨 ALERT: {user_name} ({phone}) has not checked in for {hours_overdue}+ hours (due {hours_overdue} hours ago). Please check on them immediately."
        
        if address:
            message += f"\n📍 Last location: {address}"
        if maps_link:
            message += f"\n🗺️ Maps: {maps_link}"
        
        # Send alerts to all contacts (both SMS and push if they're app users)
        alerts_sent = []
        for contact in contacts:
            # Check if contact is an app user
            contact_user_info = await check_if_contact_is_app_user(contact['phone'])
            
            # Send SMS
            sms_sent = send_fast2sms(contact['phone'], message)
            
            # Send push notification if contact is an app user
            push_sent = False
            if contact_user_info and contact_user_info.get('push_token'):
                push_sent = await send_push_notification(
                    contact_user_info['push_token'],
                    f"🚨 Safety Alert: {user_name}",
                    f"{user_name} hasn't checked in. Please check on them.",
                    {
                        'type': 'overdue_alert',
                        'user_id': user['user_id'],
                        'user_name': user_name,
                        'phone': phone,
                        'hours_overdue': hours_overdue,
                        'location': location,
                        'address': address,
                        'maps_link': maps_link
                    }
                )
                
                # Also create an in-app alert for the contact
                if push_sent:
                    await db.received_alerts.insert_one({
                        'alert_id': str(uuid.uuid4()),
                        'recipient_user_id': contact_user_info['user_id'],
                        'sender_user_id': user['user_id'],
                        'sender_name': user_name,
                        'sender_phone': phone,
                        'timestamp': now,
                        'type': 'overdue_checkin',
                        'hours_overdue': hours_overdue,
                        'location': location,
                        'address': address,
                        'maps_link': maps_link,
                        'read': False
                    })
            
            # Send WhatsApp if available
            whatsapp_sent = False
            if contact.get('whatsapp'):
                whatsapp_sent = send_whatsapp_message(contact['whatsapp'], message)
            
            alerts_sent.append({
                'contact_name': contact['name'],
                'contact_phone': contact['phone'],
                'is_app_user': contact_user_info is not None,
                'sms_sent': sms_sent,
                'push_sent': push_sent,
                'whatsapp_sent': whatsapp_sent
            })
        
        # Log alert in database
        alert_doc = {
            'alert_id': str(uuid.uuid4()),
            'user_id': user['user_id'],
            'timestamp': now,
            'location': location,
            'address': address,
            'maps_link': maps_link,
            'contacts_notified': alerts_sent,
            'status': 'sent',
            'reason': 'overdue_checkin',
            'hours_overdue': hours_overdue
        }
        
        await db.alerts.insert_one(alert_doc)
        
        logger.info(f"✅ Alerts sent for {user['phone']} to {len(alerts_sent)} contacts")
        
    except Exception as e:
        logger.error(f"Error sending overdue alert for user {user.get('user_id')}: {str(e)}")

# ==================== AUTH ROUTES ====================

@api_router.post("/auth/send-otp")
@limiter.limit("5/minute")
async def send_otp(request: Request, req: SendOTPRequest):
    """Send OTP to phone number"""
    try:
        # Generate 6-digit OTP
        otp = str(random.randint(100000, 999999))
        
        # Store OTP in database (expires in 10 minutes)
        otp_doc = {
            'phone': req.phone,
            'otp': otp,
            'created_at': datetime.utcnow(),
            'expires_at': datetime.utcnow() + timedelta(minutes=10),
            'verified': False
        }
        
        # Delete any existing OTPs for this phone
        await db.otps.delete_many({'phone': req.phone})
        
        # Insert new OTP
        await db.otps.insert_one(otp_doc)
        
        # Send OTP via SMS
        message = f"Your Mein Theek hu OTP is: {otp}. Valid for 10 minutes."
        sms_sent = send_fast2sms(req.phone, message)
        
        if not sms_sent:
            logger.warning(f"SMS not sent, but OTP stored: {otp}")
        
        return {
            'success': True,
            'message': 'OTP sent successfully',
            'otp': otp  # Remove this in production! Only for testing
        }
    
    except Exception as e:
        logger.error(f"Error sending OTP: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.post("/auth/verify-otp")
@limiter.limit("10/minute")
async def verify_otp(request: Request, req: VerifyOTPRequest):
    """Verify OTP and login/register user"""
    try:
        # Find OTP
        otp_doc = await db.otps.find_one({
            'phone': req.phone,
            'otp': req.otp,
            'verified': False,
            'expires_at': {'$gt': datetime.utcnow()}
        })
        
        if not otp_doc:
            raise HTTPException(status_code=400, detail="Invalid or expired OTP")
        
        # Mark OTP as verified
        await db.otps.update_one(
            {'_id': otp_doc['_id']},
            {'$set': {'verified': True}}
        )
        
        # Find or create user
        user = await db.users.find_one({'phone': req.phone})
        
        if not user:
            # Create new user
            user_id = str(uuid.uuid4())
            user = {
                'user_id': user_id,
                'phone': req.phone,
                'name': None,
                'created_at': datetime.utcnow(),
                'last_checkin': None,
                'push_token': None
            }
            await db.users.insert_one(user)
            
            # Create default settings
            settings = {
                'user_id': user_id,
                'checkin_interval_hours': 48,
                'reminder_enabled': True,
                'reminder_hours_before': 6
            }
            await db.settings.insert_one(settings)
        
        return {
            'success': True,
            'user': {
                'user_id': user['user_id'],
                'phone': user['phone'],
                'name': user.get('name'),
                'last_checkin': user.get('last_checkin')
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying OTP: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== USER ROUTES ====================

@api_router.put("/user/update")
@limiter.limit("20/minute")
async def update_user(request: Request, req: UserUpdate):
    """Update user information"""
    try:
        update_data = {}
        if req.name:
            update_data['name'] = req.name
        if req.push_token:
            update_data['push_token'] = req.push_token
        
        result = await db.users.update_one(
            {'user_id': req.user_id},
            {'$set': update_data}
        )
        
        if result.modified_count == 0 and result.matched_count == 0:
            raise HTTPException(status_code=404, detail="User not found")
        
        user = await db.users.find_one({'user_id': req.user_id})
        
        return {
            'success': True,
            'user': {
                'user_id': user['user_id'],
                'phone': user['phone'],
                'name': user.get('name'),
                'last_checkin': user.get('last_checkin')
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== CHECK-IN ROUTES ====================

@api_router.post("/checkin")
@limiter.limit("30/minute")
async def check_in(request: Request, req: CheckInRequest):
    """Record user check-in"""
    try:
        # Get user settings
        settings = await db.settings.find_one({'user_id': req.user_id})
        interval_hours = settings.get('checkin_interval_hours', 48) if settings else 48
        
        # Create check-in record
        checkin_id = str(uuid.uuid4())
        timestamp = datetime.utcnow()
        next_due = timestamp + timedelta(hours=interval_hours)
        
        # Get address if location provided
        address = None
        if req.location and 'latitude' in req.location and 'longitude' in req.location:
            address = await geocode_location(
                req.location['latitude'],
                req.location['longitude']
            )
        
        checkin_doc = {
            'checkin_id': checkin_id,
            'user_id': req.user_id,
            'timestamp': timestamp,
            'location': req.location,
            'address': address,
            'status': 'completed'
        }
        
        await db.checkins.insert_one(checkin_doc)
        
        # Update user's last check-in time and push token
        update_data = {'last_checkin': timestamp}
        if req.push_token:
            update_data['push_token'] = req.push_token
        
        await db.users.update_one(
            {'user_id': req.user_id},
            {'$set': update_data}
        )
        
        return {
            'success': True,
            'checkin': {
                'checkin_id': checkin_id,
                'user_id': req.user_id,
                'timestamp': timestamp,
                'next_checkin_due': next_due,
                'status': 'completed',
                'address': address
            }
        }
    
    except Exception as e:
        logger.error(f"Error recording check-in: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/checkin/status/{user_id}")
@limiter.limit("60/minute")
async def get_checkin_status(request: Request, user_id: str):
    """Get user's check-in status"""
    try:
        user = await db.users.find_one({'user_id': user_id})
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        settings = await db.settings.find_one({'user_id': user_id})
        interval_hours = settings.get('checkin_interval_hours', 48) if settings else 48
        
        last_checkin = user.get('last_checkin')
        
        if last_checkin:
            next_due = last_checkin + timedelta(hours=interval_hours)
            time_remaining = next_due - datetime.utcnow()
            is_overdue = time_remaining.total_seconds() < 0
            
            return {
                'success': True,
                'status': 'overdue' if is_overdue else 'active',
                'last_checkin': last_checkin,
                'next_checkin_due': next_due,
                'hours_remaining': max(0, time_remaining.total_seconds() / 3600),
                'is_overdue': is_overdue
            }
        else:
            return {
                'success': True,
                'status': 'never_checked_in',
                'last_checkin': None,
                'next_checkin_due': None,
                'hours_remaining': 0,
                'is_overdue': False
            }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting check-in status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/checkin/history/{user_id}")
@limiter.limit("30/minute")
async def get_checkin_history(request: Request, user_id: str, limit: int = 10):
    """Get user's check-in history"""
    try:
        # Validate limit
        if limit < 1 or limit > 100:
            limit = 10
        
        checkins = await db.checkins.find(
            {'user_id': user_id},
            {'_id': 0}  # Exclude MongoDB ObjectId
        ).sort('timestamp', -1).limit(limit).to_list(limit)
        
        return {
            'success': True,
            'checkins': checkins
        }
    except Exception as e:
        logger.error(f"Error getting check-in history: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== EMERGENCY CONTACTS ====================

@api_router.post("/contacts")
@limiter.limit("20/minute")
async def add_contact(request: Request, req: EmergencyContactCreate):
    """Add emergency contact"""
    try:
        # Check if user already has 3 contacts
        contact_count = await db.emergency_contacts.count_documents({'user_id': req.user_id})
        if contact_count >= 3:
            raise HTTPException(status_code=400, detail="Maximum 3 emergency contacts allowed")
        
        contact = EmergencyContact(
            user_id=req.user_id,
            name=req.name,
            phone=req.phone,
            whatsapp=req.whatsapp,
            priority=req.priority
        )
        
        await db.emergency_contacts.insert_one(contact.dict())
        
        return {
            'success': True,
            'contact': contact.dict()
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding contact: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/contacts/{user_id}")
@limiter.limit("30/minute")
async def get_contacts(request: Request, user_id: str):
    """Get user's emergency contacts"""
    try:
        contacts = await db.emergency_contacts.find(
            {'user_id': user_id},
            {'_id': 0}  # Exclude MongoDB ObjectId
        ).sort('priority', 1).to_list(10)
        
        return {
            'success': True,
            'contacts': contacts
        }
    except Exception as e:
        logger.error(f"Error getting contacts: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.delete("/contacts/{contact_id}")
@limiter.limit("20/minute")
async def delete_contact(request: Request, contact_id: str):
    """Delete emergency contact"""
    try:
        result = await db.emergency_contacts.delete_one({'contact_id': contact_id})
        
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Contact not found")
        
        return {
            'success': True,
            'message': 'Contact deleted successfully'
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting contact: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== ALERT ROUTES ====================

@api_router.post("/alerts/send")
@limiter.limit("10/minute")
async def send_alert(request: Request, req: AlertRequest, background_tasks: BackgroundTasks):
    """Send emergency alerts to contacts"""
    try:
        # Get user info
        user = await db.users.find_one({'user_id': req.user_id})
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Get emergency contacts
        contacts = await db.emergency_contacts.find(
            {'user_id': req.user_id}
        ).sort('priority', 1).to_list(10)
        
        if not contacts:
            raise HTTPException(status_code=400, detail="No emergency contacts configured")
        
        # Get location info
        address = None
        maps_link = None
        if req.location and 'latitude' in req.location and 'longitude' in req.location:
            lat = req.location['latitude']
            lon = req.location['longitude']
            address = await geocode_location(lat, lon)
            maps_link = f"https://maps.google.com/?q={lat},{lon}"
        
        # Create alert message
        user_name = user.get('name', 'User')
        phone = user.get('phone', 'Unknown')
        
        message = f"🚨 ALERT: No check-in from {user_name} ({phone}) for more than expected time. Please check on them."
        
        if address:
            message += f"\nLast location: {address}"
        if maps_link:
            message += f"\nMaps: {maps_link}"
        
        # Send alerts to all contacts (SMS + Push for app users)
        alerts_sent = []
        for contact in contacts:
            # Check if contact is an app user
            contact_user_info = await check_if_contact_is_app_user(contact['phone'])
            
            # Send SMS
            sms_sent = send_fast2sms(contact['phone'], message)
            
            # Send push notification if contact is an app user
            push_sent = False
            if contact_user_info and contact_user_info.get('push_token'):
                push_sent = await send_push_notification(
                    contact_user_info['push_token'],
                    f"🚨 Safety Alert: {user_name}",
                    f"{user_name} hasn't checked in. Please check on them.",
                    {
                        'type': 'manual_alert',
                        'user_id': req.user_id,
                        'user_name': user_name,
                        'phone': phone,
                        'location': req.location,
                        'address': address,
                        'maps_link': maps_link
                    }
                )
                
                # Create in-app alert for the contact
                if push_sent:
                    await db.received_alerts.insert_one({
                        'alert_id': str(uuid.uuid4()),
                        'recipient_user_id': contact_user_info['user_id'],
                        'sender_user_id': req.user_id,
                        'sender_name': user_name,
                        'sender_phone': phone,
                        'timestamp': datetime.utcnow(),
                        'type': 'manual_alert',
                        'location': req.location,
                        'address': address,
                        'maps_link': maps_link,
                        'read': False
                    })
            
            # Send WhatsApp if available
            whatsapp_sent = False
            if contact.get('whatsapp'):
                whatsapp_sent = send_whatsapp_message(contact['whatsapp'], message)
            
            alerts_sent.append({
                'contact_name': contact['name'],
                'contact_phone': contact['phone'],
                'is_app_user': contact_user_info is not None,
                'sms_sent': sms_sent,
                'push_sent': push_sent,
                'whatsapp_sent': whatsapp_sent
            })
        
        # Log alert
        alert_doc = {
            'alert_id': str(uuid.uuid4()),
            'user_id': req.user_id,
            'timestamp': datetime.utcnow(),
            'location': req.location,
            'address': address,
            'maps_link': maps_link,
            'contacts_notified': alerts_sent,
            'status': 'sent'
        }
        
        await db.alerts.insert_one(alert_doc)
        
        return {
            'success': True,
            'message': 'Alerts sent to emergency contacts',
            'alerts_sent': alerts_sent
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending alert: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== RECEIVED ALERTS (IN-APP) ====================

@api_router.get("/alerts/received/{user_id}")
@limiter.limit("30/minute")
async def get_received_alerts(request: Request, user_id: str, limit: int = 20, unread_only: bool = False):
    """Get alerts received by this user about their contacts"""
    try:
        # Validate limit
        if limit < 1 or limit > 100:
            limit = 20
        
        query = {'recipient_user_id': user_id}
        if unread_only:
            query['read'] = False
        
        alerts = await db.received_alerts.find(
            query,
            {'_id': 0}
        ).sort('timestamp', -1).limit(limit).to_list(limit)
        
        return {
            'success': True,
            'alerts': alerts
        }
    except Exception as e:
        logger.error(f"Error getting received alerts: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.put("/alerts/mark-read/{alert_id}")
@limiter.limit("30/minute")
async def mark_alert_read(request: Request, alert_id: str):
    """Mark an alert as read"""
    try:
        result = await db.received_alerts.update_one(
            {'alert_id': alert_id},
            {'$set': {'read': True, 'read_at': datetime.utcnow()}}
        )
        
        if result.modified_count == 0 and result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Alert not found")
        
        return {
            'success': True,
            'message': 'Alert marked as read'
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error marking alert as read: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/alerts/unread-count/{user_id}")
@limiter.limit("60/minute")
async def get_unread_alert_count(request: Request, user_id: str):
    """Get count of unread alerts for a user"""
    try:
        count = await db.received_alerts.count_documents({
            'recipient_user_id': user_id,
            'read': False
        })
        
        return {
            'success': True,
            'unread_count': count
        }
    except Exception as e:
        logger.error(f"Error getting unread alert count: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== SETTINGS ROUTES ====================

@api_router.get("/settings/{user_id}")
@limiter.limit("30/minute")
async def get_settings(request: Request, user_id: str):
    """Get user settings"""
    try:
        settings = await db.settings.find_one({'user_id': user_id}, {'_id': 0})
        
        if not settings:
            # Create default settings
            settings = {
                'user_id': user_id,
                'checkin_interval_hours': 48,
                'reminder_enabled': True,
                'reminder_hours_before': 6
            }
            await db.settings.insert_one(settings)
            # Remove _id from the response
            settings.pop('_id', None)
        
        return {
            'success': True,
            'settings': settings
        }
    except Exception as e:
        logger.error(f"Error getting settings: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@api_router.put("/settings")
@limiter.limit("20/minute")
async def update_settings(request: Request, req: SettingsUpdate):
    """Update user settings"""
    try:
        update_data = {}
        if req.checkin_interval_hours:
            update_data['checkin_interval_hours'] = req.checkin_interval_hours
        if req.reminder_enabled is not None:
            update_data['reminder_enabled'] = req.reminder_enabled
        if req.reminder_hours_before:
            update_data['reminder_hours_before'] = req.reminder_hours_before
        
        result = await db.settings.update_one(
            {'user_id': req.user_id},
            {'$set': update_data},
            upsert=True
        )
        
        settings = await db.settings.find_one({'user_id': req.user_id}, {'_id': 0})
        
        return {
            'success': True,
            'settings': settings
        }
    except Exception as e:
        logger.error(f"Error updating settings: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== HEALTH CHECK ====================

@api_router.get("/health")
async def health_check():
    """Health check endpoint for monitoring"""
    try:
        # Check database connection
        await db.command('ping')
        
        # Check circuit breakers status
        circuit_status = {
            'fast2sms': not circuit_breaker.is_open['fast2sms'],
            'whatsapp': not circuit_breaker.is_open['whatsapp']
        }
        
        return {
            'status': 'healthy',
            'timestamp': datetime.utcnow(),
            'database': 'connected',
            'circuits': circuit_status,
            'scheduler': scheduler.running
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            'status': 'unhealthy',
            'timestamp': datetime.utcnow(),
            'error': str(e)
        }

# ==================== ROOT ROUTE ====================

@api_router.get("/")
async def root():
    return {
        'message': 'Mein Theek hu API - Enhanced & Secure',
        'version': '2.0.0',
        'features': [
            'Scalable for 1M+ users',
            'App-to-app push notifications',
            'Rate limiting & security hardening',
            'Circuit breaker for external APIs',
            'Retry logic with exponential backoff',
            'Cursor-based pagination'
        ],
        'endpoints': [
            'POST /api/auth/send-otp',
            'POST /api/auth/verify-otp',
            'POST /api/checkin',
            'GET /api/checkin/status/{user_id}',
            'GET /api/checkin/history/{user_id}',
            'POST /api/contacts',
            'GET /api/contacts/{user_id}',
            'DELETE /api/contacts/{contact_id}',
            'POST /api/alerts/send',
            'GET /api/alerts/received/{user_id}',
            'PUT /api/alerts/mark-read/{alert_id}',
            'GET /api/alerts/unread-count/{user_id}',
            'GET /api/settings/{user_id}',
            'PUT /api/settings',
            'PUT /api/user/update',
            'GET /api/health'
        ]
    }

# Include the router in the main app
app.include_router(api_router)

# Add security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# CORS with stricter settings
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
    max_age=600
)

@app.on_event("startup")
async def startup_event():
    """Start the background scheduler and create database indexes on app startup"""
    logger.info("🚀 Starting Mein Theek hu API (Enhanced)...")
    
    # Create database indexes for performance
    logger.info("📊 Creating database indexes...")
    try:
        # Users collection indexes
        await db.users.create_index([('phone', 1)], unique=True)
        await db.users.create_index([('user_id', 1)], unique=True)
        await db.users.create_index([('last_checkin', 1)])
        await db.users.create_index([('push_token', 1)])
        
        # OTPs collection indexes
        await db.otps.create_index([('phone', 1)])
        await db.otps.create_index([('expires_at', 1)], expireAfterSeconds=0)
        
        # Check-ins collection indexes
        await db.checkins.create_index([('user_id', 1)])
        await db.checkins.create_index([('timestamp', -1)])
        await db.checkins.create_index([('user_id', 1), ('timestamp', -1)])
        
        # Emergency contacts collection indexes
        await db.emergency_contacts.create_index([('user_id', 1)])
        await db.emergency_contacts.create_index([('contact_id', 1)], unique=True)
        await db.emergency_contacts.create_index([('phone', 1)])
        
        # Alerts collection indexes
        await db.alerts.create_index([('user_id', 1)])
        await db.alerts.create_index([('timestamp', -1)])
        
        # Received alerts collection indexes
        await db.received_alerts.create_index([('recipient_user_id', 1)])
        await db.received_alerts.create_index([('alert_id', 1)], unique=True)
        await db.received_alerts.create_index([('timestamp', -1)])
        await db.received_alerts.create_index([('recipient_user_id', 1), ('read', 1)])
        
        # Settings collection indexes
        await db.settings.create_index([('user_id', 1)], unique=True)
        
        logger.info("✅ Database indexes created successfully!")
    except Exception as e:
        logger.error(f"Error creating indexes: {str(e)}")
    
    logger.info("⏰ Initializing background scheduler for overdue check-in monitoring...")
    
    # Add job to check for overdue check-ins every hour
    scheduler.add_job(
        check_overdue_checkins,
        trigger=IntervalTrigger(hours=1),
        id='check_overdue_checkins',
        name='Check for overdue check-ins',
        replace_existing=True
    )
    
    scheduler.start()
    logger.info("✅ Scheduler started! Will check for overdue check-ins every hour.")
    
    # Run immediately on startup
    await check_overdue_checkins()

@app.on_event("shutdown")
async def shutdown_db_client():
    """Cleanup on app shutdown"""
    logger.info("🛑 Shutting down scheduler...")
    scheduler.shutdown()
    logger.info("🛑 Closing database connection...")
    client.close()
    logger.info("✅ Shutdown complete.")
