import httpx
import os
from typing import List, Optional, Dict, Any
from fastapi import HTTPException

class RecipeService:
    """
    Service class for handling Edamam Recipe Search API calls
    """
    
    def __init__(self):
        # Load Edamam Recipe API credentials from environment
        self.app_id = os.getenv("EDAMAM_RECIPE_APP_ID")
        self.app_key = os.getenv("EDAMAM_RECIPE_APP_KEY")
        self.base_url = "https://api.edamam.com/api/recipes/v2"
        
        if not self.app_id or not self.app_key:
            print("WARNING: Edamam Recipe API credentials not found!")
            print("Please check: https://developer.edamam.com/edamam-recipe-api")
            raise ValueError("Edamam Recipe API credentials not found in environment variables")
    
    async def search_recipes(
        self, 
        query: str = "",
        diet: Optional[str] = None,
        health: Optional[List[str]] = None,
        cuisine_type: Optional[str] = None,
        meal_type: Optional[str] = None,
        dish_type: Optional[str] = None,
        calories: Optional[str] = None,
        time: Optional[str] = None,
        excluded: Optional[List[str]] = None,
        image_size: Optional[str] = None,
        beta: bool = False,
        max_results: int = 20,
        from_result: int = 1,
        to_result: int = 20
    ) -> Dict[str, Any]:
        """
        Search for recipes using Edamam Recipe Search API v2
        
        Args:
            query (str): Search query (e.g., "chicken pasta")
            diet (str, optional): Diet type (balanced, high-fiber, high-protein, low-carb, low-fat, low-sodium)
            health (List[str], optional): Health labels (alcohol-free, dairy-free, gluten-free, etc.)
            cuisine_type (str, optional): Cuisine type (american, asian, italian, etc.)
            meal_type (str, optional): Meal type (breakfast, lunch/dinner, snack, etc.)
            dish_type (str, optional): Dish type (main course, soup, salad, etc.)
            calories (str, optional): Calorie range (e.g., "0-100", "100-300")
            time (str, optional): Cooking time range (e.g., "0-30", "30-60")
            excluded (List[str], optional): Ingredients to exclude
            image_size (str, optional): Image size (THUMBNAIL, SMALL, REGULAR, LARGE)
            beta (bool): Enable beta features
            max_results (int): Maximum number of results to return
            from_result (int): Starting index for pagination (1-based)
            to_result (int): Ending index for pagination (1-based)
            
        Returns:
            Dict[str, Any]: Recipe search results
            
        Raises:
            HTTPException: If API call fails
        """
        try:
            # Check if credentials are available
            if not self.app_id or not self.app_key:
                raise HTTPException(status_code=500, detail="Edamam Recipe API credentials not configured")
            
            print(f"=== SEARCH RECIPES DEBUG ===")
            print(f"Query: {query}")
            print(f"From: {from_result}, To: {to_result}")
            print("================================")
            
            # Build initial API request parameters
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "type": "public",
                "q": query.strip() if query else "",
            }
            
            # Add optional parameters
            if diet:
                params["diet"] = diet
            if health:
                params["health"] = health
            if cuisine_type:
                params["cuisineType"] = cuisine_type
            if meal_type:
                params["mealType"] = meal_type
            if dish_type:
                params["dishType"] = dish_type
            if calories:
                params["calories"] = calories
            if time:
                params["time"] = time
            if excluded:
                params["excluded"] = excluded
            if image_size:
                params["imageSize"] = image_size
            if beta:
                params["beta"] = "true"
            
            # Collect all hits using the _links.next.href pagination
            all_hits = []
            total_count = 0
            current_url = self.base_url
            current_params = params.copy()
            page_count = 0
            
            # Calculate how many pages we need to fetch
            pages_needed = (to_result + 19) // 20  # Ceiling division
            
            print(f"=== PAGINATION DEBUG ===")
            print(f"Need to fetch {pages_needed} pages to get {to_result} results")
            print("================================")
            
            async with httpx.AsyncClient() as client:
                while len(all_hits) < to_result and page_count < pages_needed:
                    page_count += 1
                    
                    print(f"=== FETCHING PAGE {page_count} ===")
                    print(f"URL: {current_url}")
                    print(f"Current hits: {len(all_hits)}")
                    print("================================")
                    
                    # Make the API request
                    response = await client.get(
                        current_url,
                        params=current_params,
                        headers={
                            "Content-Type": "application/json",
                            "Accept-Encoding": "gzip"
                        }
                    )
                    
                    if response.status_code == 200:
                        data = response.json()
                        hits = data.get("hits", [])
                        total_count = data.get("count", 0)
                        
                        if not hits:  # No more results
                            break
                            
                        all_hits.extend(hits)
                        
                        print(f"=== PAGE {page_count} RESPONSE ===")
                        print(f"Status: {response.status_code}")
                        print(f"Count: {total_count}")
                        print(f"Hits in this page: {len(hits)}")
                        print(f"Total hits collected: {len(all_hits)}")
                        print("================================")
                        
                        # Get the next page URL from _links.next.href
                        links = data.get("_links", {})
                        next_link = links.get("next", {})
                        next_href = next_link.get("href")
                        
                        if next_href:
                            # Parse the next URL and parameters
                            from urllib.parse import urlparse, parse_qs
                            parsed_url = urlparse(next_href)
                            current_url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
                            current_params = parse_qs(parsed_url.query)
                            # Convert list values to single values for httpx
                            current_params = {k: v[0] if v else "" for k, v in current_params.items()}
                        else:
                            # No more pages available
                            print("No more pages available")
                            break
                    else:
                        print(f"API Error: {response.status_code} - {response.text}")
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=f"Edamam Recipe API error: {response.text}"
                        )
            
            # Check if we have enough results
            if len(all_hits) < from_result:
                # Not enough results available
                sliced_data = {
                    "count": total_count,
                    "from": from_result,
                    "to": from_result - 1,  # No results
                    "hits": []
                }
                print(f"=== NO RESULTS DEBUG ===")
                print(f"Requested from: {from_result}, but only have {len(all_hits)} results")
                print("================================")
                return sliced_data
            
            # Slice the results to match the requested pagination
            start_index = from_result - 1  # Convert to 0-based indexing
            end_index = min(to_result, len(all_hits))
            
            # Slice the hits array
            sliced_hits = all_hits[start_index:end_index]
            
            # Create a new response with the sliced data
            sliced_data = {
                "count": total_count,
                "from": from_result,
                "to": end_index,
                "hits": sliced_hits
            }
            
            print(f"=== FINAL SLICE DEBUG ===")
            print(f"Total hits collected: {len(all_hits)}")
            print(f"Requested slice: {from_result}-{to_result}")
            print(f"Actual slice: {start_index}-{end_index}")
            print(f"Sliced hits count: {len(sliced_hits)}")
            print("================================")
            
            return sliced_data
                    
        except httpx.RequestError as e:
            print(f"Network error: {e}")
            raise HTTPException(status_code=503, detail="Failed to connect to Edamam Recipe API")
        except Exception as e:
            print(f"Unexpected error in search_recipes: {e}")
            import traceback
            traceback.print_exc()
            raise HTTPException(status_code=500, detail=f"Failed to search recipes: {str(e)}")
    
    async def get_recipe_by_id(self, recipe_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific recipe by its ID
        
        Args:
            recipe_id (str): The recipe ID
            
        Returns:
            Optional[Dict[str, Any]]: Recipe details
        """
        try:
            url = f"{self.base_url}/{recipe_id}"
            
            params = {
                "app_id": self.app_id,
                "app_key": self.app_key,
                "type": "public",
            }
            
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
                    return response.json()
                else:
                    print(f"Error getting recipe {recipe_id}: {response.status_code}")
                    return None
                    
        except Exception as e:
            print(f"Error getting recipe {recipe_id}: {e}")
            return None
    
    def parse_recipe_results(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        try:
            recipes = []
            hits = data.get("hits", [])
            
            for i, hit in enumerate(hits):
                try:
                    if not isinstance(hit, dict):
                        continue
                    recipe = hit.get("recipe", {})
                    if not isinstance(recipe, dict):
                        continue
                    parsed_recipe = {
                        "id": recipe.get("uri", "").split("#")[-1] if recipe.get("uri") else f"recipe_{i}",
                        "name": recipe.get("label", "Unknown Recipe"),
                        "image": recipe.get("image", ""),
                        "source": recipe.get("source", ""),
                        "url": recipe.get("url", ""),
                        "yield": recipe.get("yield", 1),
                        "calories": recipe.get("calories", 0),
                        "total_time": recipe.get("totalTime", 0),
                        "cuisine_type": recipe.get("cuisineType", []),
                        "meal_type": recipe.get("mealType", []),
                        "dish_type": recipe.get("dishType", []),
                        "diet_labels": recipe.get("dietLabels", []),
                        "health_labels": recipe.get("healthLabels", []),
                        "cautions": recipe.get("cautions", []),
                        "ingredients": recipe.get("ingredients", []),
                        "total_nutrients": recipe.get("totalNutrients", {}),
                        "total_daily": recipe.get("totalDaily", {}),
                    }
                    recipes.append(parsed_recipe)
                except Exception as e:
                    continue
            return recipes
        except Exception as e:
            return [] 