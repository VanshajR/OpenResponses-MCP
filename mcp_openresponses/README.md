# MCP + OpenResponses Integration

A fully functional demonstration of using the **Model Context Protocol (MCP)** on top of the **OpenResponses Hardened Runtime** to achieve provider-agnostic chat and real tool calling with a single, standardized codebase.

## What MCP Is (Plain English)

MCP (Model Context Protocol) is a standard that lets you define **tools once** and use them with **any LLM**. Instead of writing tool schemas repeatedly for every provider, you run a local MCP server that any model can discover and call.

Think of it like a USB-C standard for AI tools — one plug, any device.

## Architecture

```
run_demo.py
    └── agent_loop.py          ← Orchestrates everything
            ├── mcp_server.py  ← Spawned as subprocess; exposes real tools
            │     ├── get_weather(city)       → Open-Meteo live API
            │     ├── get_current_time(tz)    → Python stdlib
            │     └── geocode_city(city)      → Open-Meteo geocoding
            └── openresponses_client.py  ← OpenAI SDK → localhost:8080
                    ├── groq/llama-3.3-70b-versatile
                    └── gemini/gemini-2.0-flash
```

## Setup

### 1. Install dependencies
```bash
cd mcp_openresponses
pip install -r requirements.txt
```

### 2. Confirm OpenResponses runtime is running
```bash
# You should already have this running. Verify with:
docker ps | grep open-responses
```
If not, from the `OpenResponses-Hardened-Runtime` folder:
```bash
docker compose up -d --build
```

### 3. Run the demo
```bash
python run_demo.py
```

## Files

| File | Purpose |
|------|---------|
| `mcp_server.py` | MCP tools server — define tools here |
| `openresponses_client.py` | OpenAI SDK wrapper for localhost:8080 |
| `agent_loop.py` | Orchestrator: query → tool → result → answer |
| `run_demo.py` | End-to-end multi-provider demonstration |

## How to Add a Provider

1. Add the API key to `../OpenResponses-Hardened-Runtime/.env`
2. Restart Docker: `docker compose up -d`
3. Add one line to `PROVIDERS` dict in `run_demo.py`:
```python
"🟠 New Provider": "newprovider/model-name",
```
That's it. No other code changes needed.

## How to Add a Tool

Open `mcp_server.py` and add a new decorated function:
```python
@mcp.tool()
def my_new_tool(arg: str) -> str:
    """Description the LLM uses to decide when to call this tool."""
    # ... your real code here
    return json.dumps({"result": "real data"})
```
The agent loop discovers tools **dynamically** — the new tool is immediately available to all providers.

## The Agentic Loop

```
User question → LLM (with tool schemas) → function_call intent
    → MCP server executes real code → real data
    → LLM (with real data) → final natural language answer
```

The key insight: the LLM never makes things up — it's grounded by real external data that YOU control.
