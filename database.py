"""
Database operations for BetterMeal application

This module handles all MongoDB operations including food storage, user management,
and health metrics tracking.

NUTRIENT STORAGE STRATEGY:
Nutrition data is stored normalized to 100g for consistent calculations and comparisons,
while users receive nutrients for their specific requested weight.

Benefits:
- Consistent 100g baseline for all nutrient calculations
- Easy scaling to any desired weight using simple ratios
- Standardized data for accurate nutritional comparisons
- No scaling errors when retrieving from database

Example Database Structure:
{
  "food_id": "food_123",
  "name": "Banana",
  "nutrition_data": {
    "ENERC_KCAL": {"quantity": 89, "unit": "kcal"},  # Per 100g
    "PROCNT": {"quantity": 1.1, "unit": "g"},        # Per 100g
    "FAT": {"quantity": 0.3, "unit": "g"},           # Per 100g
    "CHOCDF": {"quantity": 23, "unit": "g"}          # Per 100g
  },
  "total_weight": 100.0,        # Always 100g for standardization
  "unit": "g",                  # Always grams
  "nutrients_per_100g": true    # Flag indicating normalized data
}
"""

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from bson import ObjectId
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import os
from dotenv import load_dotenv
from encryption import encryption_service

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

def convert_mongo_document(doc):
    """Convert MongoDB document to JSON-serializable format"""
    if doc is None:
        return None
    
    if isinstance(doc, dict):
        result = {}
        for key, value in doc.items():
            if key == '_id' and isinstance(value, ObjectId):
                result[key] = str(value)
            elif isinstance(value, ObjectId):
                result[key] = str(value)
            elif isinstance(value, dict):
                result[key] = convert_mongo_document(value)
            elif isinstance(value, list):
                result[key] = [convert_mongo_document(item) for item in value]
            else:
                result[key] = value
        return result
    elif isinstance(doc, list):
        return [convert_mongo_document(item) for item in doc]
    else:
        return doc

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

# User document model
class UserDocument:
    def __init__(self, data: Dict[str, Any]):
        self.firebase_uid = data.get("firebase_uid")  # Firebase user ID
        self.email = data.get("email")
        self.first_name = data.get("first_name")
        self.last_name = data.get("last_name")
        self.created_at = data.get("created_at", datetime.utcnow())
        self.updated_at = data.get("updated_at", datetime.utcnow())
        # Onboarding responses
        self.onboarding_completed = data.get("onboarding_completed", False)
        self.age = data.get("age")
        self.gender = data.get("gender")
        self.primary_goal = data.get("primary_goal")
        self.activity_level = data.get("activity_level")
        self.dietary_restrictions = data.get("dietary_restrictions", [])
        self.health_conditions = data.get("health_conditions", [])
        # Profile data
        self.height = data.get("height")  # in cm
        self.weight = data.get("weight")  # in kg
        self.target_weight = data.get("target_weight")  # in kg

    def to_dict(self) -> Dict[str, Any]:
        return {
            "firebase_uid": self.firebase_uid,
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "onboarding_completed": self.onboarding_completed,
            "age": self.age,
            "gender": self.gender,
            "primary_goal": self.primary_goal,
            "activity_level": self.activity_level,
            "dietary_restrictions": self.dietary_restrictions,
            "health_conditions": self.health_conditions,
            "height": self.height,
            "weight": self.weight,
            "target_weight": self.target_weight,
        }

# Database operations
async def get_food_by_id(food_id: str) -> Optional[Dict[str, Any]]:
    """Get food by ID"""
    try:
        if db.database is None:
            print("Database not connected. Attempting to connect...")
            await connect_to_mongo()
        
        collection = db.database.foods
        food = await collection.find_one({"food_id": food_id})
        return convert_mongo_document(food)
    except Exception as e:
        print(f"Error getting food by ID: {e}")
        return None

