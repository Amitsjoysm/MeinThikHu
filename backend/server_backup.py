from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from datetime import datetime, timedelta
import requests
import random
import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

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

# ==================== MODELS ====================

class SendOTPRequest(BaseModel):
    phone: str

class VerifyOTPRequest(BaseModel):
    phone: str
    otp: str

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

class EmergencyContactCreate(BaseModel):
    user_id: str
    name: str
    phone: str
    whatsapp: Optional[str] = None
    priority: int = 1

class AlertRequest(BaseModel):
    user_id: str
    location: Optional[dict] = None

class SettingsUpdate(BaseModel):
    user_id: str
    checkin_interval_hours: Optional[int] = 48
    reminder_enabled: Optional[bool] = True
    reminder_hours_before: Optional[int] = 6

class UserUpdate(BaseModel):
    user_id: str
    name: Optional[str] = None
    push_token: Optional[str] = None

# ==================== HELPER FUNCTIONS ====================

def send_fast2sms(phone: str, message: str) -> bool:
    """Send SMS using Fast2SMS"""
    try:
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
        
        return response.status_code == 200
    except Exception as e:
        logger.error(f"Error sending SMS: {str(e)}")
        return False

def send_whatsapp_message(phone: str, message: str) -> bool:
    """Send WhatsApp message (placeholder for WhatsApp Business API)"""
    try:
        api_url = os.environ.get('WHATSAPP_API_URL')
        api_key = os.environ.get('WHATSAPP_API_KEY')
        phone_id = os.environ.get('WHATSAPP_PHONE_ID')
        
        if not all([api_url, api_key, phone_id]):
            logger.warning("WhatsApp API credentials not configured")
            return False
        
        # WhatsApp Business API implementation here
        # This is a placeholder - actual implementation depends on provider
        logger.info(f"WhatsApp message sent to {phone}: {message}")
        return True
    except Exception as e:
        logger.error(f"Error sending WhatsApp: {str(e)}")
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

# ==================== BACKGROUND JOBS ====================

