import asyncio
import time
from fastapi import FastAPI, HTTPException, Query, UploadFile, Form, File
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
import httpx
import os
from dotenv import load_dotenv
from edamam_service import EdamamService
from fitbit_service import FitbitService
from recipe_service import RecipeService
# Import TastyAPI service safely
try:
    from tastyapi_service import TastyAPIService
    tastyapi_service = TastyAPIService()
    tastyapi_available = True
    print("✅ TastyAPI service imported successfully")
except Exception as e:
    tastyapi_available = False
    tastyapi_service = None
    print(f"⚠️ TastyAPI service not available: {e}")
    print("⚠️ TastyAPI endpoints will not work without TASTY_API_KEY")
from database import connect_to_mongo, close_mongo_connection, save_food_log, get_user_food_logs, create_indexes
from database import create_user, get_user_by_firebase_uid, update_user_onboarding, update_user_profile, convert_mongo_document
from database import upsert_metric, get_user_metrics, update_fitbit_tokens, get_fitbit_tokens as get_fitbit_tokens_from_db
from database import upsert_apple_health_metrics
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
import logging
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize services
edamam_service = EdamamService()
fitbit_service = FitbitService()
recipe_service = RecipeService()

# Load environment variables
load_dotenv()

app = FastAPI()

# Request models
class FoodLogRequest(BaseModel):
    user_id: str
    food_id: str
    quantity: float
    unit: str = "g"
    meal_type: str = "snack"
    timestamp: Optional[datetime] = None
    recipe_name: Optional[str] = None  # For recipe logging

class FoodMetadataRequest(BaseModel):
    food_id: str
    name: str
    brand_name: Optional[str] = None
    category: Optional[str] = None
    photo_url: Optional[str] = None
    measures: Optional[List[Dict[str, Any]]] = None

class UserCreateRequest(BaseModel):
    firebase_uid: str
    email: str
    first_name: str
    last_name: str

class OnboardingRequest(BaseModel):
    firebase_uid: str
    age: Optional[int] = None
    gender: Optional[str] = None
    primary_goal: Optional[str] = None
    activity_level: Optional[str] = None
    dietary_restrictions: Optional[List[str]] = None
    health_conditions: Optional[List[str]] = None

class AppleHealthSyncRequest(BaseModel):
    firebase_uid: str
    date: str  # YYYY-MM-DD format
    sleep: Optional[Dict[str, Any]] = None
    heart_rate: Optional[Dict[str, Any]] = None
    hrv: Optional[Dict[str, Any]] = None
    activity: Optional[Dict[str, Any]] = None
    nutrition: Optional[Dict[str, Any]] = None
    body: Optional[Dict[str, Any]] = None
    hrv_ms: Optional[float] = None
    resting_hr_bpm: Optional[int] = None

class FitbitTokenRequest(BaseModel):
    firebase_uid: str
    access_token: str
    refresh_token: str
    expires_in: int
    user_id: Optional[str] = None
    scope: Optional[str] = None
    token_type: Optional[str] = None

@app.on_event("startup")
async def startup_event():
    """Initialize database connection on startup"""
    await connect_to_mongo()
    await create_indexes()

@app.on_event("shutdown")
async def shutdown_event():
    """Close database connection on shutdown"""
    await close_mongo_connection()

@app.get("/fitbit/callback")
async def fitbit_callback(code: str):
    """Handle Fitbit OAuth callback"""
    try:
        token_response = fitbit_service.exchange_code_for_token(code)
        if not token_response:
            raise HTTPException(status_code=400, detail="Failed to exchange code for token")
        
        # Construct deep link URI back to Flutter app
        query_string = urlencode({
            "access_token": token_response.access_token,
            "user_id": token_response.user_id or "",
            "expires_in": str(token_response.expires_in),
            "refresh_token": token_response.refresh_token
        })
        
        deep_link = f"bettermeal://fitbit/callback?{query_string}"
        
        return RedirectResponse(deep_link)
        
    except Exception as e:
        print(f"Error in Fitbit callback: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/auth")
async def get_fitbit_auth_url():
    """Get Fitbit OAuth authorization URL"""
    try:
        auth_url = fitbit_service.get_auth_url()
        return {"auth_url": auth_url}
    except Exception as e:
        print(f"Error generating Fitbit auth URL: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate authorization URL")