async def get_food_by_name_and_brand(name: str, brand_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Get food by name and brand"""
    try:
        collection = db.database.foods
        query = {"name": name}
        if brand_name:
            query["brand_name"] = brand_name
        food = await collection.find_one(query)
        return convert_mongo_document(food)
    except Exception as e:
        print(f"Error getting food by name and brand: {e}")
        return None

async def save_food(food_data: Dict[str, Any]) -> str:
    """Save or update food document"""
    if db.database is None:
        print("Database not connected. Attempting to connect...")
        await connect_to_mongo()
    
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
    return convert_mongo_document(food_logs)

async def create_indexes():
    """Create database indexes for better performance"""
    try:
        # Users collection indexes
        await db.database.users.create_index("firebase_uid", unique=True)
        await db.database.users.create_index("email")
        await db.database.users.create_index("devices")
        
        # Food logs collection indexes
        await db.database.food_logs.create_index("firebase_uid")
        await db.database.food_logs.create_index([("firebase_uid", 1), ("timestamp", -1)])
        await db.database.food_logs.create_index("timestamp")
        
        # Metrics collection indexes
        await db.database.metrics.create_index([("firebase_uid", 1), ("date", -1)])
        await db.database.metrics.create_index([("firebase_uid", 1), ("source", 1), ("date", -1)])
        await db.database.metrics.create_index("source")
        await db.database.metrics.create_index("date")
        
        print("✅ Database indexes created successfully")
        
    except Exception as e:
        print(f"Error creating database indexes: {e}")

async def _setup_daily_metrics_collection():
    """Setup daily_metrics time-series collection with TTL"""
    try:
        # Create time-series collection if it doesn't exist
        try:
            await db.database.create_collection(
                "daily_metrics",
                timeseries={
                    "timeField": "date",
                    "metaField": "meta",
                    "granularity": "days"
                },
                expireAfterSeconds=60 * 60 * 24 * 30  # 30-day retention
            )
        except Exception:
            # Collection might already exist
            pass
        
        # Create index for fast per-user lookups
        await db.database.daily_metrics.create_index([("meta.uid", ASCENDING), ("date", DESCENDING)])
        
        print("Daily metrics collection setup completed")
    except Exception as e:
        print(f"Error setting up daily metrics collection: {e}")

# User-related database functions
async def create_user(user_data: Dict[str, Any]) -> str:
    """Create a new user in the database"""
    try:
        print(f"Creating user in database: {user_data}")
        user_doc = UserDocument(user_data)
        result = await db.database.users.insert_one(user_doc.to_dict())
        print(f"User created with ID: {result.inserted_id}")
        return str(result.inserted_id)
    except Exception as e:
        print(f"Error creating user: {e}")
        raise e

async def get_user_by_firebase_uid(firebase_uid: str) -> Optional[Dict[str, Any]]:
    """Get user by Firebase UID"""
    try:
        user_data = await db.database.users.find_one({"firebase_uid": firebase_uid})
        
        if user_data:
            converted_data = convert_mongo_document(user_data)
            return converted_data
        else:
            return None
    except Exception as e:
        print(f"Error getting user: {e}")
        return None

async def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Get user by email"""
    try:
        user_data = await db.database.users.find_one({"email": email})
        return convert_mongo_document(user_data)
    except Exception as e:
        print(f"Error getting user by email: {e}")
        return None

async def update_user_onboarding(firebase_uid: str, onboarding_data: Dict[str, Any]) -> bool:
    """Update user onboarding responses"""
    try:
        update_data = {
            **onboarding_data,
            "onboarding_completed": True,
            "updated_at": datetime.utcnow()
        }
        
        result = await db.database.users.update_one(
            {"firebase_uid": firebase_uid},
            {"$set": update_data}
        )
        
        return result.modified_count > 0
    except Exception as e:
        print(f"Error updating user onboarding: {e}")
        return False

async def update_user_profile(firebase_uid: str, profile_data: Dict[str, Any]) -> bool:
    """Update user profile data"""
    try:
        update_data = {
            **profile_data,
            "updated_at": datetime.utcnow()
        }
        
        result = await db.database.users.update_one(
            {"firebase_uid": firebase_uid},
            {"$set": update_data}
        )
        
        return result.modified_count > 0
    except Exception as e:
        print(f"Error updating user profile: {e}")
        return False

async def update_fitbit_tokens(firebase_uid: str, token_data: Dict[str, Any]) -> bool:
    """Update Fitbit tokens for a user"""
    try:
        print(f"Updating Fitbit tokens for user: {firebase_uid}")
        from datetime import datetime, timezone
        
        # Calculate expiration time
        expires_in = token_data.get("expires_in", 604800)  # Default 7 days
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        
        print(f"Token expires in: {expires_in} seconds")
        print(f"Token expires at: {expires_at}")
        
        # Prepare token data for storage
        fitbit_tokens = {
            "access_token": token_data.get("access_token"),
            "refresh_token": token_data.get("refresh_token"),  # This will be the new refresh token on rotation
            "expires_at": expires_at.isoformat(),
            "user_id": token_data.get("user_id"),
            "scope": token_data.get("scope", "activity heartrate location nutrition profile settings sleep social weight"),
            "token_type": token_data.get("token_type", "Bearer"),
            "updated_at": datetime.utcnow()
        }
        
        # Encrypt sensitive token fields before storage
        fields_to_encrypt = ["access_token", "refresh_token"]
        encrypted_tokens = encryption_service.encrypt_dict(fitbit_tokens, fields_to_encrypt)
        
        print(f"Prepared fitbit_tokens with {len(encrypted_tokens)} fields (sensitive tokens encrypted)")
        
        # Update user document with encrypted Fitbit tokens
        result = await db.database.users.update_one(
            {"firebase_uid": firebase_uid},
            {
                "$set": {
                    "fitbit_tokens": encrypted_tokens,
                    "updated_at": datetime.utcnow()
                },
                "$addToSet": {"devices": "fitbit"}  # Add fitbit to devices list if not present
            }
        )
        
        print(f"Update result - matched: {result.matched_count}, modified: {result.modified_count}")
        
        success = result.modified_count > 0
        print(f"Token update success: {success}")
        return success
        
    except Exception as e:
        print(f"Error updating Fitbit tokens: {e}")
        return False

async def get_fitbit_tokens(firebase_uid: str) -> Optional[Dict[str, Any]]:
    """Get Fitbit tokens for a user"""
    try:
        # Direct database query to avoid recursion
        user_data = await db.database.users.find_one({"firebase_uid": firebase_uid})
        if user_data:
            converted_data = convert_mongo_document(user_data)
            if converted_data and converted_data.get("fitbit_tokens"):
                # Decrypt sensitive token fields before returning
                encrypted_tokens = converted_data["fitbit_tokens"]
                fields_to_decrypt = ["access_token", "refresh_token"]
                decrypted_tokens = encryption_service.decrypt_dict(encrypted_tokens, fields_to_decrypt)
                return decrypted_tokens
        return None
    except Exception as e:
        print(f"Error getting Fitbit tokens: {e}")
        return None

# Daily metrics functions
async def upsert_metric(uid: str, doc: dict) -> bool:
    """Upsert daily health metrics for a user"""
    try:
        from datetime import datetime, timezone
        
        # Ensure meta field exists
        doc["meta"] = doc.get("meta", {})
        doc["meta"]["uid"] = uid
        doc["importedAt"] = datetime.utcnow()
        
        # Ensure date is in correct format (midnight UTC for the day)
        if isinstance(doc["date"], str):
            date_obj = datetime.fromisoformat(doc["date"].replace('Z', '+00:00'))
            doc["date"] = date_obj.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
        
        result = await db.database.daily_metrics.update_one(
            {"meta.uid": uid, "date": doc["date"]},
            {"$set": doc},
            upsert=True
        )
        
        return True
    except Exception as e:
        print(f"Error upserting metric: {e}")
        return False

async def get_user_metrics(uid: str, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Get daily metrics for a user within date range"""
    try:
        query = {"meta.uid": uid}
        
        if start_date or end_date:
            date_query = {}
            if start_date:
                date_query["$gte"] = start_date
            if end_date:
                date_query["$lte"] = end_date
            query["date"] = date_query
        
        cursor = db.database.daily_metrics.find(query).sort("date", DESCENDING)
        metrics = await cursor.to_list(length=None)
        return convert_mongo_document(metrics)
    except Exception as e:
        print(f"Error getting user metrics: {e}")
        return []

async def get_users_with_devices() -> List[Dict[str, Any]]:
    """Get all users who have connected devices"""
    try:
        # Find users who have either Apple HealthKit or Fitbit tokens
        query = {
            "$or": [
                {"apple_healthkit_enabled": True},
                {"fitbit_tokens": {"$exists": True, "$ne": None}},
                {"devices": {"$exists": True, "$ne": []}}
            ]
        }
        
        cursor = db.database.users.find(query)
        users = await cursor.to_list(length=None)
        return convert_mongo_document(users)
    except Exception as e:
        print(f"Error getting users with devices: {e}")
        return [] 

async def upsert_apple_health_metrics(firebase_uid: str, date: str, metrics_data: dict) -> bool:
    """Upsert Apple HealthKit metrics for a specific date"""
    try:
        # Convert date string to datetime
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        
        # Create filter for upsert
        filter_query = {
            "firebase_uid": firebase_uid,
            "date": {
                "$gte": date_obj.replace(hour=0, minute=0, second=0, microsecond=0),
                "$lt": date_obj.replace(hour=23, minute=59, second=59, microsecond=999999)
            }
        }
        
        # Prepare update data
        update_data = {
            "$set": {
                "firebase_uid": firebase_uid,
                "date": date_obj,
                "meta": {"source": "apple"},
                "updated_at": datetime.utcnow()
            },
            "$setOnInsert": {
                "created_at": datetime.utcnow()
            }
        }
        
        # Add metrics data
        for key, value in metrics_data.items():
            if value is not None:
                update_data["$set"][key] = value
        
        # Perform upsert
        result = await db.database.metrics.update_one(
            filter_query,
            update_data,
            upsert=True
        )
        
        return True
    except Exception as e:
        print(f"Error upserting Apple Health metrics: {e}")
        return False





 