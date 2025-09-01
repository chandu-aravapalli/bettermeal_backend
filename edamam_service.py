"""
Edamam Food Database and Recipe Search Service

This service provides methods to interact with Edamam's Food Database API and Recipe Search API.
It implements a smart storage strategy: fresh data for users, normalized data for the database.

NUTRIENT STORAGE STRATEGY:
1. Frontend Display: Nutrients for the user's requested weight (e.g., 242g of grapes)
2. Database Storage: Nutrients normalized to 100g for consistent calculations and comparisons

Benefits:
- Users see accurate nutrients for their specific serving size
- Database stores standardized 100g data for easy scaling and comparisons
- Consistent baseline for all nutrient calculations
- No scaling errors when retrieving from database
"""

import os
import httpx
from typing import Dict, Any, List, Optional
from datetime import datetime
from fastapi import HTTPException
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
    
    async def search_foods_by_barcode(self, barcode: str) -> Dict[str, Any]:
        """
        Search for foods using Edamam's Food Database Parser API with barcode
        
        Args:
            barcode (str): The barcode number to search for
                
        Returns:
            Dict[str, Any]: Dictionary containing:
                - "foods": List of food items with nutrition data
                - "next_url": None (barcode searches don't support pagination)
                - "has_more": False (barcode searches return single results)
        """
        if not barcode.strip():
            return {"foods": [], "next_url": None, "has_more": False}
        
        try:
            # Build API request parameters for barcode search
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "upc": barcode.strip(),  # Use UPC parameter for barcode
            }
            
            url = f"{self.base_url}/api/food-database/v2/parser"
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    url,
                    params=params,
                    headers={
                        "Content-Type": "application/json",
                        "Accept-Encoding": "gzip"
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    parsed_foods = self._parse_food_search_results(data)
                    
                    # Barcode searches don't support pagination
                    return {
                        "foods": parsed_foods,
                        "next_url": None,
                        "has_more": False
                    }
                elif response.status_code == 429:
                    # Rate limited - return empty result
                    print(f"Edamam barcode API rate limited (429) for barcode: {barcode}")
                    return {"foods": [], "next_url": None, "has_more": False}
                else:
                    print(f"Edamam barcode API error: {response.status_code} - {response.text}")
                    return {"foods": [], "next_url": None, "has_more": False}
                    
        except httpx.RequestError as e:
            print(f"Network error calling Edamam barcode API: {e}")
            return {"foods": [], "next_url": None, "has_more": False}
        except Exception as e:
            print(f"Error calling Edamam barcode API: {e}")
            return {"foods": [], "next_url": None, "has_more": False}

    async def search_foods(self, query: str, category: Optional[str] = None, next_url: Optional[str] = None) -> Dict[str, Any]:
        """
        Search for foods using Edamam's Food Database Parser API with pagination support
        
        Args:
            query (str): The search query (e.g., "apple", "chicken breast")
            category (str, optional): Food category filter. Options:
                - "generic-foods": General non-branded foods
                - "packaged-foods": Consumer packaged goods
                - "generic-meals": Composed foods with ingredients
                - "fast-foods": Chain restaurant foods
            next_url (str, optional): Next page URL for pagination
                
        Returns:
            Dict[str, Any]: Dictionary containing:
                - "foods": List of food items with nutrition data
                - "next_url": Next page URL if available
                - "has_more": Boolean indicating if more results exist
        """
        if not query.strip() and not next_url:
            return {"foods": [], "next_url": None, "has_more": False}
        
        try:
            if next_url:
                # Use the next page URL directly
                # The next_url from Edamam already contains app_id and app_key
                url = next_url
                params = {}
            else:
                # Build API request parameters for new search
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
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    parsed_foods = self._parse_food_search_results(data)
                    
                    # Extract pagination info
                    next_url = None
                    has_more = False
                    
                    if "_links" in data and "next" in data["_links"]:
                        next_url = data["_links"]["next"]["href"]
                        has_more = True
                    
                    return {
                        "foods": parsed_foods,
                        "next_url": next_url,
                        "has_more": has_more
                    }
                elif response.status_code == 429:
                    # Rate limited - return empty result
                    print(f"Edamam search API rate limited (429) for query: {query}")
                    return {"foods": [], "next_url": None, "has_more": False}
                else:
                    print(f"Edamam search API error: {response.status_code} - {response.text}")
                    return {"foods": [], "next_url": None, "has_more": False}
                    
        except httpx.RequestError as e:
            print(f"Network error calling Edamam search API: {e}")
            return {"foods": [], "next_url": None, "has_more": False}
        except Exception as e:
            print(f"Error calling Edamam search API: {e}")
            return {"foods": [], "next_url": None, "has_more": False}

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
                    },
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return self._parse_nutrition_results(data)
                else:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Edamam nutrition API error: {response.text}"
                    )
                    
        except httpx.RequestError as e:
            raise HTTPException(status_code=503, detail="Failed to connect to Edamam API")
        except Exception as e:
            raise HTTPException(status_code=500, detail="Failed to get nutrition information")

    async def get_food_nutrition_fresh(self, food_id: str, quantity: float = 100) -> Optional[Dict[str, Any]]:
        """
        Get detailed nutrition information for a food item with smart storage
        
        Args:
            food_id (str): The food ID to get nutrition for
            quantity (float): Quantity in grams (default: 100)
            
        Returns:
            Optional[Dict[str, Any]]: Nutrition data for requested weight, normalized data stored in DB
        """
        try:
            # Always get fresh data from Edamam API for the user's requested weight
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
                
                # Create normalized nutrition data for 100g storage
                # This allows for consistent calculations and comparisons
                normalized_nutrition = self._normalize_nutrition_to_100g(nutrition_info, total_weight)
                
                # Store the normalized nutrition data in MongoDB for future reference
                # Check if food exists to decide whether to update or create
                cached_food = await get_food_by_id(food_id)
                
                if cached_food:
                    # Update existing food with normalized nutrition data
                    updated_food_data = {
                        "food_id": cached_food["food_id"],
                        "name": cached_food.get("name"),
                        "brand_name": cached_food.get("brand_name"),
                        "category": cached_food.get("category"),
                        "photo_url": cached_food.get("photo_url"),
                        "measures": cached_food.get("measures", []),
                        "nutrition_data": normalized_nutrition,  # Store normalized 100g data
                        "total_daily": total_daily,
                        "health_labels": health_labels,
                        "diet_labels": diet_labels,
                        "cautions": cautions,
                        "total_weight": 100.0,  # Always store as 100g for standardization
                        "unit": "g",
                        "nutrients_per_100g": True,  # Flag indicating normalized data
                        "created_at": cached_food.get("created_at"),
                        "updated_at": datetime.utcnow()
                    }
                    await save_food(updated_food_data)
                else:
                    # Create new food entry with normalized nutrition data
                    food_data = {
                        "food_id": food_id,
                        "name": food_name,
                        "brand_name": None,
                        "category": None,  # Will be updated when we have parser data
                        "nutrition_data": normalized_nutrition,  # Store normalized 100g data
                        "measures": [],
                        "photo_url": None,  # Will be updated when we have parser data
                        "health_labels": health_labels,
                        "diet_labels": diet_labels,
                        "cautions": cautions,
                        "total_weight": 100.0,  # Always store as 100g for standardization
                        "total_daily": total_daily,
                        "unit": "g",
                        "nutrients_per_100g": True,  # Flag indicating normalized data
                    }
                    await save_food(food_data)
                
                # Return the original nutrition data for the user's requested weight
                nutrition_data["from_cache"] = False
                nutrition_data["nutrients_per_100g"] = False  # Indicate this is for specific weight
                return nutrition_data
            else:
                return None
                
        except Exception as e:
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
            return False

    def _parse_food_search_results(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Parse food search results from Edamam API response with macronutrient information
        
        Args:
            data (Dict[str, Any]): Raw API response from parser endpoint
            
        Returns:
            List[Dict[str, Any]]: Parsed food items with nutrition data
        """
        food_items = []
        
        # Process parsed section (top result) first
        if data.get('parsed') and data['parsed']:
            try:
                parsed = data['parsed'][0]
                food = parsed.get('food', {})
                if food:
                    # Extract macronutrients from the parsed food
                    nutrients = food.get('nutrients', {})
                    measures = food.get('measures', [])
                    
                    # Ensure data types and extract macronutrients per 100g
                    if not isinstance(measures, list):
                        measures = []
                    if not isinstance(nutrients, dict):
                        nutrients = {}
                    
                    calories = self._extract_nutrient_value(nutrients.get('ENERC_KCAL', {}))
                    protein = self._extract_nutrient_value(nutrients.get('PROCNT', {}))
                    fat = self._extract_nutrient_value(nutrients.get('FAT', {}))
                    carbs = self._extract_nutrient_value(nutrients.get('CHOCDF', {}))
                    
                    food_items.append({
                        'foodId': food.get('foodId'),
                        'label': food.get('label'),
                        'brand': food.get('brand'),
                        'category': food.get('category'),
                        'foodContentsLabel': food.get('foodContentsLabel'),
                        'image': food.get('image'),
                        'isTopResult': True,
                        'calories': calories,
                        'protein': protein,
                        'fat': fat,
                        'carbohydrates': carbs,
                        'defaultWeight': 100.0,
                        'defaultMeasure': 'g',
                        'measures': measures,
                        'nutrients': nutrients,
                        'nutrients_per_100g': True  # Flag indicating nutrients are per 100g
                    })
            except Exception as e:
                pass
        
        # Process hints array (all other results)
        if data.get('hints'):
            for hint in data['hints']:
                try:
                    food = hint.get('food', {})
                    if food:
                        # Extract macronutrients from hint food
                        nutrients = food.get('nutrients', {})
                        measures = food.get('measures', [])
                        
                        # Ensure data types and extract macronutrients per 100g
                        if not isinstance(measures, list):
                            measures = []
                        if not isinstance(nutrients, dict):
                            nutrients = {}
                        
                        calories = self._extract_nutrient_value(nutrients.get('ENERC_KCAL', {}))
                        protein = self._extract_nutrient_value(nutrients.get('PROCNT', {}))
                        fat = self._extract_nutrient_value(nutrients.get('FAT', {}))
                        carbs = self._extract_nutrient_value(nutrients.get('CHOCDF', {}))
                        
                        food_items.append({
                            'foodId': food.get('foodId'),
                            'label': food.get('label'),
                            'brand': food.get('brand'),
                            'category': food.get('category'),
                            'foodContentsLabel': food.get('foodContentsLabel'),
                            'image': food.get('image'),
                            'isTopResult': False,
                            'calories': calories,
                            'protein': protein,
                            'fat': fat,
                            'carbohydrates': carbs,
                                                    'defaultWeight': 100.0,
                        'defaultMeasure': 'g',
                            'measures': measures,
                            'nutrients': nutrients,
                            'nutrients_per_100g': True  # Flag indicating nutrients are per 100g
                        })
                except Exception as e:
                    pass
        
        return food_items
    
    def _extract_nutrient_value(self, nutrient_data: Any) -> float:
        """
        Extract nutrient value from Edamam API response (already per 100g)
        
        Args:
            nutrient_data: Nutrient data from Edamam API (can be dict or direct float)
            
        Returns:
            float: Nutrient value per 100g
        """
        if isinstance(nutrient_data, (int, float)):
            return float(nutrient_data)
        
        if isinstance(nutrient_data, dict) and 'quantity' in nutrient_data:
            return nutrient_data.get('quantity', 0.0)
        
        return 0.0

    def _normalize_nutrition_to_100g(self, nutrition_data: Dict[str, Any], original_weight: float) -> Dict[str, Any]:
        """
        Normalize nutrition data to 100g for consistent storage and calculations
        
        Args:
            nutrition_data: Original nutrition data from Edamam API
            original_weight: Original weight in grams
            
        Returns:
            Dict containing nutrition data normalized to 100g
        """
        if original_weight == 100.0:
            return nutrition_data
        
        normalized_nutrition = {}
        scale_factor = 100.0 / original_weight
        
        for nutrient_code, nutrient_info in nutrition_data.items():
            if isinstance(nutrient_info, dict) and "quantity" in nutrient_info:
                # Handle structured nutrient data
                original_quantity = nutrient_info["quantity"]
                normalized_quantity = original_quantity * scale_factor
                
                normalized_nutrition[nutrient_code] = {
                    **nutrient_info,
                    "quantity": normalized_quantity
                }
            elif isinstance(nutrient_info, (int, float)):
                # Handle direct numeric values
                normalized_nutrition[nutrient_code] = nutrient_info * scale_factor
            else:
                # Handle other data types (strings, etc.) without modification
                normalized_nutrition[nutrient_code] = nutrient_info
        
        return normalized_nutrition

    def _parse_nutrition_results(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Parse nutrition results from Edamam Nutrients API response
        
        Args:
            data (Dict[str, Any]): Raw API response
            
        Returns:
            Optional[Dict[str, Any]]: Parsed nutrition information
        """
        try:
            # Check if we have the expected structure
            if not data.get('totalNutrients'):
                return None
            
            # Extract nutrition data directly from totalNutrients
            nutrition_data = data.get('totalNutrients', {})
            total_daily = data.get('totalDaily', {})
            total_weight = data.get('totalWeight', 100.0)
            calories = data.get('calories', 0)
            health_labels = data.get('healthLabels', [])
            diet_labels = data.get('dietLabels', [])
            cautions = data.get('cautions', [])
            
            # Try to get food name from ingredients
            food_name = "Unknown Food"
            if data.get('ingredients') and data['ingredients']:
                ingredient = data['ingredients'][0]
                if ingredient.get('parsed') and ingredient['parsed']:
                    parsed_item = ingredient['parsed'][0]
                    # The 'food' field is a string, not a dictionary
                    food_name = parsed_item.get('food', 'Unknown Food')
            
            return {
                'food': food_name,
                'nutrition': nutrition_data,
                'totalDaily': total_daily,
                'totalWeight': total_weight,
                'calories': calories,
                'healthLabels': health_labels,
                'dietLabels': diet_labels,
                'cautions': cautions,
            }
            
        except Exception as e:
            return None 

 