#!/usr/bin/env python3
"""
Backend API Test Suite for "Mein Theek hu" Safety Check-in App
Tests all API endpoints in the specified sequence
"""

import requests
import json
import time
from datetime import datetime
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv('/app/frontend/.env')

# Get backend URL from environment
BACKEND_URL = os.getenv('EXPO_PUBLIC_BACKEND_URL', 'https://login-page-verify.preview.emergentagent.com')
API_BASE = f"{BACKEND_URL}/api"

print(f"Testing backend at: {API_BASE}")

class APITester:
    def __init__(self):
        self.session = requests.Session()
        self.user_id = None
        self.contact_ids = []
        self.test_results = []
        
    def log_test(self, test_name, success, response_time, details):
        """Log test results"""
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name} ({response_time:.2f}s)")
        if details:
            print(f"   Details: {details}")
        
        self.test_results.append({
            'test': test_name,
            'success': success,
            'response_time': response_time,
            'details': details
        })
    
    def make_request(self, method, endpoint, data=None, expected_status=200):
        """Make HTTP request and measure response time"""
        url = f"{API_BASE}{endpoint}"
        start_time = time.time()
        
        try:
            if method.upper() == 'GET':
                response = self.session.get(url, timeout=30)
            elif method.upper() == 'POST':
                response = self.session.post(url, json=data, timeout=30)
            elif method.upper() == 'PUT':
                response = self.session.put(url, json=data, timeout=30)
            elif method.upper() == 'DELETE':
                response = self.session.delete(url, timeout=30)
            
            response_time = time.time() - start_time
            
            # Check if response is successful
            success = response.status_code == expected_status
            
            try:
                response_data = response.json()
            except:
                response_data = response.text
            
            return success, response_time, response_data, response.status_code
            
        except Exception as e:
            response_time = time.time() - start_time
            return False, response_time, str(e), 0
    
    def test_1_send_otp(self):
        """Test 1: POST /api/auth/send-otp - Send OTP to +919876543210"""
        print("\n=== Test 1: Send OTP ===")
        
        data = {"phone": "+919876543210"}
        success, response_time, response_data, status_code = self.make_request('POST', '/auth/send-otp', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            self.otp = response_data.get('otp')  # Store OTP for next test
            details = f"OTP: {self.otp}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Send OTP", success, response_time, details)
        return success
    
    def test_2_verify_otp(self):
        """Test 2: POST /api/auth/verify-otp - Verify the OTP"""
        print("\n=== Test 2: Verify OTP ===")
        
        if not hasattr(self, 'otp'):
            self.log_test("Verify OTP", False, 0, "No OTP from previous test")
            return False
        
        data = {
            "phone": "+919876543210",
            "otp": self.otp
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/auth/verify-otp', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            self.user_id = response_data.get('user', {}).get('user_id')
            details = f"User ID: {self.user_id}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Verify OTP", success, response_time, details)
        return success
    
    def test_3_update_user(self):
        """Test 3: PUT /api/user/update - Update user name"""
        print("\n=== Test 3: Update User Profile ===")
        
        if not self.user_id:
            self.log_test("Update User", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "name": "Rajesh Kumar"
        }
        success, response_time, response_data, status_code = self.make_request('PUT', '/user/update', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            user_name = response_data.get('user', {}).get('name')
            details = f"Updated name: {user_name}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Update User Profile", success, response_time, details)
        return success
    
    def test_4_checkin(self):
        """Test 4: POST /api/checkin - Perform check-in with location"""
        print("\n=== Test 4: Check-in ===")
        
        if not self.user_id:
            self.log_test("Check-in", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "location": {
                "latitude": 28.7041,
                "longitude": 77.1025
            }
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/checkin', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            checkin_id = response_data.get('checkin', {}).get('checkin_id')
            details = f"Check-in ID: {checkin_id}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Check-in", success, response_time, details)
        return success
    
    def test_5_checkin_status(self):
        """Test 5: GET /api/checkin/status/{user_id} - Get check-in status"""
        print("\n=== Test 5: Get Check-in Status ===")
        
        if not self.user_id:
            self.log_test("Get Check-in Status", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/checkin/status/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            status = response_data.get('status')
            details = f"Status: {status}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Get Check-in Status", success, response_time, details)
        return success
    
    def test_6_checkin_history(self):
        """Test 6: GET /api/checkin/history/{user_id} - Get check-in history"""
        print("\n=== Test 6: Get Check-in History ===")
        
        if not self.user_id:
            self.log_test("Get Check-in History", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/checkin/history/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            checkins = response_data.get('checkins', [])
            details = f"History count: {len(checkins)}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Get Check-in History", success, response_time, details)
        return success
    
    def test_7_add_contact_1(self):
        """Test 7: POST /api/contacts - Add first emergency contact"""
        print("\n=== Test 7: Add First Emergency Contact ===")
        
        if not self.user_id:
            self.log_test("Add Contact 1", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "name": "John Doe",
            "phone": "+919999999991",
            "priority": 1
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/contacts', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            contact_id = response_data.get('contact', {}).get('contact_id')
            self.contact_ids.append(contact_id)
            details = f"Contact ID: {contact_id}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Add First Emergency Contact", success, response_time, details)
        return success
    
    def test_8_add_contact_2(self):
        """Test 8: POST /api/contacts - Add second emergency contact"""
        print("\n=== Test 8: Add Second Emergency Contact ===")
        
        if not self.user_id:
            self.log_test("Add Contact 2", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "name": "Jane Smith",
            "phone": "+919999999992",
            "whatsapp": "+919999999992",
            "priority": 2
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/contacts', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            contact_id = response_data.get('contact', {}).get('contact_id')
            self.contact_ids.append(contact_id)
            details = f"Contact ID: {contact_id}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Add Second Emergency Contact", success, response_time, details)
        return success
    
    def test_9_get_contacts_2(self):
        """Test 9: GET /api/contacts/{user_id} - Get all contacts (should return 2)"""
        print("\n=== Test 9: Get All Contacts (Should be 2) ===")
        
        if not self.user_id:
            self.log_test("Get Contacts (2)", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/contacts/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            contacts = response_data.get('contacts', [])
            expected_count = 2
            actual_count = len(contacts)
            success = actual_count == expected_count
            details = f"Expected: {expected_count}, Got: {actual_count}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Get All Contacts (Should be 2)", success, response_time, details)
        return success
    
    def test_10_delete_contact(self):
        """Test 10: DELETE /api/contacts/{contact_id} - Delete the first contact"""
        print("\n=== Test 10: Delete First Contact ===")
        
        if not self.contact_ids:
            self.log_test("Delete Contact", False, 0, "No contact_id from previous test")
            return False
        
        contact_id = self.contact_ids[0]
        success, response_time, response_data, status_code = self.make_request('DELETE', f'/contacts/{contact_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            details = f"Deleted contact: {contact_id}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Delete First Contact", success, response_time, details)
        return success
    
    def test_11_get_contacts_1(self):
        """Test 11: GET /api/contacts/{user_id} - Verify only 1 contact remains"""
        print("\n=== Test 11: Get All Contacts (Should be 1) ===")
        
        if not self.user_id:
            self.log_test("Get Contacts (1)", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/contacts/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            contacts = response_data.get('contacts', [])
            expected_count = 1
            actual_count = len(contacts)
            success = actual_count == expected_count
            details = f"Expected: {expected_count}, Got: {actual_count}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Get All Contacts (Should be 1)", success, response_time, details)
        return success
    
    def test_12_get_settings(self):
        """Test 12: GET /api/settings/{user_id} - Get default settings"""
        print("\n=== Test 12: Get Default Settings ===")
        
        if not self.user_id:
            self.log_test("Get Settings", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/settings/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            settings = response_data.get('settings', {})
            interval = settings.get('checkin_interval_hours', 'N/A')
            details = f"Check-in interval: {interval} hours"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Get Default Settings", success, response_time, details)
        return success
    
    def test_13_update_settings(self):
        """Test 13: PUT /api/settings - Update check-in interval to 24 hours"""
        print("\n=== Test 13: Update Settings ===")
        
        if not self.user_id:
            self.log_test("Update Settings", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "checkin_interval_hours": 24
        }
        success, response_time, response_data, status_code = self.make_request('PUT', '/settings', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            settings = response_data.get('settings', {})
            interval = settings.get('checkin_interval_hours', 'N/A')
            details = f"Updated interval: {interval} hours"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Update Settings", success, response_time, details)
        return success
    
    def test_14_verify_settings(self):
        """Test 14: GET /api/settings/{user_id} - Verify settings updated"""
        print("\n=== Test 14: Verify Settings Updated ===")
        
        if not self.user_id:
            self.log_test("Verify Settings", False, 0, "No user_id from previous test")
            return False
        
        success, response_time, response_data, status_code = self.make_request('GET', f'/settings/{self.user_id}')
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            settings = response_data.get('settings', {})
            interval = settings.get('checkin_interval_hours')
            expected_interval = 24
            success = interval == expected_interval
            details = f"Expected: {expected_interval}, Got: {interval}"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Verify Settings Updated", success, response_time, details)
        return success
    
    def test_15_send_alert(self):
        """Test 15: POST /api/alerts/send - Send alert to emergency contacts"""
        print("\n=== Test 15: Send Alert ===")
        
        if not self.user_id:
            self.log_test("Send Alert", False, 0, "No user_id from previous test")
            return False
        
        data = {
            "user_id": self.user_id,
            "location": {
                "latitude": 28.7041,
                "longitude": 77.1025
            }
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/alerts/send', data)
        
        if success and isinstance(response_data, dict) and response_data.get('success'):
            alerts_sent = response_data.get('alerts_sent', [])
            details = f"Alerts sent to {len(alerts_sent)} contacts"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Send Alert", success, response_time, details)
        return success
    
    def test_16_add_4th_contact(self):
        """Test 16: Try to add a 4th contact (should fail - max 3 contacts)"""
        print("\n=== Test 16: Add 4th Contact (Should Fail) ===")
        
        if not self.user_id:
            self.log_test("Add 4th Contact", False, 0, "No user_id from previous test")
            return False
        
        # First add a third contact to reach the limit
        data = {
            "user_id": self.user_id,
            "name": "Third Contact",
            "phone": "+919999999993",
            "priority": 3
        }
        self.make_request('POST', '/contacts', data)
        
        # Now try to add a 4th contact (should fail)
        data = {
            "user_id": self.user_id,
            "name": "Fourth Contact",
            "phone": "+919999999994",
            "priority": 4
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/contacts', data, expected_status=400)
        
        if success and status_code == 400:
            details = "Correctly rejected 4th contact"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Add 4th Contact (Should Fail)", success, response_time, details)
        return success
    
    def test_17_invalid_otp(self):
        """Test 17: Try to verify invalid OTP (should fail)"""
        print("\n=== Test 17: Invalid OTP (Should Fail) ===")
        
        data = {
            "phone": "+919876543210",
            "otp": "000000"  # Invalid OTP
        }
        success, response_time, response_data, status_code = self.make_request('POST', '/auth/verify-otp', data, expected_status=400)
        
        if success and status_code == 400:
            details = "Correctly rejected invalid OTP"
        else:
            details = f"Status: {status_code}, Response: {response_data}"
        
        self.log_test("Invalid OTP (Should Fail)", success, response_time, details)
        return success
    
    def run_all_tests(self):
        """Run all tests in sequence"""
        print("🚀 Starting Backend API Tests for 'Mein Theek hu' App")
        print("=" * 60)
        
        tests = [
            self.test_1_send_otp,
            self.test_2_verify_otp,
            self.test_3_update_user,
            self.test_4_checkin,
            self.test_5_checkin_status,
            self.test_6_checkin_history,
            self.test_7_add_contact_1,
            self.test_8_add_contact_2,
            self.test_9_get_contacts_2,
            self.test_10_delete_contact,
            self.test_11_get_contacts_1,
            self.test_12_get_settings,
            self.test_13_update_settings,
            self.test_14_verify_settings,
            self.test_15_send_alert,
            self.test_16_add_4th_contact,
            self.test_17_invalid_otp
        ]
        
        passed = 0
        failed = 0
        
        for test in tests:
            try:
                result = test()
                if result:
                    passed += 1
                else:
                    failed += 1
            except Exception as e:
                print(f"❌ FAIL {test.__name__} - Exception: {str(e)}")
                failed += 1
            
            time.sleep(0.5)  # Small delay between tests
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        print(f"✅ Passed: {passed}")
        print(f"❌ Failed: {failed}")
        print(f"📈 Success Rate: {(passed/(passed+failed)*100):.1f}%")
        
        # Print detailed results
        print("\n📋 DETAILED RESULTS:")
        for result in self.test_results:
            status = "✅" if result['success'] else "❌"
            print(f"{status} {result['test']} ({result['response_time']:.2f}s)")
            if result['details']:
                print(f"   {result['details']}")
        
        return passed, failed

if __name__ == "__main__":
    tester = APITester()
    passed, failed = tester.run_all_tests()
    
    if failed > 0:
        exit(1)
    else:
        exit(0)