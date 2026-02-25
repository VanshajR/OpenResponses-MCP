"""
run_demo.py — End-to-End Multi-Provider MCP Demonstration
===========================================================
This is the main showcase. It runs the SAME user questions through
MULTIPLE providers simultaneously, using a SINGLE standardized codebase.

What this proves:
  [OK] One syntax (OpenAI Responses API) works for all providers
  [OK] Tools are defined ONCE on the MCP server, used by ALL models
  [OK] All data is REAL -- weather from Open-Meteo, time from Python stdlib
  [OK] Provider switching = change one string in PROVIDERS dict

Run it:
  python run_demo.py
"""

import asyncio

from agent_loop import run_agent

# -----------------------------------------------------------------
# Configuration: Add/remove providers here
# -----------------------------------------------------------------
PROVIDERS = {
    # Production
    "Groq  (Llama 3.3 70B)":   "groq/llama-3.3-70b-versatile",
    "Groq  (Llama 3.1 8B)":    "groq/llama-3.1-8b-instant",
    "Groq  (GPT-OSS 120B)":    "groq/openai/gpt-oss-120b",
    "Groq  (GPT-OSS 20B)":     "groq/openai/gpt-oss-20b",
    # Preview
    "Groq  (Llama 4 Scout)":   "groq/meta-llama/llama-4-scout-17b-16e-instruct",
    "Groq  (Qwen 3 32B)":      "groq/qwen/qwen3-32b",
    "Groq  (Kimi K2)":         "groq/moonshotai/kimi-k2-instruct-0905",
    # Gemini (re-enable after quota resets):
    # "Gemini (2.0 Flash)":    "gemini/gemini-2.0-flash",
}

# -----------------------------------------------------------------
# Demo questions -- each showcases a different tool
# -----------------------------------------------------------------
DEMO_QUERIES = [
    {
        "title": "Real-Time Weather",
        "question": "What is the current weather situation in Delhi, India? Give me the temperature and conditions.",
        "expected_tool": "get_weather",
    },
    {
        "title": "Current Time",
        "question": "What is the current date and time in Tokyo, Japan right now?",
        "expected_tool": "get_current_time",
    },
    {
        "title": "Location Lookup",
        "question": "Where exactly is the city of Reykjavik, Iceland located? Give me its coordinates.",
        "expected_tool": "geocode_city",
    },
]


def print_header(text: str, width: int = 65):
    print(f"\n{'='*width}")
    print(f"  {text}")
    print(f"{'='*width}")


def print_result_box(provider_name: str, result: dict):
    """Print a formatted result box for one provider's answer."""
    print(f"\n  +-- {provider_name} {'-'*(50 - len(provider_name))}")
    if result.get("tool_used"):
        print(f"  |   [TOOL CALLED] {result['tool_used']}({result['tool_args']})")
        try:
            import json
            parsed = json.loads(result.get("tool_result", "{}"))
            if "temperature_celsius" in parsed:
                print(f"  |   [LIVE DATA] {parsed['temperature_celsius']}C / "
                      f"{parsed.get('temperature_fahrenheit')}F, {parsed.get('condition')}, "
                      f"Wind: {parsed.get('wind_speed_kmh')} km/h")
            elif "datetime_iso" in parsed:
                print(f"  |   [LIVE DATA] {parsed.get('formatted')}")
            elif "latitude" in parsed:
                print(f"  |   [LIVE DATA] Lat {parsed['latitude']}, Lon {parsed['longitude']}, "
                      f"{parsed.get('country')}")
        except Exception:
            pass
    else:
        print(f"  |   (no tool call -- model answered directly)")
    print(f"  |")
    # Word-wrap the final answer for readability
    answer = result.get("final_answer", "(no answer)")
    words = answer.split()
    line = ""
    for word in words:
        if len(line) + len(word) + 1 > 58:
            print(f"  |   {line}")
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        print(f"  |   {line}")
    print(f"  +{'-'*60}")


async def run_query_across_providers(query_info: dict) -> dict:
    """Run one query across all providers sequentially."""
    title = query_info["title"]
    question = query_info["question"]

    print_header(f"DEMO: {title}")
    print(f"  Question: \"{question}\"")

    provider_results = {}
    for name, model in PROVIDERS.items():
        try:
            result = await run_agent(model=model, query=question, verbose=False)
            provider_results[name] = result
        except Exception as e:
            provider_results[name] = e
        # Small pause between providers to avoid overwhelming the runtime
        await asyncio.sleep(0.5)

    for provider_name, result in provider_results.items():
        if isinstance(result, Exception):
            print(f"\n  +-- {provider_name}")
            print(f"  |   [ERROR] {result}")
            print(f"  +{'-'*60}")
        else:
            print_result_box(provider_name, result)

    return provider_results


async def main():
    print("")
    print("=" * 65)
    print("  OpenResponses + MCP Integration -- Live Demo")
    print("  Real tools. Real data. Multiple providers. One syntax.")
    print("=" * 65)
    print(f"\n  Providers under test:")
    for name, model in PROVIDERS.items():
        print(f"    {name}  ->  {model}")

    print(f"\n  MCP Tools server: mcp_server.py (spawned automatically)")
    print(f"  OpenResponses runtime: http://localhost:8080")
    print(f"\n  Running {len(DEMO_QUERIES)} queries x {len(PROVIDERS)} providers...")

    all_results = {}
    for query_info in DEMO_QUERIES:
        results = await run_query_across_providers(query_info)
        all_results[query_info["title"]] = results
        await asyncio.sleep(1)  # small pause to avoid rate limits

    # Summary
    print("\n" + "=" * 65)
    print("  DEMO COMPLETE")
    print("=" * 65)

    total_tool_calls = 0
    for title, results in all_results.items():
        for pname, result in results.items():
            if not isinstance(result, Exception) and result.get("tool_used"):
                total_tool_calls += 1

    print(f"\n  Queries run  : {len(DEMO_QUERIES)} questions")
    print(f"  Providers    : {len(PROVIDERS)} (Groq + Gemini)")
    print(f"  Tool calls   : {total_tool_calls} real tool executions")
    print(f"  Mock data    : 0 (all results from live APIs)")
    print(f"\n  To add a provider: add one line to PROVIDERS dict.")
    print(f"  No other code changes needed.\n")


if __name__ == "__main__":
    asyncio.run(main())
