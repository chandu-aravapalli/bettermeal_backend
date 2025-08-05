import os
import requests
import json
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta

class FitbitService:
    def __init__(self):
        self.client_id = os.getenv('FITBIT_CLIENT_ID')
        self.client_secret = os.getenv('FITBIT_CLIENT_SECRET')
        self.redirect_uri = os.getenv('FITBIT_REDIRECT_URI', 'http://localhost:8000/fitbit/callback')
        self.base_url = 'https://api.fitbit.com/1/user/-'
        self.auth_url = 'https://www.fitbit.com/oauth2/authorize'
        self.token_url = 'https://api.fitbit.com/oauth2/token'
        
    def get_auth_url(self) -> str:
        """Generate Fitbit OAuth authorization URL"""
        params = {
            'response_type': 'code',
            'client_id': self.client_id,
            'redirect_uri': self.redirect_uri,
            'scope': 'activity heartrate location nutrition profile settings sleep social weight',
            'expires_in': '604800'  # 7 days
        }
        
        query_string = '&'.join([f'{k}={v}' for k, v in params.items()])
        return f"{self.auth_url}?{query_string}"
    
    def exchange_code_for_token(self, authorization_code: str) -> Optional[Dict[str, Any]]:
        """Exchange authorization code for access token"""
        try:
            data = {
                'grant_type': 'authorization_code',
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'code': authorization_code,
                'redirect_uri': self.redirect_uri
            }
            
            response = requests.post(self.token_url, data=data)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error exchanging code for token: {e}")
            return None
    
    def refresh_token(self, refresh_token: str) -> Optional[Dict[str, Any]]:
        """Refresh access token using refresh token"""
        try:
            data = {
                'grant_type': 'refresh_token',
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'refresh_token': refresh_token
            }
            
            response = requests.post(self.token_url, data=data)
            response.raise_for_status()
            
            return response.json()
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
    
    def get_sleep_data(self, access_token: str, date: str = None) -> Optional[Dict[str, Any]]:
        """Get sleep data"""
        try:
            if not date:
                date = datetime.now().strftime('%Y-%m-%d')
            
            headers = {'Authorization': f'Bearer {access_token}'}
            response = requests.get(f'{self.base_url}/sleep/date/{date}.json', headers=headers)
            response.raise_for_status()
            
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error getting sleep data: {e}")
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