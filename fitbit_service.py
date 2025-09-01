import os
import requests
import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass

# Debug flag - set to False in production
DEBUG_MODE = os.getenv("FITBIT_DEBUG", "false").lower() == "true"

@dataclass
class TokenResponse:
    """Structured response for Fitbit token operations"""
    access_token: str
    refresh_token: str
    expires_in: int
    user_id: Optional[str] = None
    scope: Optional[str] = None
    token_type: Optional[str] = None

class FitbitService:
    def __init__(self):
        self.client_id = os.getenv('FITBIT_CLIENT_ID')
        self.client_secret = os.getenv('FITBIT_CLIENT_SECRET')
        self.redirect_uri = os.getenv('FITBIT_REDIRECT_URI', 'https://27f839b7a7f1.ngrok-free.app/fitbit/callback')
        self.base_url = 'https://api.fitbit.com/1/user/-'
        self.auth_url = 'https://www.fitbit.com/oauth2/authorize'
        self.token_url = 'https://api.fitbit.com/oauth2/token'
        
        if not self.client_id or not self.client_secret:
            print("WARNING: Fitbit credentials not found in environment variables!")
        
        if DEBUG_MODE:
            print(f"Fitbit Client ID: {self.client_id}")
            print(f"Fitbit Client Secret: {self.client_secret[:10]}..." if self.client_secret else "None")
            print(f"Redirect URI: {self.redirect_uri}")
    
    def get_auth_url(self) -> str:
        """Generate Fitbit OAuth authorization URL"""
        from urllib.parse import urlencode
        
        params = {
            'response_type': 'code',
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'scope': 'activity heartrate location nutrition profile settings sleep social weight temperature',  # Added temperature
            'expires_in': '604800'  # 7 days
        }
        
        query_string = urlencode(params)
        auth_url = f"{self.auth_url}?{query_string}"
        
        return auth_url
    
    def exchange_code_for_token(self, authorization_code: str) -> Optional[TokenResponse]:
        """Exchange authorization code for access token"""
        try:
            # Import base64 for Basic auth
            import base64
            
            # Create Basic auth header
            credentials = f"{self.client_id}:{self.client_secret}"
            encoded_credentials = base64.b64encode(credentials.encode()).decode()
            
            headers = {
                'Authorization': f'Basic {encoded_credentials}',
                'Content-Type': 'application/x-www-form-urlencoded'
            }
            
            data = {
                'grant_type': 'authorization_code',
                'code': authorization_code,
                'redirect_uri': self.redirect_uri
            }
            
            response = requests.post(self.token_url, headers=headers, data=data)
            
            if response.status_code == 200:
                token_data = response.json()
                return TokenResponse(
                    access_token=token_data["access_token"],
                    refresh_token=token_data["refresh_token"],
                    expires_in=token_data.get("expires_in", 604800),
                    user_id=token_data.get("user_id"),
                    scope=token_data.get("scope"),
                    token_type=token_data.get("token_type", "Bearer")
                )
            else:
                print(f"Error exchanging code for token: {response.status_code}")
                print(f"Response: {response.text}")
                return None
                
        except requests.exceptions.RequestException as e:
            print(f"Error exchanging code for token: {e}")
            return None
    
    def refresh_token(self, refresh_token: str) -> Optional[TokenResponse]:
        """Refresh access token using refresh token"""
        try:
            import base64
            
            # Create Basic auth header
            credentials = f"{self.client_id}:{self.client_secret}"
            encoded_credentials = base64.b64encode(credentials.encode()).decode()
            
            if DEBUG_MODE:
                print(f"🔍 Refresh Token Debug:")
                print(f"🔍 Client ID: {self.client_id}")
                print(f"🔍 Client Secret: {self.client_secret[:10]}..." if self.client_secret else "None")
                print(f"🔍 Encoded Credentials: {encoded_credentials[:20]}...")
                print(f"🔍 Refresh Token: {refresh_token[:20]}...")
            
            headers = {
                'Authorization': f'Basic {encoded_credentials}',
                'Content-Type': 'application/x-www-form-urlencoded'
            }
            
            data = {
                'grant_type': 'refresh_token',
                'refresh_token': refresh_token
            }
            
            if DEBUG_MODE:
                print(f"🔍 Request URL: {self.token_url}")
                print(f"🔍 Request Headers: {headers}")
                print(f"🔍 Request Data: {data}")
            
            response = requests.post(self.token_url, headers=headers, data=data)
            
            if DEBUG_MODE:
                print(f"🔍 Response Status: {response.status_code}")
                print(f"🔍 Response Headers: {dict(response.headers)}")
                print(f"🔍 Response Body: {response.text}")
            
            if response.status_code == 200:
                token_data = response.json()
                return TokenResponse(
                    access_token=token_data["access_token"],
                    refresh_token=token_data["refresh_token"],  # New refresh token
                    expires_in=token_data.get("expires_in", 604800),
                    user_id=token_data.get("user_id"),
                    scope=token_data.get("scope"),
                    token_type=token_data.get("token_type", "Bearer")
                )
            else:
                print(f"Error refreshing token: {response.status_code}")
                print(f"Response: {response.text}")
                return None
                
        except requests.exceptions.RequestException as e:
            print(f"Error refreshing token: {e}")
            return None
    
    def get_user_profile(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Get user profile information"""
        try:
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/profile.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting user profile: {e}")
            return None
    
    def get_activity_summary(self, access_token: str, date: str = None) -> Optional[Dict[str, Any]]:
        """Get daily activity summary"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/activities/date/{date}.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting activity summary: {e}")
            return None
    
    def get_heart_rate(self, access_token: str, date: str = None, period: str = '1d') -> Optional[Dict[str, Any]]:
        """Get heart rate data"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/activities/heart/date/{date}/{period}.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting heart rate data: {e}")
            return None
    
    def _get_headers(self, access_token: str) -> Dict[str, str]:
        """Get headers for API requests"""
        return {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
    
    def test_sleep_endpoints(self, access_token: str, date: str) -> Dict[str, Any]:
        """Test different sleep API endpoints to find the correct one"""
        print(f"Testing sleep endpoints for date: {date}")
        
        endpoints_to_test = [
            f"{self.base_url}/sleep/date/{date}.json",
            f"{self.base_url}/sleep/date/{date}/1d.json",
            f"{self.base_url}/sleep/date/{date}/1w.json",
            f"{self.base_url}/sleep/date/{date}/1m.json"
        ]
        
        results = {}
        headers = self._get_headers(access_token)
        
        for endpoint in endpoints_to_test:
            try:
                print(f"Testing endpoint: {endpoint}")
                response = requests.get(endpoint, headers=headers)
                print(f"Response status: {response.status_code}")
                print(f"Response body: {response.text[:200]}...")
                
                results[endpoint] = {
                    "status_code": response.status_code,
                    "body": response.text if response.status_code != 200 else response.json()
                }
            except Exception as e:
                print(f"Error testing {endpoint}: {e}")
                results[endpoint] = {"error": str(e)}
        
        return results

    def get_sleep_data(self, access_token: str, date: str) -> Optional[Dict[str, Any]]:
        """Get sleep data for a specific date - only check requested date"""
        try:
            url = f"{self.base_url}/sleep/date/{date}.json"
            headers = {'Authorization': f'Bearer {access_token}'}
            
            print(f"Fetching sleep data for date: {date}")
            response = requests.get(url, headers=headers)
            
            if response.status_code == 200:
                sleep_data = response.json()
                print(f"Sleep data response: {sleep_data}")
                
                # Always return the data structure, even if empty
                return sleep_data
            else:
                print(f"Error fetching sleep data: {response.status_code}")
                print(f"Response: {response.text}")
                return None
                
        except requests.exceptions.RequestException as e:
            print(f"Error getting sleep data: {e}")
            return None

    def get_hrv_data(self, access_token: str, date: str) -> Optional[Dict[str, Any]]:
        """Get HRV data for a specific date"""
        try:
            url = f"{self.base_url}/hrv/date/{date}.json"
            headers = self._get_headers(access_token)
            
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"Failed to get HRV data: {response.status_code}")
                return None
        except Exception as e:
            print(f"Error getting HRV data: {e}")
            return None

    def get_resting_heart_rate(self, access_token: str, date: str) -> Optional[Dict[str, Any]]:
        """Get resting heart rate data for a specific date"""
        try:
            url = f"{self.base_url}/activities-heart/date/{date}/1d.json"
            headers = self._get_headers(access_token)
            
            response = requests.get(url, headers=headers)
            if response.status_code == 200:
                return response.json()
            else:
                print(f"Failed to get resting heart rate: {response.status_code}")
                return None
        except Exception as e:
            print(f"Error getting resting heart rate: {e}")
            return None
    
    def get_weight_data(self, access_token: str, date: str = None, period: str = '1d') -> Optional[Dict[str, Any]]:
        """Get weight data"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/body/log/weight/date/{date}/{period}.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting weight data: {e}")
            return None
    
    def log_weight(self, access_token: str, weight: float, date: str = None) -> Optional[Dict[str, Any]]:
        """Log weight data"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            data = {
                'weight': weight,
                'date': date
            }
            
            response = requests.post(f'{self.base_url}/body/log/weight.json', headers=headers, data=data)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error logging weight: {e}")
            return None
    
    def get_nutrition_data(self, access_token: str, date: str = None) -> Optional[Dict[str, Any]]:
        """Get nutrition data"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/foods/log/date/{date}.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting nutrition data: {e}")
            return None
    
    def log_food(self, access_token: str, food_name: str, calories: int, meal_type: str = 'Lunch', date: str = None) -> Optional[Dict[str, Any]]:
        """Log food consumption"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            data = {
                'foodName': food_name,
                'calories': calories,
                'mealTypeId': self._get_meal_type_id(meal_type),
                'date': date
            }
            
            response = requests.post(f'{self.base_url}/foods/log.json', headers=headers, data=data)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error logging food: {e}")
            return None
    
    def _get_meal_type_id(self, meal_type: str) -> int:
        """Get Fitbit meal type ID"""
        meal_types = {
            'Breakfast': 1,
            'Morning Snack': 2,
            'Lunch': 3,
            'Afternoon Snack': 4,
            'Dinner': 5,
            'Evening Snack': 6
        }
        return meal_types.get(meal_type, 3)  # Default to Lunch
    
    def get_activity_goals(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Get activity goals"""
        try:
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/activities/goals/daily.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting activity goals: {e}")
            return None
    
    def get_weekly_activity(self, access_token: str, end_date: str = None) -> Optional[Dict[str, Any]]:
        """Get weekly activity summary"""
        try:
            if not end_date:
                end_date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/activities/weekly.json?endDate={end_date}', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting weekly activity: {e}")
            return None
    
    def get_device_info(self, access_token: str) -> Optional[Dict[str, Any]]:
        """Get connected devices information"""
        try:
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/devices.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting device info: {e}")
            return None
    
    def get_temperature_data(self, access_token: str, date: str = None) -> Optional[Dict[str, Any]]:
        """Get temperature data for a specific date"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            # Try different temperature endpoints as Fitbit API may vary
            endpoints = [
                f'{self.base_url}/temp/core/date/{date}.json',
                f'{self.base_url}/temp/skin/date/{date}.json',
                f'{self.base_url}/body/temp/date/{date}.json'
            ]
            
            headers = {'Authorization': f'Bearer {access_token}'}
            
            for endpoint in endpoints:
                try:
                    response = requests.get(endpoint, headers=headers)
                    if response.status_code == 200:
                        return response.json()
                except requests.exceptions.RequestException:
                    continue
            
            # If no temperature data is available, return None
            print(f"No temperature data available for date {date}")
            return None
            
        except Exception as e:
            print(f"Error getting temperature data: {e}")
            return None 