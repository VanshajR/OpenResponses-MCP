"""
mcp_server.py — Real MCP Tools Server
======================================
This is your MCP (Model Context Protocol) server. It exposes real tools
that any LLM can call, regardless of provider (Groq, Gemini, OpenAI, etc.).

How it works:
  - Uses the official `mcp` Python SDK with `FastMCP` (high-level decorator API)
  - Communicates via `stdio` transport (the industry standard for local MCP)
  - Tools return real live data from the internet — nothing is mocked

Tools provided:
  1. get_weather(city)        → live temperature + wind from Open-Meteo (free API)
  2. get_current_time(tz)     → exact current datetime in any timezone
  3. geocode_city(city)       → resolves a city name to latitude/longitude

Run this server directly to test it:
  python mcp_server.py

Or let agent_loop.py spawn it automatically as a subprocess.
"""

import requests
import json
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# On Windows, Python's zoneinfo module requires the tzdata package.
# This import ensures it's registered before any ZoneInfo() calls.
try:
    import tzdata  # noqa: F401  (pip install tzdata)
except ImportError:
    pass  # Linux/macOS have system tzdata; only needed on Windows
from mcp.server.fastmcp import FastMCP

# Create the FastMCP server instance — give it a name
mcp = FastMCP("OpenResponses Tools")


# ---------------------------------------------------------------------------
# Tool 1: Geocode a city name → lat/lon
# We need this because Open-Meteo weather requires coordinates.
# Called internally by get_weather, but also exposed as its own tool
# so the LLM can use it directly if needed.
# ---------------------------------------------------------------------------
def _geocode(city: str) -> dict:
    """Internal helper: resolve city name to lat/lon via Open-Meteo geocoding."""
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": city, "count": 1, "language": "en", "format": "json"}
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    results = resp.json().get("results", [])
    if not results:
        raise ValueError(f"Could not find city: {city}")
    r = results[0]
    return {
        "city": r.get("name", city),
        "country": r.get("country", ""),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "timezone": r.get("timezone", "UTC"),
    }


@mcp.tool()
def geocode_city(city: str) -> str:
    """
    Resolve a city name to its geographic coordinates (latitude and longitude).

    Use this when you need to find out where a city is located before
    fetching weather data, or whenever a user asks about a city's location.

    Args:
        city: The name of the city (e.g., "Delhi", "London", "Tokyo")

    Returns:
        A JSON string with latitude, longitude, country, and timezone.
    """
    try:
        data = _geocode(city)
        return json.dumps(data)
    except Exception as e:
        return json.dumps({"error": str(e)})


# ---------------------------------------------------------------------------
# Tool 2: Get real-time weather for any city
# Uses Open-Meteo (free, no API key required)
# ---------------------------------------------------------------------------
@mcp.tool()
def get_weather(city: str) -> str:
    """
    Get the current real-world weather for any city.

    Returns live temperature, wind speed, and weather condition.
    Data comes from Open-Meteo — a free, no-key-required weather API.
    This is REAL data, not simulated.

    Args:
        city: The city name (e.g., "Mumbai", "New York", "Berlin")

    Returns:
        A JSON string with temperature (°C), wind speed (km/h), and weather code.
    """
    try:
        # Step 1: Resolve city to coordinates
        geo = _geocode(city)
        lat = geo["latitude"]
        lon = geo["longitude"]
        city_name = geo["city"]
        country = geo["country"]

        # Step 2: Fetch actual weather
        weather_url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat,
            "longitude": lon,
            "current_weather": True,
            "hourly": "relative_humidity_2m",
            "forecast_days": 1,
        }
        w_resp = requests.get(weather_url, params=params, timeout=10)
        w_resp.raise_for_status()
        w_data = w_resp.json()

        cw = w_data.get("current_weather", {})
        temp_c = cw.get("temperature")
        wind_kmh = cw.get("windspeed")
        weather_code = cw.get("weathercode", 0)

        # WMO weather code → human-readable description (subset)
        wmo_descriptions = {
            0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
            45: "Foggy", 48: "Icy fog", 51: "Light drizzle", 53: "Moderate drizzle",
            61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
            71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
            80: "Slight showers", 81: "Moderate showers", 82: "Violent showers",
            95: "Thunderstorm", 96: "Thunderstorm with hail",
        }
        condition = wmo_descriptions.get(weather_code, f"Weather code {weather_code}")

        result = {
            "city": city_name,
            "country": country,
            "temperature_celsius": temp_c,
            "temperature_fahrenheit": round(temp_c * 9 / 5 + 32, 1) if temp_c is not None else None,
            "wind_speed_kmh": wind_kmh,
            "condition": condition,
            "data_source": "Open-Meteo (live)",
            "coordinates": {"lat": lat, "lon": lon},
        }
        return json.dumps(result)

    except Exception as e:
        return json.dumps({"error": str(e), "city": city})


# ---------------------------------------------------------------------------
# Tool 3: Get the current date and time in any timezone
# Uses Python stdlib — no external API needed
# ---------------------------------------------------------------------------
@mcp.tool()
def get_current_time(timezone: str = "UTC") -> str:
    """
    Get the current date and time in any timezone.

    Use this whenever a user asks about the current time, date, or
    wants to know what time it is somewhere in the world.

    Args:
        timezone: IANA timezone name (e.g., "Asia/Kolkata", "America/New_York",
                  "Europe/London", "Asia/Tokyo"). Defaults to "UTC".

    Returns:
        A JSON string with the current datetime components and formatted string.
    """
    try:
        try:
            tz = ZoneInfo(timezone)
        except ZoneInfoNotFoundError:
            # Fallback: try some common aliases
            aliases = {
                "IST": "Asia/Kolkata", "EST": "America/New_York",
                "PST": "America/Los_Angeles", "GMT": "UTC",
                "CST": "America/Chicago", "MST": "America/Denver",
            }
            tz_name = aliases.get(timezone.upper(), "UTC")
            tz = ZoneInfo(tz_name)
            timezone = tz_name  # update for display

        now = datetime.now(tz)
        return json.dumps({
            "timezone": timezone,
            "datetime_iso": now.isoformat(),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "day_of_week": now.strftime("%A"),
            "formatted": now.strftime("%A, %B %d %Y at %I:%M %p %Z"),
        })
    except Exception as e:
        return json.dumps({"error": str(e), "timezone": timezone})


# ---------------------------------------------------------------------------
# Entry point — run via `python mcp_server.py`
# The MCP SDK handles the stdio handshake automatically
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # stdio transport: reads from stdin, writes to stdout
    # This is how agent_loop.py (and tools like Claude Desktop) talk to us
    mcp.run(transport="stdio")
