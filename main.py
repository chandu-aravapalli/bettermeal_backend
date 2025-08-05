from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
import httpx
import os
from dotenv import load_dotenv
from edamam_service import EdamamService
from fitbit_service import FitbitService
from recipe_service import RecipeService
from database import connect_to_mongo, close_mongo_connection, save_food_log, get_user_food_logs, create_indexes
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
import base64
import io
from PIL import Image
import pytesseract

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
        token_data = fitbit_service.exchange_code_for_token(code)
        if not token_data:
            raise HTTPException(status_code=400, detail="Failed to exchange code for token")
        
        # Construct deep link URI back to Flutter app
        query_string = urlencode({
            "access_token": token_data["access_token"],
            "user_id": token_data.get("user_id", ""),
            "expires_in": token_data.get("expires_in", ""),
            "refresh_token": token_data.get("refresh_token", "")
        })
        return RedirectResponse(f"bettermeal://fitbit/callback?{query_string}")
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/auth")
async def get_fitbit_auth_url():
    """Get Fitbit OAuth authorization URL"""
    try:
        auth_url = fitbit_service.get_auth_url()
        return {"auth_url": auth_url}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/fitbit/refresh")
async def refresh_fitbit_token(refresh_token: str):
    """Refresh Fitbit access token"""
    try:
        token_data = fitbit_service.refresh_token(refresh_token)
        if not token_data:
            raise HTTPException(status_code=400, detail="Failed to refresh token")
        return token_data
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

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

@app.get("/fitbit/sleep")
async def get_fitbit_sleep(access_token: str, date: str = Query(..., description="yyyy-MM-dd")):
    """Get Fitbit sleep data"""
    try:
        sleep = fitbit_service.get_sleep_data(access_token, date)
        if not sleep:
            raise HTTPException(status_code=400, detail="Failed to get sleep data")
        return sleep
    except Exception as e:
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
    """Get Fitbit connected devices"""
    try:
        devices = fitbit_service.get_device_info(access_token)
        if not devices:
            raise HTTPException(status_code=400, detail="Failed to get device info")
        return devices
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# Edamam Food Database API endpoints

@app.get("/edamam/autocomplete")
async def get_food_autocomplete(query: str = Query(..., description="Food search query")):
    """
    Get food name suggestions for autocomplete
    """
    return await edamam_service.get_autocomplete_suggestions(query)

@app.get("/edamam/search")
async def search_foods(
    query: str = Query(..., description="Food search query"),
    category: str = Query(None, description="Food category filter (generic-foods, packaged-foods, generic-meals, fast-foods)")
):
    """Search for foods using Edamam parser endpoint"""
    try:
        # Get search results from Edamam
        search_results = await edamam_service.search_foods(query, category)
        return search_results
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/edamam/nutrition/{food_id}")
async def get_food_nutrition(
    food_id: str,
    quantity: float = Query(100, description="Quantity in grams")
):
    """Get detailed nutrition information for a food item with caching"""
    try:
        nutrition_data = await edamam_service.get_food_nutrition_with_caching(food_id, quantity)
        
        if nutrition_data:
            return nutrition_data
        else:
            raise HTTPException(status_code=404, detail="Nutrition data not found")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/edamam/search-by-image")
async def search_food_by_image(request: dict):
    """Search for food nutrition by image using OCR"""
    try:
        image_data = request.get("image_url")  # Base64 encoded image
        if not image_data:
            raise HTTPException(status_code=400, detail="Image data is required")
        
        # Decode base64 image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(io.BytesIO(image_bytes))
        
        # Extract text using OCR
        extracted_text = pytesseract.image_to_string(image)
        
        # Clean and process the extracted text
        # Look for common food-related keywords
        food_keywords = []
        lines = extracted_text.split('\n')
        for line in lines:
            line = line.strip()
            if line and len(line) > 2:  # Filter out very short lines
                # Look for nutrition facts, ingredients, or food names
                if any(keyword in line.lower() for keyword in [
                    'calories', 'protein', 'fat', 'carbohydrates', 'sugar',
                    'sodium', 'fiber', 'vitamin', 'mineral', 'ingredients',
                    'nutrition facts', 'serving size', 'total fat'
                ]):
                    food_keywords.append(line)
        
        # If no nutrition keywords found, use the first few lines
        if not food_keywords and lines:
            food_keywords = [line.strip() for line in lines[:3] if line.strip()]
        
        # Search Edamam database with extracted keywords
        search_results = []
        for keyword in food_keywords[:5]:  # Limit to first 5 keywords
            try:
                # Search using the parser endpoint
                result = await edamam_service.search_foods(keyword)
                if result and 'hints' in result:
                    search_results.extend(result['hints'][:3])  # Top 3 results per keyword
            except Exception as e:
                print(f"Error searching for keyword '{keyword}': {e}")
                continue
        
        # Remove duplicates and limit results
        unique_results = []
        seen_ids = set()
        for result in search_results:
            food_id = result.get('food', {}).get('foodId')
            if food_id and food_id not in seen_ids:
                unique_results.append(result)
                seen_ids.add(food_id)
                if len(unique_results) >= 10:  # Limit to 10 results
                    break
        
        return {
            "foods": unique_results,
            "extracted_text": extracted_text,
            "keywords": food_keywords
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/edamam/nutrition-from-image")
async def get_nutrition_from_image(request: dict):
    """Get detailed nutrition information from image"""
    try:
        image_data = request.get("image_url")  # Base64 encoded image
        food_id = request.get("food_id")  # Optional specific food ID
        
        if not image_data:
            raise HTTPException(status_code=400, detail="Image data is required")
        
        # If food_id is provided, get nutrition directly
        if food_id:
            nutrition_data = await edamam_service.get_food_nutrition_with_caching(food_id, 100)
            return {"food": nutrition_data}
        
        # Otherwise, search for foods in the image first
        search_result = await search_food_by_image(request)
        foods = search_result.get("foods", [])
        
        if foods:
            # Get nutrition for the first (most relevant) food
            first_food = foods[0]
            food_id = first_food.get('food', {}).get('foodId')
            
            if food_id:
                nutrition_data = await edamam_service.get_food_nutrition_with_caching(food_id, 100)
                return {"food": nutrition_data}
        
        raise HTTPException(status_code=404, detail="No food found in image")
        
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

@app.get("/test/recipe-service")
async def test_recipe_service():
    """Test endpoint to check recipe service functionality"""
    try:
        # Test basic recipe service initialization
        print(f"Recipe service app_id: {recipe_service.app_id}")
        print(f"Recipe service app_key: {recipe_service.app_key[:10] if recipe_service.app_key else 'None'}...")
        print(f"Recipe service base_url: {recipe_service.base_url}")
        
        # Test a simple search
        test_results = await recipe_service.search_recipes(query="chicken", max_results=1)
        
        return {
            "status": "success",
            "message": "Recipe service is working",
            "test_results": test_results
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "error_type": type(e).__name__
        } 

@app.get("/test/pagination")
async def test_pagination(
    from_result: int = Query(1, description="From index"),
    to_result: int = Query(20, description="To index")
):
    """Test pagination parameters"""
    try:
        # Test a simple search with pagination
        test_results = await recipe_service.search_recipes(
            query="chicken", 
            max_results=20,
            from_result=from_result,
            to_result=to_result
        )
        
        return {
            "requested_from": from_result,
            "requested_to": to_result,
            "api_response": test_results
        }
    except Exception as e:
        return {
            "error": str(e),
            "requested_from": from_result,
            "requested_to": to_result
        } 