@app.get("/fitbit/refresh")
async def refresh_fitbit_token(refresh_token: str):
    """Refresh Fitbit access token"""
    try:
        token_response = fitbit_service.refresh_token(refresh_token)
        if not token_response:
            raise HTTPException(status_code=400, detail="Failed to refresh token")
        
        # Return the token data as dict for API compatibility
        return {
            "access_token": token_response.access_token,
            "refresh_token": token_response.refresh_token,
            "expires_in": token_response.expires_in,
            "user_id": token_response.user_id,
            "scope": token_response.scope,
            "token_type": token_response.token_type
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error refreshing Fitbit token: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during token refresh")

@app.get("/fitbit/profile")
async def get_fitbit_profile(access_token: str):
    """Get Fitbit user profile"""
    try:
        profile = fitbit_service.get_user_profile(access_token)
        if not profile:
            raise HTTPException(status_code=400, detail="Failed to get user profile")
        return profile
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/activity")
async def get_fitbit_activity(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit activity summary"""
    try:
        activity = fitbit_service.get_activity_summary(access_token, date)
        if not activity:
            raise HTTPException(status_code=400, detail="Failed to get activity data")
        return activity
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/heartrate")
async def get_fitbit_heartrate(access_token: str, date: str = Query(..., description="yyyy-MM-dd"), period: str = Query("1d", description="1d, 7d, 30d, 1w, 1m")):
    """Get Fitbit heart rate data"""
    try:
        heart_rate = fitbit_service.get_heart_rate(access_token, date, period)
        if not heart_rate:
            raise HTTPException(status_code=400, detail="Failed to get heart rate data")
        return heart_rate
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/hrv")
async def get_fitbit_hrv(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit HRV data"""
    try:
        hrv_data = fitbit_service.get_hrv_data(access_token, date)
        if not hrv_data:
            raise HTTPException(status_code=400, detail="Failed to get HRV data")
        return hrv_data
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/temperature")
async def get_fitbit_temperature(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit temperature data"""
    try:
        # Note: Fitbit temperature API might not be available in all scopes
        # For now, return a placeholder response
        return {"temperature": [], "message": "Temperature data not available"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/sleep")
async def get_fitbit_sleep(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit sleep data"""
    try:
        sleep = fitbit_service.get_sleep_data(access_token, date)
        if not sleep:
            raise HTTPException(status_code=400, detail="Failed to get sleep data")
        
        return sleep
    except Exception as e:
        print(f"Error in sleep endpoint: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/sleep/test")
async def test_fitbit_sleep_endpoints(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Test different sleep API endpoints to debug sleep data issues"""
    try:
        results = fitbit_service.test_sleep_endpoints(access_token, date)
        return results
    except Exception as e:
        print(f"Error testing sleep endpoints: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/weight")
async def get_fitbit_weight(access_token: str, date: str = Query(..., description="yyyy-MM-dd"), period: str = Query("1d", description="1d, 7d, 30d, 1w, 1m")):
    """Get Fitbit weight data"""
    try:
        weight = fitbit_service.get_weight_data(access_token, date, period)
        if not weight:
            raise HTTPException(status_code=400, detail="Failed to get weight data")
        return weight
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/fitbit/weight")
async def log_fitbit_weight(access_token: str, weight: float, date: str = Query(..., description="yyyy-MM-dd")):
    """Log weight to Fitbit"""
    try:
        result = fitbit_service.log_weight(access_token, weight, date)
        if not result:
            raise HTTPException(status_code=400, detail="Failed to log weight")
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/nutrition")
async def get_fitbit_nutrition(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit nutrition data"""
    try:
        nutrition = fitbit_service.get_nutrition_data(access_token, date)
        if not nutrition:
            raise HTTPException(status_code=400, detail="Failed to get nutrition data")
        return nutrition
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/fitbit/food")
async def log_fitbit_food(access_token: str, food_name: str, calories: int, meal_type: str = Query("Lunch", description="Breakfast, Morning Snack, Lunch, Afternoon Snack, Dinner, Evening Snack"), date: str = Query(..., description="yyyy-MM-dd")):
    """Log food to Fitbit"""
    try:
        result = fitbit_service.log_food(access_token, food_name, calories, meal_type, date)
        if not result:
            raise HTTPException(status_code=400, detail="Failed to log food")
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/goals")
async def get_fitbit_goals(access_token: str):
    """Get Fitbit activity goals"""
    try:
        goals = fitbit_service.get_activity_goals(access_token)
        if not goals:
            raise HTTPException(status_code=400, detail="Failed to get activity goals")
        return goals
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/weekly")
async def get_fitbit_weekly(access_token: str, end_date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit weekly activity"""
    try:
        weekly = fitbit_service.get_weekly_activity(access_token, end_date)
        if not weekly:
            raise HTTPException(status_code=400, detail="Failed to get weekly activity")
        return weekly
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/devices")
async def get_fitbit_devices(access_token: str):
    """Get Fitbit devices"""
    try:
        devices = fitbit_service.get_device_info(access_token)
        if not devices:
            raise HTTPException(status_code=400, detail="Failed to get device info")
        return devices
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/fitbit/store-tokens")
async def store_fitbit_tokens(request: FitbitTokenRequest):
    """Store Fitbit tokens for a user"""
    try:
        print(f"Storing Fitbit tokens for user: {request.firebase_uid}")
        
        # Validate user exists
        user = await get_user_by_firebase_uid(request.firebase_uid)
        if not user:
            print(f"User not found: {request.firebase_uid}")
            raise HTTPException(status_code=404, detail="User not found")
        
        print(f"User found: {user['_id']}")
        
        # Prepare token data
        token_data = {
            "access_token": request.access_token,
            "refresh_token": request.refresh_token,
            "expires_in": request.expires_in,
            "user_id": request.user_id,
            "scope": request.scope,
            "token_type": request.token_type
        }
        
        print(f"Token data prepared with {len(token_data)} fields (tokens will be encrypted)")
        
        # Store tokens in database (encryption happens in database layer)
        success = await update_fitbit_tokens(request.firebase_uid, token_data)
        if not success:
            print(f"Failed to store tokens for user: {request.firebase_uid}")
            raise HTTPException(status_code=500, detail="Failed to store Fitbit tokens")
        
        print(f"Successfully stored encrypted tokens for user: {request.firebase_uid}")
        return {"message": "Fitbit tokens stored successfully"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in store_fitbit_tokens: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/fitbit/tokens/{firebase_uid}")
async def get_fitbit_tokens(firebase_uid: str):
    """Get Fitbit tokens for a user"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Get tokens from database
        tokens = await get_fitbit_tokens_from_db(firebase_uid)
        if not tokens:
            raise HTTPException(status_code=404, detail="No Fitbit tokens found for user")
        
        return {"tokens": tokens}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/fitbit/store-sleep-data")
async def store_sleep_data(request: dict):
    """Store sleep data in MongoDB (used when no sleep data is found)"""
    try:
        firebase_uid = request.get("firebase_uid")
        date = request.get("date")
        sleep_data = request.get("sleep_data", {
            "sleep": [],
            "summary": {
                "totalMinutesAsleep": 0,
                "totalSleepRecords": 0,
                "totalTimeInBed": 0
            }
        })
        
        if not firebase_uid or not date:
            raise HTTPException(status_code=400, detail="firebase_uid and date are required")
        
        # Store in MongoDB
        from database import db
        from datetime import datetime
        sleep_document = {
            "firebase_uid": firebase_uid,
            "date": date,
            "sleep_data": sleep_data,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        
        result = await db.database.sleep_data.update_one(
            {"firebase_uid": firebase_uid, "date": date},
            {"$set": sleep_document},
            upsert=True
        )
        
        return {"success": True, "message": "Sleep data stored successfully"}
        
    except Exception as e:
        print(f"Error storing sleep data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Edamam Food Database API endpoints

@app.get("/edamam/search")
async def search_foods(
    query: str = Query(None, description="Food search query (optional when using next_url)"),
    category: str = Query(None, description="Food category filter (generic-foods, packaged-foods, generic-meals, fast-foods)"),
    next_url: str = Query(None, description="Next page URL for pagination")
):
    """Search for foods using Edamam parser endpoint with pagination support"""
    try:
        # Validate that either query or next_url is provided
        if not query and not next_url:
            raise HTTPException(
                status_code=400, 
                detail="Either 'query' or 'next_url' must be provided"
            )
        
        # Get search results from Edamam with pagination support
        search_results = await edamam_service.search_foods(query or "", category, next_url)
        return search_results
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/edamam/barcode/{barcode}")
async def search_foods_by_barcode(barcode: str):
    """Search for foods using Edamam parser endpoint with barcode"""
    try:
        # Validate barcode
        if not barcode.strip():
            raise HTTPException(
                status_code=400, 
                detail="Barcode cannot be empty"
            )
        
        # Get search results from Edamam using barcode
        search_results = await edamam_service.search_foods_by_barcode(barcode)
        return search_results
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/edamam/nutrition/{food_id}")
async def get_food_nutrition(
    food_id: str,
    quantity: float = Query(100, description="Quantity in grams")
):
    """Get detailed nutrition information for a food item (fresh from API)"""
    try:
        nutrition_data = await edamam_service.get_food_nutrition_fresh(food_id, quantity)
        
        if nutrition_data:
            return nutrition_data
        else:
            raise HTTPException(status_code=404, detail="Nutrition data not found")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



# Recipe Search Endpoints
@app.get("/recipes/search")
async def search_recipes(
    query: str = Query("", description="Search query (e.g., 'chicken pasta')"),
    diet: Optional[str] = Query(None, description="Diet type (balanced, high-fiber, high-protein, low-carb, low-fat, low-sodium)"),
    health: Optional[List[str]] = Query(None, description="Health labels (alcohol-free, dairy-free, gluten-free, etc.)"),
    cuisine_type: Optional[str] = Query(None, description="Cuisine type (american, asian, italian, etc.)"),
    meal_type: Optional[str] = Query(None, description="Meal type (breakfast, lunch/dinner, snack, etc.)"),
    dish_type: Optional[str] = Query(None, description="Dish type (main course, soup, salad, etc.)"),
    calories: Optional[str] = Query(None, description="Calorie range (e.g., '0-100', '100-300')"),
    time: Optional[str] = Query(None, description="Cooking time range (e.g., '0-30', '30-60')"),
    max_results: int = Query(20, description="Maximum number of results"),
    from_result: int = Query(1, description="Starting index for pagination (1-based)"),
    to_result: int = Query(20, description="Ending index for pagination (1-based)")
):
    """Search for recipes using Edamam Recipe Search API"""
    try:
        # Get raw recipe search results
        raw_results = await recipe_service.search_recipes(
            query=query,
            diet=diet,
            health=health,
            cuisine_type=cuisine_type,
            meal_type=meal_type,
            dish_type=dish_type,
            calories=calories,
            time=time,
            max_results=max_results,
            from_result=from_result,
            to_result=to_result
        )
        
        if not isinstance(raw_results, dict):
            raise HTTPException(status_code=500, detail=f"Invalid response format: {type(raw_results)}")
        
        # Parse and return simplified results
        parsed_recipes = recipe_service.parse_recipe_results(raw_results)
        
        return {
            "count": raw_results.get("count", 0),
            "from": raw_results.get("from", from_result),
            "to": raw_results.get("to", to_result),
            "recipes": parsed_recipes
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/recipes/{recipe_id}")
async def get_recipe_by_id(recipe_id: str):
    """Get a specific recipe by its ID"""
    try:
        recipe = await recipe_service.get_recipe_by_id(recipe_id)
        
        if recipe:
            return recipe
        else:
            raise HTTPException(status_code=404, detail="Recipe not found")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Food Logging endpoints

@app.post("/food/log")
async def log_food(request: FoodLogRequest):
    """Log a food item or recipe for a user"""
    try:
        # Prepare food log data
        food_log_data = {
            "user_id": request.user_id,
            "food_id": request.food_id,
            "quantity": request.quantity,
            "unit": request.unit,
            "meal_type": request.meal_type,
            "timestamp": request.timestamp or datetime.utcnow(),
        }
        
        # Add recipe-specific data if this is a recipe
        if request.recipe_name:
            food_log_data["recipe_name"] = request.recipe_name
            food_log_data["is_recipe"] = True
        
        # Save to MongoDB
        log_id = await save_food_log(food_log_data)
        
        return {
            "log_id": log_id,
            "food_id": request.food_id,
            "quantity": request.quantity,
            "unit": request.unit,
            "meal_type": request.meal_type,
            "recipe_name": request.recipe_name,
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/food/logs/{user_id}")
async def get_food_logs(
    user_id: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    meal_type: Optional[str] = None
):
    """Get food logs for a user"""
    try:
        food_logs = await get_user_food_logs(user_id, start_date, end_date, meal_type)
        
        return {
            "user_id": user_id,
            "logs": food_logs,
            "count": len(food_logs)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/food/cache/stats")
async def get_cache_stats():
    """Get cache statistics"""
    try:
        from database import db
        
        # Get collection stats
        foods_collection = db.database.foods
        food_logs_collection = db.database.food_logs
        
        foods_count = await foods_collection.count_documents({})
        logs_count = await food_logs_collection.count_documents({})
        
        return {
            "cached_foods": foods_count,
            "food_logs": logs_count,
            "cache_status": "active"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 

@app.post("/food/update-metadata")
async def update_food_metadata(request: FoodMetadataRequest):
    """Update food metadata with parser data"""
    try:
        success = await edamam_service.update_food_metadata(
            food_id=request.food_id,
            name=request.name,
            brand_name=request.brand_name,
            category=request.category,
            photo_url=request.photo_url,
            measures=request.measures
        )
        
        if success:
            return {"success": True, "food_id": request.food_id}
        else:
            raise HTTPException(status_code=500, detail="Failed to update food metadata")
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 

# User-related endpoints
@app.post("/users/create")
async def create_new_user(request: UserCreateRequest):
    """Create a new user in the database"""
    try:
        # Check if user already exists
        existing_user = await get_user_by_firebase_uid(request.firebase_uid)
        if existing_user:
            return {"message": "User already exists", "user_id": existing_user["_id"]}
        
        # Create user data
        user_data = {
            "firebase_uid": request.firebase_uid,
            "email": request.email,
            "first_name": request.first_name,
            "last_name": request.last_name,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "onboarding_completed": False
        }
        
        # Save to database
        user_id = await create_user(user_data)
        
        return {"message": "User created successfully", "user_id": user_id}
    except Exception as e:
        print(f"Error creating user: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{firebase_uid}/onboarding-status")
async def get_user_onboarding_status(firebase_uid: str):
    """Get user's onboarding completion status"""
    try:
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        return {
            "firebase_uid": firebase_uid,
            "onboarding_completed": user.get("onboarding_completed", False)
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting onboarding status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{firebase_uid}")
async def get_user(firebase_uid: str):
    """Get user by Firebase UID"""
    try:
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        return user
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/users/onboarding")
async def save_onboarding_responses(request: OnboardingRequest):
    """Save user onboarding responses"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(request.firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Prepare onboarding data
        onboarding_data = {
            "age": request.age,
            "gender": request.gender,
            "primary_goal": request.primary_goal,
            "activity_level": request.activity_level,
            "dietary_restrictions": request.dietary_restrictions or [],
            "health_conditions": request.health_conditions or [],
        }
        
        # Update user onboarding
        success = await update_user_onboarding(request.firebase_uid, onboarding_data)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update onboarding")
        
        return {"message": "Onboarding responses saved successfully"}
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in save_onboarding_responses: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/users/{firebase_uid}/profile")
async def update_user_profile_data(firebase_uid: str, profile_data: Dict[str, Any]):
    """Update user profile data"""
    try:
        # Check if user exists
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Update user profile
        success = await update_user_profile(firebase_uid, profile_data)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update profile")
        
        return {"message": "Profile updated successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Apple HealthKit sync endpoint
@app.post("/apple-sync")
async def sync_apple_health_data(request: AppleHealthSyncRequest):
    """Sync Apple HealthKit data from iOS app"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(request.firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Create metrics document
        metrics_doc = {
            "meta": {
                "source": "apple"
            },
            "date": f"{request.date}T00:00:00Z"
        }
        
        # Add sleep data if provided
        if request.sleep:
            metrics_doc["sleep"] = request.sleep
        
        # Add HRV if provided
        if request.hrv_ms is not None:
            metrics_doc["hrv_ms"] = request.hrv_ms
        
        # Add resting heart rate if provided
        if request.resting_hr_bpm is not None:
            metrics_doc["resting_hr_bpm"] = request.resting_hr_bpm
        
        # Upsert to database
        success = await upsert_metric(request.firebase_uid, metrics_doc)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to save health data")
        
        return {"message": "Health data synced successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Metrics retrieval endpoints
@app.get("/metrics/{firebase_uid}")
async def get_user_health_metrics(
    firebase_uid: str,
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)")
):
    """Get user's health metrics within date range"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Parse dates
        start_dt = None
        end_dt = None
        
        if start_date:
            start_dt = datetime.fromisoformat(f"{start_date}T00:00:00+00:00")
        if end_date:
            end_dt = datetime.fromisoformat(f"{end_date}T23:59:59+00:00")
        
        # Get metrics
        metrics = await get_user_metrics(firebase_uid, start_dt, end_dt)
        
        return {
            "user_id": firebase_uid,
            "metrics": metrics,
            "count": len(metrics)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/metrics/{firebase_uid}/hrv-trend")
async def get_hrv_trend(firebase_uid: str, days: int = Query(30, description="Number of days to analyze")):
    """Get HRV trend for the last N days"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Calculate date range
        end_dt = datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(days=days)
        
        # Get metrics
        metrics = await get_user_metrics(firebase_uid, start_dt, end_dt)
        
        # Filter for HRV data only
        hrv_data = []
        for metric in metrics:
            if "hrv_ms" in metric:
                hrv_data.append({
                    "date": metric["date"],
                    "hrv_ms": metric["hrv_ms"]
                })
        
        # Calculate trend statistics
        if hrv_data:
            hrv_values = [m["hrv_ms"] for m in hrv_data]
            avg_hrv = sum(hrv_values) / len(hrv_values)
            min_hrv = min(hrv_values)
            max_hrv = max(hrv_values)
        else:
            avg_hrv = min_hrv = max_hrv = None
        
        return {
            "user_id": firebase_uid,
            "days_analyzed": days,
            "data_points": len(hrv_data),
            "hrv_trend": hrv_data,
            "statistics": {
                "average_hrv": avg_hrv,
                "min_hrv": min_hrv,
                "max_hrv": max_hrv
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/metrics/{firebase_uid}/sleep-analysis")
async def get_sleep_analysis(firebase_uid: str, days: int = Query(30, description="Number of days to analyze")):
    """Get sleep analysis for the last N days"""
    try:
        # Validate user exists
        user = await get_user_by_firebase_uid(firebase_uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Calculate date range
        end_dt = datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(days=days)
        
        # Get metrics
        metrics = await get_user_metrics(firebase_uid, start_dt, end_dt)
        
        # Filter for sleep data only
        sleep_data = []
        for metric in metrics:
            if "sleep" in metric:
                sleep_data.append({
                    "date": metric["date"],
                    "sleep": metric["sleep"]
                })
        
        # Calculate sleep statistics
        if sleep_data:
            total_sleep = [m["sleep"]["total_min"] for m in sleep_data if "total_min" in m["sleep"]]
            deep_sleep = [m["sleep"]["deep_min"] for m in sleep_data if "deep_min" in m["sleep"]]
            rem_sleep = [m["sleep"]["rem_min"] for m in sleep_data if "rem_min" in m["sleep"]]
            
            avg_total = sum(total_sleep) / len(total_sleep) if total_sleep else None
            avg_deep = sum(deep_sleep) / len(deep_sleep) if deep_sleep else None
            avg_rem = sum(rem_sleep) / len(rem_sleep) if rem_sleep else None
        else:
            avg_total = avg_deep = avg_rem = None
        
        return {
            "user_id": firebase_uid,
            "days_analyzed": days,
            "data_points": len(sleep_data),
            "sleep_data": sleep_data,
            "statistics": {
                "average_total_sleep_min": avg_total,
                "average_deep_sleep_min": avg_deep,
                "average_rem_sleep_min": avg_rem
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 



# TastyAPI Endpoints
@app.post("/tastyapi/analyze-image")
async def analyze_food_image_tastyapi(
    image: UploadFile = File(...),
    firebase_uid: str = Form(...)
):
    """Analyze a food image using TastyAPI"""
    if not tastyapi_available:
        raise HTTPException(status_code=503, detail="TastyAPI service not available")
    
    # Validate image file
    if not image.content_type or not image.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail="Invalid file type")
    
    # Read image data
    image_data = await image.read()
    
    # Analyze image with TastyAPI
    result = await tastyapi_service.analyze_food_image(image_data, image.filename or "food_image.jpg")
    
    if result.get("success"):
        return {
            "success": True,
            "analysis": result["analysis"]
        }
    else:
        raise HTTPException(status_code=500, detail=result.get("error", "Analysis failed"))



 