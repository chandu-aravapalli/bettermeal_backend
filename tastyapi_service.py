import os
import httpx
from typing import Dict, Any

class TastyAPIService:
    def __init__(self):
        self.base_url = "https://tastyapi.com"
        self.api_key = os.getenv("TASTY_API_KEY")
        self.available = bool(self.api_key)
    
    async def analyze_food_image(self, image_data: bytes, image_filename: str) -> Dict[str, Any]:
        """
        Analyze a food image using TastyAPI's /analyze-image endpoint
        
        Args:
            image_data: Raw image bytes
            image_filename: Name of the image file
            
        Returns:
            Dict containing the analysis results or error information
        """
        if not self.available:
            return {"error": "TastyAPI service not available"}
        
        url = f"{self.base_url}/analyze-image"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        
        try:
            files = {"image": (image_filename, image_data, "image/jpeg")}
            
            async with httpx.AsyncClient() as client:
                response = await client.post(url, headers=headers, files=files, timeout=30.0)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "success": True,
                    "analysis": data.get("analysis", {}),
                    "raw_response": data
                }
            else:
                return {
                    "success": False,
                    "error": f"TastyAPI error: {response.status_code}",
                    "status_code": response.status_code
                }
                
        except httpx.TimeoutException:
            return {"success": False, "error": "Request timed out", "status_code": 408}
        except Exception as e:
            return {"success": False, "error": f"Request failed: {str(e)}", "status_code": 500}
    

