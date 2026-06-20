import requests
from langchain_core.tools import tool

@tool
def get_weather(location: str = "") -> str:
    """Get the current weather for a given location. Pass an empty string to get the weather for the system's current location."""
    lat, lon = None, None
    resolved_location = location
    
    # 1. Get system location if no location is provided
    if not location or location.lower() in ["my location", "current location", "here", "system"]:
        try:
            ip_response = requests.get("http://ip-api.com/json/", timeout=5.0)
            ip_response.raise_for_status()
            ip_data = ip_response.json()
            if ip_data.get("status") == "success":
                lat = ip_data["lat"]
                lon = ip_data["lon"]
                resolved_location = ip_data.get("city", "your location")
            else:
                return "Error determining system location from IP."
        except requests.RequestException as e:
            return f"Failed to get system location: {e}"
    else:
        # 2. Geocode the requested location if a specific city is provided
        try:
            geocode_url = f"https://geocoding-api.open-meteo.com/v1/search?name={location}&count=1"
            geocode_response = requests.get(geocode_url, timeout=5.0)
            geocode_response.raise_for_status()
            geocode_data = geocode_response.json()
            
            if not geocode_data.get("results"):
                return f"Could not find coordinates for location: {location}"
                
            lat = geocode_data["results"][0]["latitude"]
            lon = geocode_data["results"][0]["longitude"]
            resolved_location = geocode_data["results"][0].get("name", location)
        except requests.RequestException as e:
            return f"Failed to geocode location '{location}': {e}"

    # 3. Fetch weather using Open-Meteo
    try:
        weather_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true"
        weather_response = requests.get(weather_url, timeout=5.0)
        weather_response.raise_for_status()
        weather_data = weather_response.json()
        
        current = weather_data.get("current_weather", {})
        temp = current.get("temperature")
        windspeed = current.get("windspeed")
        
        return f"The current weather in {resolved_location} is {temp}°C with wind speeds of {windspeed} km/h."
    except requests.RequestException as e:
        return f"Failed to fetch weather data: {e}"