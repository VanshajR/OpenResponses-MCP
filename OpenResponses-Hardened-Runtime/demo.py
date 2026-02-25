import requests
import json
import os

BASE_URL = "http://localhost:8080"
API_KEY = os.environ.get("RESPONSES_API_KEY", "resp_1a4514b4dc884a4993b6eb6b6251999fc32042b285fdd62f")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

MODELS = {
    "Groq (Llama 3.3 70B)": "groq/llama-3.3-70b-versatile",
    "Groq (Llama 3.1 8B)": "groq/llama-3.1-8b-instant",
    
    # ---------------------------------------------------------
    # Uncomment the models below once you add their respective 
    # API keys to open-responses-cli/.env and restart docker!
    # ---------------------------------------------------------
    # "OpenAI (GPT-4o Mini)": "gpt-4o-mini",
    # "Anthropic (Claude 3.5)": "anthropic/claude-3-5-haiku-latest",
    # "Gemini (Flash 2.5)": "gemini/gemini-2.5-flash"
}

def test_chat(provider_name, model_id):
    print(f"\n--- Testing Chat with {provider_name} ({model_id}) ---")
    payload = {
        "model": model_id,
        "input": "Write a short haiku about coding."
    }
    try:
        r = requests.post(f"{BASE_URL}/responses", headers=HEADERS, json=payload, timeout=60)
        if r.status_code == 200:
            data = r.json()
            print("  [OK] Success! Chat Response:")
            try:
                # The raw API usually puts it in output[0].content or text depending on flavor
                out = data["output"][0]
                if out["type"] == "message":
                    print(f"  {out['content'][0]['text']}")
                else:
                    print(f"  {json.dumps(data, indent=2)[:300]}")
            except Exception as e:
                print(f"Format parsing error: {e}")
                print(json.dumps(data, indent=2))
        else:
            print(f"Error {r.status_code}: {r.text[:300]}")
    except Exception as e:
        print(f"Connection Error: {e}")

def test_tool(provider_name, model_id):
    print(f"\n--- Testing REAL Tool Calling with {provider_name} ({model_id}) ---")
    tools = [
        {
            "type": "function",
            "name": "get_weather",
            "description": "Get current real-world temperature for a given location using coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "latitude": {"type": "number", "description": "Latitude of the location (e.g., 28.6139 for Delhi)"},
                    "longitude": {"type": "number", "description": "Longitude of the location (e.g., 77.2090 for Delhi)"}
                },
                "required": ["latitude", "longitude"]
            }
        }
    ]
    payload = {
        "model": model_id,
        "input": "What is the real current weather in Delhi?",
        "tools": tools,
        "tool_choice": "auto"
    }
    try:
        r = requests.post(f"{BASE_URL}/responses", headers=HEADERS, json=payload, timeout=60)
        if r.status_code == 200:
            data = r.json()
            out = data["output"][0]
            
            if out["type"] == "function_call":
                call_name = out['name']
                call_args = json.loads(out['arguments'])
                print(f"  [1] Model decided to use tool: {call_name}({call_args})")
                
                # --- EXECUTE THE TOOL LOCALLY ---
                if call_name == "get_weather":
                    lat = call_args.get("latitude", 28.6139) # Default to Delhi if model fails
                    lon = call_args.get("longitude", 77.2090)
                    print(f"  [2] Executing REAL tool via Open-Meteo API for Lat: {lat}, Lon: {lon}...")
                    
                    try:
                        # Real API Call using Open-Meteo (No API Key Required)
                        meteo_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true"
                        meteo_res = requests.get(meteo_url, timeout=5)
                        if meteo_res.status_code == 200:
                            weather_data = meteo_res.json().get("current_weather", {})
                            temp = weather_data.get("temperature", "Unknown")
                            wind = weather_data.get("windspeed", "Unknown")
                            observation_data = f"The actual temperature is {temp}°C with wind speed {wind} km/h."
                        else:
                            observation_data = f"Failed to fetch data: HTTP {meteo_res.status_code}"
                    except Exception as e:
                        observation_data = f"API request failed: {e}"
                        
                    print(f"  [3] Real Tool returned: {observation_data}")
                    
                    # --- FEED OBSERVATION BACK TO MODEL ---
                    print("  [4] Sending real observation back to model for final answer...")
                    follow_up_payload = {
                        "model": model_id,
                        # Simulate the conversation history for the stateless Responses API
                        "input": f"User: What is the real current weather in Delhi?\nAssistant: I need to call get_weather(\"Delhi\").\nObservation: {observation_data}\nNow provide the final conversational answer to the user based ONLY on the observation.",
                    }
                    r2 = requests.post(f"{BASE_URL}/responses", headers=HEADERS, json=follow_up_payload, timeout=60)
                    if r2.status_code == 200:
                        final_out = r2.json()["output"][0]
                        if final_out["type"] == "message":
                            print(f"\n  [OK] Final Model Response:\n  {final_out['content'][0]['text']}")
                        else:
                            print(f"\n  [WARN] Unexpected follow-up format: {json.dumps(r2.json(), indent=2)[:300]}")
                    else:
                        print(f"  [FAIL] Follow-up Error {r2.status_code}: {r2.text[:300]}")
            else:
                print(f"  Unexpected format: {json.dumps(data, indent=2)[:300]}")
        else:
            print(f"  [FAIL] Error {r.status_code}: {r.text[:300]}")
    except Exception as e:
        print(f"  [ERROR] Connection Error: {e}")

if __name__ == "__main__":
    print("=======================================================")
    print("Open Responses Hardened CLI Demonstration")
    print("Multi-Provider Chat & Tool Calling via REST API")
    print("=======================================================")
    
    for provider, model in MODELS.items():
        test_chat(provider, model)
        test_tool(provider, model)
    print("\n[OK] Demonstration Complete.")
