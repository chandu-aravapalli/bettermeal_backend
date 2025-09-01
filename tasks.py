import os
import asyncio
from datetime import datetime, timedelta, timezone
from celery import Celery
from celery.schedules import crontab
import httpx
from database import upsert_metric, get_users_with_devices
from fitbit_service import FitbitService

# Celery configuration
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

celery_app = Celery(
    "bettermeal_tasks",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=["tasks"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
)

# Beat schedule for daily metrics collection
celery_app.conf.beat_schedule = {
    "pull_metrics_daily": {
        "task": "tasks.pull_metrics",
        "schedule": crontab(hour=3, minute=30),  # 03:30 UTC
    },
}

@celery_app.task
def pull_metrics():
    """Pull yesterday's metrics for all users with devices"""
    try:
        # Initialize database connection for Celery worker
        import asyncio
        from database import connect_to_mongo, close_mongo_connection
        
        # Run the async function in sync context
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        # Initialize database connection
        loop.run_until_complete(connect_to_mongo())
        
        result = loop.run_until_complete(_pull_metrics_async())
        
        # Close database connection
        loop.run_until_complete(close_mongo_connection())
        loop.close()
        
        return result
    except Exception as e:
        print(f"Error in pull_metrics task: {e}")
        return {"error": str(e)}

async def _pull_metrics_async():
    """Async function to pull metrics for all users"""
    try:
        # Get yesterday's date
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        yesterday_date = yesterday.strftime("%Y-%m-%d")
        
        # Get all users with devices
        users = await get_users_with_devices()
        
        results = {
            "date": yesterday_date,
            "total_users": len(users),
            "successful_pulls": 0,
            "failed_pulls": 0,
            "errors": []
        }
        
        for user in users:
            try:
                success = await pull_user_yesterday(user, yesterday_date)
                if success:
                    results["successful_pulls"] += 1
                else:
                    results["failed_pulls"] += 1
            except Exception as e:
                results["failed_pulls"] += 1
                results["errors"].append({
                    "user_id": user.get("firebase_uid"),
                    "error": str(e)
                })
        
        print(f"Daily metrics pull completed: {results}")
        return results
        
    except Exception as e:
        print(f"Error in _pull_metrics_async: {e}")
        return {"error": str(e)}

async def pull_user_yesterday(user: dict, date: str):
    """Pull yesterday's metrics for a specific user"""
    try:
        uid = user.get("firebase_uid")
        if not uid:
            return False
        
        # Check if user has Fitbit tokens
        fitbit_tokens = user.get("fitbit_tokens")
        if fitbit_tokens:
            return await pull_fitbit_metrics(uid, fitbit_tokens, date)
        
        # Check if user has Apple HealthKit enabled
        if user.get("apple_healthkit_enabled"):
            # Apple HealthKit data is pushed from iOS app
            # We just need to check if data exists for this date
            return await pull_apple_health_metrics(uid, date)
        
        return False
        
    except Exception as e:
        print(f"Error pulling metrics for user {user.get('firebase_uid')}: {e}")
        return False

async def pull_fitbit_metrics(uid: str, tokens: dict, date: str):
    """Pull ALL Fitbit metrics for a user - store everything available"""
    try:
        fitbit_service = FitbitService()
        
        # Refresh token if needed
        if tokens.get("expires_at"):
            from datetime import datetime, timezone
            expires_at = datetime.fromisoformat(tokens["expires_at"])
            now = datetime.now(timezone.utc)
            if expires_at < now:
                print(f"🔄 Token expired for user {uid}, refreshing...")
                new_tokens_response = fitbit_service.refresh_token(tokens.get("refresh_token"))
                if new_tokens_response:
                    # Convert TokenResponse dataclass to dictionary
                    new_tokens = {
                        "access_token": new_tokens_response.access_token,
                        "refresh_token": new_tokens_response.refresh_token,
                        "expires_in": new_tokens_response.expires_in,
                        "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=new_tokens_response.expires_in)).isoformat(),
                        "user_id": new_tokens_response.user_id,
                        "scope": new_tokens_response.scope,
                        "token_type": new_tokens_response.token_type
                    }
                    tokens.update(new_tokens)
                    # Update user's tokens in database (encryption happens automatically)
                    from database import update_fitbit_tokens
                    await update_fitbit_tokens(uid, new_tokens)
                    print(f"✅ Token refreshed and encrypted for user {uid}")
                else:
                    print(f"❌ Failed to refresh token for user {uid}")
                    return False
        
        access_token = tokens.get("access_token")
        if not access_token:
            print(f"❌ No access token for user {uid}")
            return False
        
        print(f"🔍 Pulling ALL Fitbit data for user {uid} on {date}")
        
        # Get ALL available data types with better error handling
        data_collected = {}
        
        # 1. Sleep data
        try:
            sleep_data = fitbit_service.get_sleep_data(access_token, date)
            data_collected["sleep"] = sleep_data
            print(f"  Sleep: {'✅' if sleep_data else '❌'}")
        except Exception as e:
            print(f"  Sleep: ❌ Error - {e}")
            data_collected["sleep"] = None
        
        # 2. HRV data
        try:
            hrv_data = fitbit_service.get_hrv_data(access_token, date)
            data_collected["hrv"] = hrv_data
            print(f"  HRV: {'✅' if hrv_data else '❌'}")
        except Exception as e:
            print(f"  HRV: ❌ Error - {e}")
            data_collected["hrv"] = None
        
        # 3. Resting heart rate
        try:
            resting_hr = fitbit_service.get_resting_heart_rate(access_token, date)
            data_collected["resting_hr"] = resting_hr
            print(f"  Resting HR: {'✅' if resting_hr else '❌'}")
        except Exception as e:
            print(f"  Resting HR: ❌ Error - {e}")
            data_collected["resting_hr"] = None
        
        # 4. Activity data
        try:
            activity_data = fitbit_service.get_activity_summary(access_token, date)
            data_collected["activity"] = activity_data
            print(f"  Activity: {'✅' if activity_data else '❌'}")
        except Exception as e:
            print(f"  Activity: ❌ Error - {e}")
            data_collected["activity"] = None
        
        # 5. Heart rate data
        try:
            heart_rate_data = fitbit_service.get_heart_rate(access_token, date)
            data_collected["heart_rate"] = heart_rate_data
            print(f"  Heart Rate: {'✅' if heart_rate_data else '❌'}")
        except Exception as e:
            print(f"  Heart Rate: ❌ Error - {e}")
            data_collected["heart_rate"] = None
        
        # 6. Weight data
        try:
            weight_data = fitbit_service.get_weight_data(access_token, date)
            data_collected["weight"] = weight_data
            print(f"  Weight: {'✅' if weight_data else '❌'}")
        except Exception as e:
            print(f"  Weight: ❌ Error - {e}")
            data_collected["weight"] = None
        
        # 7. Nutrition data
        try:
            nutrition_data = fitbit_service.get_nutrition_data(access_token, date)
            data_collected["nutrition"] = nutrition_data
            print(f"  Nutrition: {'✅' if nutrition_data else '❌'}")
        except Exception as e:
            print(f"  Nutrition: ❌ Error - {e}")
            data_collected["nutrition"] = None
        
        # 8. User profile (for additional context)
        try:
            profile_data = fitbit_service.get_user_profile(access_token)
            data_collected["profile"] = profile_data
            print(f"  Profile: {'✅' if profile_data else '❌'}")
        except Exception as e:
            print(f"  Profile: ❌ Error - {e}")
            data_collected["profile"] = None
        
        # 9. Activity goals
        try:
            goals_data = fitbit_service.get_activity_goals(access_token)
            data_collected["goals"] = goals_data
            print(f"  Goals: {'✅' if goals_data else '❌'}")
        except Exception as e:
            print(f"  Goals: ❌ Error - {e}")
            data_collected["goals"] = None
        
        # 10. Device information
        try:
            devices_data = fitbit_service.get_device_info(access_token)
            data_collected["devices"] = devices_data
            print(f"  Devices: {'✅' if devices_data else '❌'}")
        except Exception as e:
            print(f"  Devices: ❌ Error - {e}")
            data_collected["devices"] = None
        
        # 11. Temperature data (if available)
        try:
            # Note: Temperature data might not be available for all users/devices
            # This is a newer Fitbit feature
            temperature_data = fitbit_service.get_temperature_data(access_token, date)
            data_collected["temperature"] = temperature_data
            print(f"  Temperature: {'✅' if temperature_data else '❌'}")
        except Exception as e:
            print(f"  Temperature: ❌ Error - {e}")
            data_collected["temperature"] = None
        
        # 12. Weekly activity summary
        try:
            weekly_activity = fitbit_service.get_weekly_activity(access_token, date)
            data_collected["weekly_activity"] = weekly_activity
            print(f"  Weekly Activity: {'✅' if weekly_activity else '❌'}")
        except Exception as e:
            print(f"  Weekly Activity: ❌ Error - {e}")
            data_collected["weekly_activity"] = None
        
        print(f"📊 Data collection summary:")
        for data_type, data in data_collected.items():
            status = "✅" if data else "❌"
            print(f"  {data_type.capitalize()}: {status}")
        
        # Create comprehensive metrics document with ALL data
        metrics_doc = create_comprehensive_metrics_doc(
            data_collected["sleep"], 
            data_collected["hrv"], 
            data_collected["resting_hr"], 
            data_collected["activity"], 
            data_collected["heart_rate"], 
            data_collected["weight"], 
            data_collected["nutrition"],
            data_collected["profile"],
            data_collected["goals"],
            data_collected["devices"],
            data_collected["temperature"],
            data_collected["weekly_activity"],
            date
        )
        
        if metrics_doc:
            # Upsert to database
            success = await upsert_metric(uid, metrics_doc)
            print(f"💾 Stored comprehensive metrics: {'✅' if success else '❌'}")
            return success
        else:
            print("❌ Failed to create metrics document")
            return False
        
    except Exception as e:
        print(f"Error pulling Fitbit metrics for user {uid}: {e}")
        return False

async def check_apple_metrics_exist(firebase_uid: str, date: str) -> bool:
    """Check if Apple HealthKit metrics exist for a specific date"""
    try:
        from database import get_apple_health_metrics
        
        # Check if we have Apple Health data for this date
        metrics = await get_apple_health_metrics(firebase_uid, date, date)
        return len(metrics) > 0
        
    except Exception as e:
        print(f"Error checking Apple Health metrics for user {firebase_uid}: {e}")
        return False

async def pull_apple_health_metrics(firebase_uid: str, date: str) -> bool:
    """Pull Apple HealthKit metrics for a specific date (data is pushed from iOS app)"""
    try:
        # Apple Health data is pushed from the iOS app via background sync
        # We just need to check if data exists for this date
        has_data = await check_apple_metrics_exist(firebase_uid, date)
        
        if has_data:
            print(f"✅ Apple Health metrics found for user {firebase_uid} on {date}")
            return True
        else:
            print(f"⚠️ No Apple Health metrics found for user {firebase_uid} on {date}")
            return False
            
    except Exception as e:
        print(f"Error pulling Apple Health metrics for user {firebase_uid}: {e}")
        return False

def create_comprehensive_metrics_doc(sleep_data: dict, hrv_data: dict, resting_hr: dict, 
                                   activity_data: dict, heart_rate_data: dict, 
                                   weight_data: dict, nutrition_data: dict, 
                                   profile_data: dict, goals_data: dict, 
                                   devices_data: dict, temperature_data: dict,
                                   weekly_activity_data: dict, date: str):
    """Create comprehensive metrics document with ALL available Fitbit data"""
    try:
        print(f"🔧 Creating comprehensive metrics document for {date}")
        
        # Base document
        doc = {
            "meta": {
                "source": "fitbit"
            },
            "date": f"{date}T00:00:00Z",
            "data_availability": {
                "sleep": sleep_data is not None,
                "hrv": hrv_data is not None,
                "resting_hr": resting_hr is not None,
                "activity": activity_data is not None,
                "heart_rate": heart_rate_data is not None,
                "weight": weight_data is not None,
                "nutrition": nutrition_data is not None,
                "profile": profile_data is not None,
                "goals": goals_data is not None,
                "devices": devices_data is not None,
                "temperature": temperature_data is not None,
                "weekly_activity": weekly_activity_data is not None
            }
        }
        
        # Parse sleep data
        try:
            if sleep_data:
                sleep_summary = sleep_data.get("summary", {})
                sleep_stages = sleep_summary.get("stages", {})
                
                doc["sleep"] = {
                    "total_min": sleep_summary.get("totalMinutesAsleep", 0),
                    "deep_min": sleep_stages.get("deep", 0),
                    "rem_min": sleep_stages.get("rem", 0),
                    "light_min": sleep_stages.get("light", 0),
                    "awakenings": sleep_summary.get("wakeCount", 0),
                    "time_in_bed": sleep_summary.get("totalTimeInBed", 0),
                    "sleep_records": sleep_summary.get("totalSleepRecords", 0)
                }
            else:
                doc["sleep"] = {
                    "total_min": 0,
                    "deep_min": 0,
                    "rem_min": 0,
                    "light_min": 0,
                    "awakenings": 0,
                    "time_in_bed": 0,
                    "sleep_records": 0
                }
        except Exception as e:
            print(f"Error parsing sleep data: {e}")
            doc["sleep"] = {
                "total_min": 0,
                "deep_min": 0,
                "rem_min": 0,
                "light_min": 0,
                "awakenings": 0,
                "time_in_bed": 0,
                "sleep_records": 0
            }
        
        # Parse HRV data
        if hrv_data and "hrv" in hrv_data and hrv_data["hrv"]:
            hrv_values = hrv_data["hrv"]
            # Check if hrv_values is a list
            if isinstance(hrv_values, list):
                hrv_sum = 0
                hrv_count = 0
                for h in hrv_values:
                    if isinstance(h, dict) and "value" in h and isinstance(h["value"], dict) and "rmssd" in h["value"]:
                        try:
                            hrv_sum += float(h["value"]["rmssd"])
                            hrv_count += 1
                        except (ValueError, TypeError):
                            continue
                doc["hrv_ms"] = hrv_sum / hrv_count if hrv_count > 0 else 0
            else:
                doc["hrv_ms"] = 0
        else:
            doc["hrv_ms"] = 0
        
        # Parse resting heart rate
        if resting_hr and "activities-heart" in resting_hr:
            heart_data = resting_hr["activities-heart"]
            if heart_data and len(heart_data) > 0:
                doc["resting_hr_bpm"] = heart_data[0].get("value", {}).get("restingHeartRate", 0)
            else:
                doc["resting_hr_bpm"] = 0
        else:
            doc["resting_hr_bpm"] = 0
        
        # Parse activity data
        try:
            if activity_data:
                summary = activity_data.get("summary", {})
                doc["activity"] = {
                    "steps": summary.get("steps", 0),
                    "calories_out": summary.get("caloriesOut", 0),
                    "active_minutes": summary.get("veryActiveMinutes", 0) + summary.get("fairlyActiveMinutes", 0),
                    "sedentary_minutes": summary.get("sedentaryMinutes", 0),
                    "lightly_active_minutes": summary.get("lightlyActiveMinutes", 0),
                    "fairly_active_minutes": summary.get("fairlyActiveMinutes", 0),
                    "very_active_minutes": summary.get("veryActiveMinutes", 0),
                    "distance_km": summary.get("distances", [{}])[0].get("distance", 0) if summary.get("distances") else 0
                }
            else:
                doc["activity"] = {
                    "steps": 0,
                    "calories_out": 0,
                    "active_minutes": 0,
                    "sedentary_minutes": 0,
                    "lightly_active_minutes": 0,
                    "fairly_active_minutes": 0,
                    "very_active_minutes": 0,
                    "distance_km": 0
                }
        except Exception as e:
            print(f"Error parsing activity data: {e}")
            doc["activity"] = {
                "steps": 0,
                "calories_out": 0,
                "active_minutes": 0,
                "sedentary_minutes": 0,
                "lightly_active_minutes": 0,
                "fairly_active_minutes": 0,
                "very_active_minutes": 0,
                "distance_km": 0
            }
        
        # Parse heart rate data
        try:
            if heart_rate_data and "activities-heart" in heart_rate_data:
                heart_data = heart_rate_data["activities-heart"]
                if heart_data and len(heart_data) > 0:
                    doc["heart_rate"] = {
                        "zones": heart_data[0].get("value", {}).get("heartRateZones", []),
                        "custom_zones": heart_data[0].get("value", {}).get("customHeartRateZones", [])
                    }
                else:
                    doc["heart_rate"] = {"zones": [], "custom_zones": []}
            else:
                doc["heart_rate"] = {"zones": [], "custom_zones": []}
        except Exception as e:
            print(f"Error parsing heart rate data: {e}")
            doc["heart_rate"] = {"zones": [], "custom_zones": []}
        
        # Parse weight data
        try:
            if weight_data and "weight" in weight_data:
                weight_logs = weight_data["weight"]
                if weight_logs and len(weight_logs) > 0:
                    latest_weight = weight_logs[0]
                    doc["weight"] = {
                        "weight_kg": latest_weight.get("weight", 0),
                        "bmi": latest_weight.get("bmi", 0),
                        "fat_percentage": latest_weight.get("fat", 0)
                    }
                else:
                    doc["weight"] = {"weight_kg": 0, "bmi": 0, "fat_percentage": 0}
            else:
                doc["weight"] = {"weight_kg": 0, "bmi": 0, "fat_percentage": 0}
        except Exception as e:
            print(f"Error parsing weight data: {e}")
            doc["weight"] = {"weight_kg": 0, "bmi": 0, "fat_percentage": 0}
        
        # Parse nutrition data
        try:
            if nutrition_data:
                summary = nutrition_data.get("summary", {})
                goals = nutrition_data.get("goals", {})
                doc["nutrition"] = {
                    "calories_in": summary.get("calories", 0),
                    "water_ml": summary.get("water", 0),
                    "protein_g": summary.get("protein", 0),
                    "carbs_g": summary.get("carbs", 0),
                    "fat_g": summary.get("fat", 0),
                    "fiber_g": summary.get("fiber", 0),
                    "sodium_mg": summary.get("sodium", 0)
                }
            else:
                doc["nutrition"] = {
                    "calories_in": 0,
                    "water_ml": 0,
                    "protein_g": 0,
                    "carbs_g": 0,
                    "fat_g": 0,
                    "fiber_g": 0,
                    "sodium_mg": 0
                }
        except Exception as e:
            print(f"Error parsing nutrition data: {e}")
            doc["nutrition"] = {
                "calories_in": 0,
                "water_ml": 0,
                "protein_g": 0,
                "carbs_g": 0,
                "fat_g": 0,
                "fiber_g": 0,
                "sodium_mg": 0
            }
        
        # Parse profile data
        try:
            if profile_data:
                doc["profile"] = {
                    "full_name": profile_data.get("user", {}).get("fullName", ""),
                    "age": profile_data.get("user", {}).get("age", 0),
                    "gender": profile_data.get("user", {}).get("gender", ""),
                    "height_cm": profile_data.get("user", {}).get("height", 0),
                    "weight_kg": profile_data.get("user", {}).get("weight", 0),
                    "timezone": profile_data.get("user", {}).get("timezone", ""),
                    "locale": profile_data.get("user", {}).get("locale", "")
                }
            else:
                doc["profile"] = {
                    "full_name": "",
                    "age": 0,
                    "gender": "",
                    "height_cm": 0,
                    "weight_kg": 0,
                    "timezone": "",
                    "locale": ""
                }
        except Exception as e:
            print(f"Error parsing profile data: {e}")
            doc["profile"] = {
                "full_name": "",
                "age": 0,
                "gender": "",
                "height_cm": 0,
                "weight_kg": 0,
                "timezone": "",
                "locale": ""
            }
        
        # Parse goals data
        try:
            if goals_data:
                goals = goals_data.get("goals", {})
                doc["goals"] = {
                    "steps": goals.get("steps", 0),
                    "calories_out": goals.get("caloriesOut", 0),
                    "distance_km": goals.get("distance", 0),
                    "floors": goals.get("floors", 0),
                    "active_minutes": goals.get("activeMinutes", 0)
                }
            else:
                doc["goals"] = {
                    "steps": 0,
                    "calories_out": 0,
                    "distance_km": 0,
                    "floors": 0,
                    "active_minutes": 0
                }
        except Exception as e:
            print(f"Error parsing goals data: {e}")
            doc["goals"] = {
                "steps": 0,
                "calories_out": 0,
                "distance_km": 0,
                "floors": 0,
                "active_minutes": 0
            }
        
        # Parse devices data
        try:
            if devices_data:
                devices = devices_data.get("devices", [])
                doc["devices"] = {
                    "connected_devices": len(devices),
                    "device_list": [
                        {
                            "id": device.get("id", ""),
                            "type": device.get("type", ""),
                            "battery": device.get("battery", ""),
                            "last_sync": device.get("lastSyncTime", ""),
                            "mac": device.get("mac", ""),
                            "model": device.get("deviceVersion", "")
                        }
                        for device in devices
                    ]
                }
            else:
                doc["devices"] = {
                    "connected_devices": 0,
                    "device_list": []
                }
        except Exception as e:
            print(f"Error parsing devices data: {e}")
            doc["devices"] = {
                "connected_devices": 0,
                "device_list": []
            }
        
        # Parse temperature data
        try:
            if temperature_data:
                # Handle different possible temperature data structures
                if isinstance(temperature_data, list) and len(temperature_data) > 0:
                    # If temperature_data is a list, take the first item
                    temp_data = temperature_data[0]
                    if isinstance(temp_data, dict):
                        doc["temperature"] = {
                            "type": "list_item",
                            "value": temp_data.get("value", 0),
                            "unit": temp_data.get("unit", "°C"),
                            "date": temp_data.get("dateTime", "")
                        }
                    else:
                        doc["temperature"] = {
                            "type": "list_unknown",
                            "value": 0,
                            "unit": "°C",
                            "date": ""
                        }
                elif "tempCore" in temperature_data:
                    # Core temperature data
                    temp_data = temperature_data["tempCore"]
                    if isinstance(temp_data, list) and len(temp_data) > 0:
                        # If tempCore is a list with data, take the first item
                        first_temp = temp_data[0]
                        if isinstance(first_temp, dict):
                            doc["temperature"] = {
                                "type": "core",
                                "value": first_temp.get("value", 0),
                                "unit": first_temp.get("unit", "°C"),
                                "date": first_temp.get("dateTime", "")
                            }
                        else:
                            doc["temperature"] = {
                                "type": "core_unknown",
                                "value": 0,
                                "unit": "°C",
                                "date": ""
                            }
                    elif isinstance(temp_data, dict):
                        # If tempCore is a dictionary
                        doc["temperature"] = {
                            "type": "core",
                            "value": temp_data.get("value", 0),
                            "unit": temp_data.get("unit", "°C"),
                            "date": temp_data.get("dateTime", "")
                        }
                    else:
                        # If tempCore is empty or unknown type
                        doc["temperature"] = {
                            "type": "core_empty",
                            "value": 0,
                            "unit": "°C",
                            "date": ""
                        }
                elif "tempSkin" in temperature_data:
                    # Skin temperature data
                    temp_data = temperature_data["tempSkin"]
                    doc["temperature"] = {
                        "type": "skin",
                        "value": temp_data.get("value", 0),
                        "unit": temp_data.get("unit", "°C"),
                        "date": temp_data.get("dateTime", "")
                    }
                elif "bodyTemp" in temperature_data:
                    # Body temperature data
                    temp_data = temperature_data["bodyTemp"]
                    doc["temperature"] = {
                        "type": "body",
                        "value": temp_data.get("value", 0),
                        "unit": temp_data.get("unit", "°C"),
                        "date": temp_data.get("dateTime", "")
                    }
                else:
                    # Generic temperature data
                    doc["temperature"] = {
                        "type": "unknown",
                        "value": 0,
                        "unit": "°C",
                        "date": temperature_data.get("dateTime", "")
                    }
            else:
                doc["temperature"] = {
                    "type": "none",
                    "value": 0,
                    "unit": "°C",
                    "date": ""
                }
        except Exception as e:
            print(f"Error parsing temperature data: {e}")
            doc["temperature"] = {
                "type": "none",
                "value": 0,
                "unit": "°C",
                "date": ""
            }

        # Parse weekly activity data
        try:
            if weekly_activity_data:
                doc["weekly_activity"] = {
                    "steps": weekly_activity_data.get("summary", {}).get("steps", 0),
                    "calories_out": weekly_activity_data.get("summary", {}).get("caloriesOut", 0),
                    "active_minutes": weekly_activity_data.get("summary", {}).get("activeMinutes", 0),
                    "sedentary_minutes": weekly_activity_data.get("summary", {}).get("sedentaryMinutes", 0),
                    "lightly_active_minutes": weekly_activity_data.get("summary", {}).get("lightlyActiveMinutes", 0),
                    "fairly_active_minutes": weekly_activity_data.get("summary", {}).get("fairlyActiveMinutes", 0),
                    "very_active_minutes": weekly_activity_data.get("summary", {}).get("veryActiveMinutes", 0),
                    "distance_km": weekly_activity_data.get("summary", {}).get("distances", [{}])[0].get("distance", 0) if weekly_activity_data.get("summary", {}).get("distances") else 0
                }
            else:
                doc["weekly_activity"] = {
                    "steps": 0,
                    "calories_out": 0,
                    "active_minutes": 0,
                    "sedentary_minutes": 0,
                    "lightly_active_minutes": 0,
                    "fairly_active_minutes": 0,
                    "very_active_minutes": 0,
                    "distance_km": 0
                }
        except Exception as e:
            print(f"Error parsing weekly activity data: {e}")
            doc["weekly_activity"] = {
                "steps": 0,
                "calories_out": 0,
                "active_minutes": 0,
                "sedentary_minutes": 0,
                "lightly_active_minutes": 0,
                "fairly_active_minutes": 0,
                "very_active_minutes": 0,
                "distance_km": 0
            }
        
        print(f"✅ Created comprehensive document with {len(doc)} top-level fields")
        print(f"📊 Document fields: {list(doc.keys())}")
        
        return doc
        
    except Exception as e:
        print(f"Error creating comprehensive metrics document: {e}")
        return None 