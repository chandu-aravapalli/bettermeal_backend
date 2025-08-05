import httpx
import os
from typing import List, Optional, Dict, Any
from fastapi import HTTPException
from datetime import datetime
from database import get_food_by_id, save_food

class EdamamService:
    """
    Service class for handling Edamam Food Database API calls
    Currently supports autocomplete, food search, and nutrition functionality
    """
    
    def __init__(self):
        # Load Edamam credentials from environment
        self.app_id = os.getenv("EDAMAM_APP_ID")
        self.app_key = os.getenv("EDAMAM_APP_KEY")
        self.base_url = "https://api.edamam.com"
        
        if not self.app_id or not self.app_key:
            raise ValueError("Edamam API credentials not found in environment variables")
    
    async def get_autocomplete_suggestions(self, query: str) -> List[str]:
        """
        Get food name suggestions for autocomplete
        
        Args:
            query (str): The search query (e.g., "apple")
            
        Returns:
            List[str]: List of food name suggestions
            
        Raises:
            HTTPException: If API call fails
        """
        if not query.strip():
            return []
        
        try:
            # Build API request parameters
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "q": query.strip()
            }
            
            url = f"{self.base_url}/auto-complete"
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url, 
                    params=params, 
                    headers={
                        "Content-Type": "application/json",
                        "Accept-Encoding": "gzip"
                    }
                )
                
                if response.status_code == 200:
                    suggestions = response.json()
                    
                    # Log raw response
                    print("=== EDAMAM AUTOCOMPLETE RAW RESPONSE ===")
                    print(f"Query: {query}")
                    print(f"URL: {url}")
                    print(f"Response: {suggestions}")
                    print("=== END AUTOCOMPLETE RESPONSE ===\n")
                    
                    return suggestions
                else:
                    print(f"Edamam API error: {response.status_code} - {response.text}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Edamam API error: {response.text}"
                    )
                    
        except httpx.RequestError as e:
            print(f"Network error calling Edamam API: {e}")
            raise HTTPException(status_code=503, detail="Failed to connect to Edamam API")
        except Exception as e:
            print(f"Error calling Edamam autocomplete API: {e}")
            raise HTTPException(status_code=500, detail="Failed to get autocomplete suggestions")

    async def search_foods(self, query: str, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Search for foods using Edamam's Food Database Parser API
        
        Args:
            query (str): The search query (e.g., "apple", "chicken breast")
            category (str, optional): Food category filter. Options:
                - "generic-foods": General non-branded foods
                - "packaged-foods": Consumer packaged goods
                - "generic-meals": Composed foods with ingredients
                - "fast-foods": Chain restaurant foods
                
        Returns:
            List[Dict[str, Any]]: List of food items with nutrition data
            
        Raises:
            HTTPException: If API call fails
        """
        if not query.strip():
            return []
        
        try:
            # Build API request parameters
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "ingr": query.strip(),
            }
            
            # Add category if specified
            if category:
                params["category"] = category
            
            url = f"{self.base_url}/api/food-database/v2/parser"
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url,
                    params=params,
                    headers={
                        "Content-Type": "application/json",
                        "Accept-Encoding": "gzip"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    # Log raw response
                    print("=== EDAMAM PARSER RAW RESPONSE ===")
                    print(f"Query: {query}")
                    print(f"Category: {category}")
                    print(f"URL: {url}")
                    print(f"Response: {data}")
                    print("=== END PARSER RESPONSE ===\n")
                    
                    return self._parse_food_search_results(data)
                else:
                    print(f"Edamam search API error: {response.status_code} - {response.text}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Edamam search API error: {response.text}"
                    )
                    
        except httpx.RequestError as e:
            print(f"Network error calling Edamam search API: {e}")
            raise HTTPException(status_code=503, detail="Failed to connect to Edamam API")
        except Exception as e:
            print(f"Error calling Edamam search API: {e}")
            raise HTTPException(status_code=500, detail="Failed to search foods")

    async def get_food_nutrition(self, food_id: str, quantity: float = 100) -> Optional[Dict[str, Any]]:
        """
        Get detailed nutrition information for a food item using Nutrients API
        
        Args:
            food_id (str): Edamam food ID
            quantity (float): Quantity in grams (default: 100g)
            
        Returns:
            Optional[Dict[str, Any]]: Detailed nutrition information
            
        Raises:
            HTTPException: If API call fails
        """
        try:
            # Build request body for Nutrients API
            request_body = {
                "ingredients": [
                    {
                        "quantity": quantity,
                        "measureURI": "http://www.edamam.com/ontologies/edamam.owl#Measure_gram",
                        "foodId": food_id,
                    }
                ]
            }
            
            url = f"{self.base_url}/api/food-database/v2/nutrients"
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
            }
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    params=params,
                    json=request_body,
                    headers={
                        "Content-Type": "application/json",
                        "Accept-Encoding": "gzip"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    # Log raw response
                    print("=== EDAMAM NUTRIENTS RAW RESPONSE ===")
                    print(f"Food ID: {food_id}")
                    print(f"Quantity: {quantity}g")
                    print(f"URL: {url}")
                    print(f"Request Body: {request_body}")
                    print(f"Response: {data}")
                    print("=== END NUTRIENTS RESPONSE ===\n")
                    
                    return self._parse_nutrition_results(data)
                else:
                    print(f"Edamam nutrition API error: {response.status_code} - {response.text}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Edamam nutrition API error: {response.text}"
                    )
                    
        except httpx.RequestError as e:
            print(f"Network error calling Edamam nutrition API: {e}")
            raise HTTPException(status_code=503, detail="Failed to connect to Edamam API")
        except Exception as e:
            print(f"Error calling Edamam nutrition API: {e}")
            raise HTTPException(status_code=500, detail="Failed to get nutrition information")

    async def get_food_nutrition_with_caching(self, food_id: str, quantity: float = 100) -> Optional[Dict[str, Any]]:
        """
        Get detailed nutrition information for a food item with caching
        
        Args:
            food_id (str): The food ID to get nutrition for
            quantity (float): Quantity in grams (default: 100)
            
        Returns:
            Optional[Dict[str, Any]]: Nutrition data with caching info
        """
        try:
            # Check if nutrition data is cached in MongoDB
            cached_food = await get_food_by_id(food_id)
            
            if cached_food and cached_food.get("nutrition_data"):
                # Calculate nutrition for the requested quantity
                nutrition_data = cached_food["nutrition_data"]
                calculated_nutrition = {}
                
                # Scale nutrition values based on quantity (assuming original is per 100g)
                scale_factor = quantity / 100.0
                
                for nutrient_code, nutrient_info in nutrition_data.items():
                    if isinstance(nutrient_info, dict) and "quantity" in nutrient_info:
                        calculated_nutrition[nutrient_code] = {
                            **nutrient_info,
                            "quantity": nutrient_info["quantity"] * scale_factor
                        }
                
                # Create response with calculated nutrition
                response = {
                    "food": cached_food["name"],
                    "foodId": food_id,
                    "totalWeight": quantity,
                    "nutrition": calculated_nutrition,
                    "totalDaily": cached_food.get("total_daily", {}),
                    "healthLabels": cached_food.get("health_labels", []),
                    "dietLabels": cached_food.get("diet_labels", []),
                    "cautions": cached_food.get("cautions", []),
                    "from_cache": True
                }
                
                return response
            
            # If not cached, get from Edamam API
            nutrition_data = await self.get_food_nutrition(food_id, quantity)
            
            if nutrition_data:
                # Extract all the fields from the nutrition response
                food_name = nutrition_data.get("food", "Unknown Food")
                nutrition_info = nutrition_data.get("nutrition", {})
                total_daily = nutrition_data.get("totalDaily", {})
                health_labels = nutrition_data.get("healthLabels", [])
                diet_labels = nutrition_data.get("dietLabels", [])
                cautions = nutrition_data.get("cautions", [])
                total_weight = nutrition_data.get("totalWeight", 100.0)
                
                # Cache the nutrition data in MongoDB
                if cached_food:
                    # Update existing food with nutrition data and additional fields
                    updated_food_data = {
                        **cached_food,
                        "nutrition_data": nutrition_info,
                        "total_daily": total_daily,
                        "health_labels": health_labels,
                        "diet_labels": diet_labels,
                        "cautions": cautions,
                        "total_weight": total_weight,
                        "unit": "g",
                        "updated_at": datetime.utcnow()
                    }
                    await save_food(updated_food_data)
                else:
                    # Create new food entry with nutrition data and additional fields
                    food_data = {
                        "food_id": food_id,
                        "name": food_name,
                        "brand_name": None,
                        "category": None,  # Will be updated when we have parser data
                        "nutrition_data": nutrition_info,
                        "measures": [],
                        "photo_url": None,  # Will be updated when we have parser data
                        "health_labels": health_labels,
                        "diet_labels": diet_labels,
                        "cautions": cautions,
                        "total_weight": total_weight,
                        "total_daily": total_daily,
                        "unit": "g",
                    }
                    await save_food(food_data)
                
                nutrition_data["from_cache"] = False
                return nutrition_data
            else:
                return None
                
        except Exception as e:
            print(f"Error getting nutrition data with caching: {e}")
            return None

    async def update_food_metadata(self, food_id: str, name: str, brand_name: Optional[str] = None, 
                                  category: Optional[str] = None, photo_url: Optional[str] = None, 
                                  measures: Optional[List[Dict[str, Any]]] = None) -> bool:
        """
        Update food metadata with parser data
        
        Args:
            food_id (str): The food ID to update
            name (str): Food name
            brand_name (Optional[str]): Brand name
            category (Optional[str]): Food category
            photo_url (Optional[str]): Photo URL
            measures (Optional[List[Dict[str, Any]]]): Available measures
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Check if food exists in cache
            cached_food = await get_food_by_id(food_id)
            
            if cached_food:
                # Update existing food with metadata
                updated_food_data = {
                    **cached_food,
                    "name": name,
                    "brand_name": brand_name,
                    "category": category,
                    "photo_url": photo_url,  # This comes from the "image" field in parser response
                    "measures": measures or cached_food.get("measures", []),
                    "updated_at": datetime.utcnow()
                }
                await save_food(updated_food_data)
            else:
                # Create new food entry with metadata
                food_data = {
                    "food_id": food_id,
                    "name": name,
                    "brand_name": brand_name,
                    "category": category,
                    "photo_url": photo_url,  # This comes from the "image" field in parser response
                    "measures": measures or [],
                    "nutrition_data": {},
                    "health_labels": [],
                    "diet_labels": [],
                    "cautions": [],
                    "total_weight": 100.0,
                    "total_daily": {},
                }
                await save_food(food_data)
            
            return True
            
        except Exception as e:
            print(f"Error updating food metadata: {e}")
            return False

    def _parse_food_search_results(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse food search results from Edamam API response
        
        Args:
            data (Dict[str, Any]): Raw API response
            
        Returns:
            List[Dict[str, Any]]: Parsed food items
        """
        food_items = []
        
        # Process parsed section (top result) first
        if data.get('parsed') and data['parsed']:
            try:
                parsed = data['parsed'][0]
                food = parsed.get('food', {})
                if food:
                    food_items.append({
                        'foodId': food.get('foodId'),
                        'label': food.get('label'),
                        'brand': food.get('brand'),
                        'category': food.get('category'),
                        'foodContentsLabel': food.get('foodContentsLabel'),
                        'image': food.get('image'),
                        'isTopResult': True,  # Mark as top result
                    })
            except Exception as e:
                print(f"Error parsing top result: {e}")
        
        # Process hints array (all other results)
        if data.get('hints'):
            for hint in data['hints']:
                try:
                    food = hint.get('food', {})
                    if food:
                        food_items.append({
                            'foodId': food.get('foodId'),
                            'label': food.get('label'),
                            'brand': food.get('brand'),
                            'category': food.get('category'),
                            'foodContentsLabel': food.get('foodContentsLabel'),
                            'image': food.get('image'),
                            'isTopResult': False,
                        })
                except Exception as e:
                    print(f"Error parsing food hint: {e}")
        
        return food_items

    def _parse_nutrition_results(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Parse nutrition results from Edamam Nutrients API response
        
        Args:
            data (Dict[str, Any]): Raw API response
            
        Returns:
            Optional[Dict[str, Any]]: Parsed nutrition information
        """
        try:
            if data.get('ingredients') and data['ingredients']:
                ingredient = data['ingredients'][0]
                if ingredient.get('parsed') and ingredient['parsed']:
                    parsed = ingredient['parsed'][0]
                    
                    # Debug: Print all nutrients data
                    print("=== EDAMAM NUTRITION DATA ===")
                    print(f"Total Weight: {data.get('totalWeight', 0)}g")
                    print(f"Calories: {data.get('calories', 0)} kcal")
                    print(f"Health Labels: {data.get('healthLabels', [])}")
                    print(f"Diet Labels: {data.get('dietLabels', [])}")
                    print(f"Cautions: {data.get('cautions', [])}")
                    
                    # Print all nutrients
                    total_nutrients = data.get('totalNutrients', {})
                    print("\n=== ALL NUTRIENTS ===")
                    for nutrient_code, nutrient_data in total_nutrients.items():
                        print(f"{nutrient_code}: {nutrient_data.get('label', 'Unknown')} - {nutrient_data.get('quantity', 0)} {nutrient_data.get('unit', '')}")
                    
                    # Print daily values
                    total_daily = data.get('totalDaily', {})
                    print("\n=== DAILY VALUES ===")
                    for nutrient_code, daily_data in total_daily.items():
                        print(f"{nutrient_code}: {daily_data.get('label', 'Unknown')} - {daily_data.get('quantity', 0)}%")
                    
                    print("=== END NUTRITION DATA ===\n")
                    
                    return {
                        'food': parsed.get('food', {}),
                        'nutrition': data.get('totalNutrients', {}),
                        'totalDaily': data.get('totalDaily', {}),
                        'totalWeight': data.get('totalWeight', 0),
                        'calories': data.get('calories', 0),
                        'healthLabels': data.get('healthLabels', []),
                        'dietLabels': data.get('dietLabels', []),
                        'cautions': data.get('cautions', []),
                    }
        except Exception as e:
            print(f"Error parsing nutrition results: {e}")
        
        return None 