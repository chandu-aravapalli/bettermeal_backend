from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from datetime import datetime
from typing import Optional, List, Dict, Any
import os
from dotenv import load_dotenv

load_dotenv()

# MongoDB connection
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "bettermeal")

class Database:
    client: AsyncIOMotorClient = None
    database = None

db = Database()

async def connect_to_mongo():
    """Connect to MongoDB"""
    try:
        db.client = AsyncIOMotorClient(MONGODB_URL)
        db.database = db.client[DATABASE_NAME]
        
        # Test the connection
        await db.client.admin.command('ping')
        
    except Exception as e:
        print(f"Failed to connect to MongoDB: {e}")
        print("Please make sure MongoDB is running:")
        print("  brew services start mongodb-community")
        raise e

async def close_mongo_connection():
    """Close MongoDB connection"""
    if db.client:
        db.client.close()

# Food document model
class FoodDocument:
    def __init__(self, data: Dict[str, Any]):
        self.food_id = data.get("food_id")  # Edamam food ID
        self.name = data.get("name")
        self.brand_name = data.get("brand_name")
        self.category = data.get("category")
        self.nutrition_data = data.get("nutrition_data", {})
        self.measures = data.get("measures", [])
        self.photo_url = data.get("photo_url") or data.get("image")  # Handle both field names
        self.health_labels = data.get("health_labels", [])
        self.diet_labels = data.get("diet_labels", [])
        self.cautions = data.get("cautions", [])
        self.total_weight = data.get("total_weight", 100.0)
        self.unit = data.get("unit", "g")  # Default to grams
        self.created_at = data.get("created_at", datetime.utcnow())
        self.updated_at = data.get("updated_at", datetime.utcnow())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "food_id": self.food_id,
            "name": self.name,
            "brand_name": self.brand_name,
            "category": self.category,
            "nutrition_data": self.nutrition_data,
            "measures": self.measures,
            "photo_url": self.photo_url,
            "health_labels": self.health_labels,
            "diet_labels": self.diet_labels,
            "cautions": self.cautions,
            "total_weight": self.total_weight,
            "unit": self.unit,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

# Food log document model
class FoodLogDocument:
    def __init__(self, data: Dict[str, Any]):
        self.user_id = data.get("user_id")  # Firebase user ID
        self.food_id = data.get("food_id")  # Reference to food document
        self.quantity = data.get("quantity")
        self.unit = data.get("unit", "g")
        self.meal_type = data.get("meal_type")  # breakfast, lunch, dinner, snack
        self.timestamp = data.get("timestamp", datetime.utcnow())
        self.created_at = data.get("created_at", datetime.utcnow())
        # Recipe-specific fields
        self.recipe_name = data.get("recipe_name")
        self.is_recipe = data.get("is_recipe", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "food_id": self.food_id,
            "quantity": self.quantity,
            "unit": self.unit,
            "meal_type": self.meal_type,
            "timestamp": self.timestamp,
            "created_at": self.created_at,
            "recipe_name": self.recipe_name,
            "is_recipe": self.is_recipe,
        }

# Database operations
async def get_food_by_id(food_id: str) -> Optional[Dict[str, Any]]:
    """Get food by Edamam food ID"""
    collection = db.database.foods
    food = await collection.find_one({"food_id": food_id})
    return food

async def get_food_by_name_and_brand(name: str, brand_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Get food by name and brand"""
    collection = db.database.foods
    query = {"name": name}
    if brand_name:
        query["brand_name"] = brand_name
    food = await collection.find_one(query)
    return food

async def save_food(food_data: Dict[str, Any]) -> str:
    """Save or update food document"""
    collection = db.database.foods
    
    # Check if food already exists
    existing_food = await get_food_by_id(food_data["food_id"])
    
    if existing_food:
        # Update existing food
        food_data["updated_at"] = datetime.utcnow()
        await collection.update_one(
            {"food_id": food_data["food_id"]},
            {"$set": food_data}
        )
        return existing_food["_id"]
    else:
        # Insert new food
        food_data["created_at"] = datetime.utcnow()
        food_data["updated_at"] = datetime.utcnow()
        result = await collection.insert_one(food_data)
        return str(result.inserted_id)

async def save_food_log(food_log_data: Dict[str, Any]) -> str:
    """Save food log entry"""
    collection = db.database.food_logs
    
    # Create timeseries collection if it doesn't exist
    try:
        await db.database.create_collection(
            "food_logs",
            timeseries={
                "timeField": "timestamp",
                "metaField": "user_id",
                "granularity": "hours"
            }
        )
    except Exception:
        # Collection might already exist
        pass
    
    food_log_data["created_at"] = datetime.utcnow()
    result = await collection.insert_one(food_log_data)
    return str(result.inserted_id)

async def get_user_food_logs(
    user_id: str, 
    start_date: Optional[datetime] = None, 
    end_date: Optional[datetime] = None,
    meal_type: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Get food logs for a user with optional date and meal type filters"""
    collection = db.database.food_logs
    
    # Build query
    query = {"user_id": user_id}
    
    if start_date or end_date:
        date_query = {}
        if start_date:
            date_query["$gte"] = start_date
        if end_date:
            date_query["$lte"] = end_date
        query["timestamp"] = date_query
    
    if meal_type:
        query["meal_type"] = meal_type
    
    # Get food logs with food details
    pipeline = [
        {"$match": query},
        {"$sort": {"timestamp": DESCENDING}},
        {
            "$lookup": {
                "from": "foods",
                "localField": "food_id",
                "foreignField": "food_id",
                "as": "food_details"
            }
        },
        {"$unwind": "$food_details"},
    ]
    
    cursor = collection.aggregate(pipeline)
    food_logs = await cursor.to_list(length=None)
    return food_logs

async def create_indexes():
    """Create database indexes for better performance"""
    try:
        # Foods collection indexes
        foods_collection = db.database.foods
        try:
            await foods_collection.create_index([("food_id", ASCENDING)], unique=True)
        except Exception:
            pass
        
        try:
            await foods_collection.create_index([("name", ASCENDING)])
        except Exception:
            pass
        
        try:
            await foods_collection.create_index([("brand_name", ASCENDING)])
        except Exception:
            pass
        
        # Food logs collection indexes
        food_logs_collection = db.database.food_logs
        try:
            await food_logs_collection.create_index([("user_id", ASCENDING)])
        except Exception:
            pass
        
        try:
            await food_logs_collection.create_index([("timestamp", DESCENDING)])
        except Exception:
            pass
        
        try:
            await food_logs_collection.create_index([("meal_type", ASCENDING)])
        except Exception:
            pass
        
        try:
            await food_logs_collection.create_index([("food_id", ASCENDING)])
        except Exception:
            pass
            
    except Exception as e:
        print(f"Error setting up database indexes: {e}")
        # Continue anyway - the app can still work without indexes 