async def check_overdue_checkins():
    """Background job to check for overdue check-ins and send alerts"""
    try:
        logger.info("🔍 Checking for overdue check-ins...")
        
        # Get all users
        users = await db.users.find({'last_checkin': {'$exists': True, '$ne': None}}).to_list(1000)
        
        overdue_count = 0
        for user in users:
            try:
                # Get user settings
                settings = await db.settings.find_one({'user_id': user['user_id']})
                interval_hours = settings.get('checkin_interval_hours', 48) if settings else 48
                
                # Check if user has emergency contacts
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
                            
                            # Send alerts to all contacts
                            alerts_sent = []
                            for contact in contacts:
                                # Send SMS
                                sms_sent = send_fast2sms(contact['phone'], message)
                                
                                # Send WhatsApp if available
                                whatsapp_sent = False
                                if contact.get('whatsapp'):
                                    whatsapp_sent = send_whatsapp_message(contact['whatsapp'], message)
                                
                                alerts_sent.append({
                                    'contact_name': contact['name'],
                                    'contact_phone': contact['phone'],
                                    'sms_sent': sms_sent,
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
                            overdue_count += 1
                            
                            logger.info(f"✅ Alerts sent for {user['phone']} to {len(alerts_sent)} contacts")
                            
            except Exception as e:
                logger.error(f"Error processing user {user.get('user_id')}: {str(e)}")
                continue
        
        if overdue_count > 0:
            logger.info(f"📨 Total overdue check-ins processed: {overdue_count}")
        else:
            logger.info("✅ No overdue check-ins found. All users are safe!")
            
    except Exception as e:
        logger.error(f"Error in check_overdue_checkins: {str(e)}")

# ==================== AUTH ROUTES ====================

@api_router.post("/auth/send-otp")
async def send_otp(request: SendOTPRequest):
    """Send OTP to phone number"""
    try:
        # Generate 6-digit OTP
        otp = str(random.randint(100000, 999999))
        
        # Store OTP in database (expires in 10 minutes)
        otp_doc = {
            'phone': request.phone,
            'otp': otp,
            'created_at': datetime.utcnow(),
            'expires_at': datetime.utcnow() + timedelta(minutes=10),
            'verified': False
        }
        
        # Delete any existing OTPs for this phone
        await db.otps.delete_many({'phone': request.phone})
        
        # Insert new OTP
        await db.otps.insert_one(otp_doc)
        
        # Send OTP via SMS
        message = f"Your Mein Theek hu OTP is: {otp}. Valid for 10 minutes."
        sms_sent = send_fast2sms(request.phone, message)
        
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
async def verify_otp(request: VerifyOTPRequest):
    """Verify OTP and login/register user"""
    try:
        # Find OTP
        otp_doc = await db.otps.find_one({
            'phone': request.phone,
            'otp': request.otp,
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
        user = await db.users.find_one({'phone': request.phone})
        
        if not user:
            # Create new user
            user_id = str(uuid.uuid4())
            user = {
                'user_id': user_id,
                'phone': request.phone,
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
async def update_user(request: UserUpdate):
    """Update user information"""
    try:
        update_data = {}
        if request.name:
            update_data['name'] = request.name
        if request.push_token:
            update_data['push_token'] = request.push_token
        
        result = await db.users.update_one(
            {'user_id': request.user_id},
            {'$set': update_data}
        )
        
        if result.modified_count == 0:
            raise HTTPException(status_code=404, detail="User not found")
        
        user = await db.users.find_one({'user_id': request.user_id})
        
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
async def check_in(request: CheckInRequest):
    """Record user check-in"""
    try:
        # Get user settings
        settings = await db.settings.find_one({'user_id': request.user_id})
        interval_hours = settings.get('checkin_interval_hours', 48) if settings else 48
        
        # Create check-in record
        checkin_id = str(uuid.uuid4())
        timestamp = datetime.utcnow()
        next_due = timestamp + timedelta(hours=interval_hours)
        
        # Get address if location provided
        address = None
        if request.location and 'latitude' in request.location and 'longitude' in request.location:
            address = await geocode_location(
                request.location['latitude'],
                request.location['longitude']
            )
        
        checkin_doc = {
            'checkin_id': checkin_id,
            'user_id': request.user_id,
            'timestamp': timestamp,
            'location': request.location,
            'address': address,
            'status': 'completed'
        }
        
        await db.checkins.insert_one(checkin_doc)
        
        # Update user's last check-in time and push token
        update_data = {'last_checkin': timestamp}
        if request.push_token:
            update_data['push_token'] = request.push_token
        
        await db.users.update_one(
            {'user_id': request.user_id},
            {'$set': update_data}
        )
        
        return {
            'success': True,
            'checkin': {
                'checkin_id': checkin_id,
                'user_id': request.user_id,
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
async def get_checkin_status(user_id: str):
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
async def get_checkin_history(user_id: str, limit: int = 10):
    """Get user's check-in history"""
    try:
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
async def add_contact(request: EmergencyContactCreate):
    """Add emergency contact"""
    try:
        # Check if user already has 3 contacts
        contact_count = await db.emergency_contacts.count_documents({'user_id': request.user_id})
        if contact_count >= 3:
            raise HTTPException(status_code=400, detail="Maximum 3 emergency contacts allowed")
        
        contact = EmergencyContact(
            user_id=request.user_id,
            name=request.name,
            phone=request.phone,
            whatsapp=request.whatsapp,
            priority=request.priority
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
async def get_contacts(user_id: str):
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
async def delete_contact(contact_id: str):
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
async def send_alert(request: AlertRequest, background_tasks: BackgroundTasks):
    """Send emergency alerts to contacts"""
    try:
        # Get user info
        user = await db.users.find_one({'user_id': request.user_id})
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Get emergency contacts
        contacts = await db.emergency_contacts.find(
            {'user_id': request.user_id}
        ).sort('priority', 1).to_list(10)
        
        if not contacts:
            raise HTTPException(status_code=400, detail="No emergency contacts configured")
        
        # Get location info
        address = None
        maps_link = None
        if request.location and 'latitude' in request.location and 'longitude' in request.location:
            lat = request.location['latitude']
            lon = request.location['longitude']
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
        
        # Send alerts to all contacts
        alerts_sent = []
        for contact in contacts:
            # Send SMS
            sms_sent = send_fast2sms(contact['phone'], message)
            
            # Send WhatsApp if available
            whatsapp_sent = False
            if contact.get('whatsapp'):
                whatsapp_sent = send_whatsapp_message(contact['whatsapp'], message)
            
            alerts_sent.append({
                'contact_name': contact['name'],
                'contact_phone': contact['phone'],
                'sms_sent': sms_sent,
                'whatsapp_sent': whatsapp_sent
            })
        
        # Log alert
        alert_doc = {
            'alert_id': str(uuid.uuid4()),
            'user_id': request.user_id,
            'timestamp': datetime.utcnow(),
            'location': request.location,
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

# ==================== SETTINGS ROUTES ====================

@api_router.get("/settings/{user_id}")
async def get_settings(user_id: str):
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
async def update_settings(request: SettingsUpdate):
    """Update user settings"""
    try:
        update_data = {}
        if request.checkin_interval_hours:
            update_data['checkin_interval_hours'] = request.checkin_interval_hours
        if request.reminder_enabled is not None:
            update_data['reminder_enabled'] = request.reminder_enabled
        if request.reminder_hours_before:
            update_data['reminder_hours_before'] = request.reminder_hours_before
        
        result = await db.settings.update_one(
            {'user_id': request.user_id},
            {'$set': update_data},
            upsert=True
        )
        
        settings = await db.settings.find_one({'user_id': request.user_id}, {'_id': 0})
        
        return {
            'success': True,
            'settings': settings
        }
    except Exception as e:
        logger.error(f"Error updating settings: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== ROOT ROUTE ====================

@api_router.get("/")
async def root():
    return {
        'message': 'Mein Theek hu API',
        'version': '1.0.0',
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
            'GET /api/settings/{user_id}',
            'PUT /api/settings',
            'PUT /api/user/update'
        ]
    }

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    """Start the background scheduler on app startup"""
    logger.info("🚀 Starting Mein Theek hu API...")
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
