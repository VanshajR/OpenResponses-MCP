# MCP + OpenResponses: What Was Built, How, and Why

## What Was Built

A **multi-provider AI agent system** where one codebase can call real tools and get grounded answers from any LLM — without rewriting anything when you switch models.

**Three moving parts:**

| File | Role |
|------|------|
| `mcp_server.py` | Tool server exposing live weather, current time, and geocoding over MCP protocol |
| `openresponses_client.py` | OpenAI SDK pointed at local Docker runtime instead of OpenAI's servers |
| `agent_loop.py` | Orchestrator: discovers tools → asks LLM → executes tool → feeds data back → final answer |
| `streamlit_app.py` | Interactive UI to drive any combination of models against any query |

---

## Why This Architecture

**The problem:** Every AI provider (Groq, Gemini, Anthropic, OpenAI) has a different SDK, a different tool schema, and a different API call format. Switching providers means rewriting code.

**The solution — two standards layered together:**

### 1. OpenAI Responses API (via OpenResponses runtime)
The Docker container at `localhost:8080` speaks the **OpenAI Responses API spec** to the outside world, but routes internally through LiteLLM to whichever cloud provider the model string specifies.

```python
# Same call. Different model string. Different provider. Nothing else changes.
client.responses.create(model="groq/llama-3.3-70b-versatile", input="...", tools=[...])
client.responses.create(model="gemini/gemini-2.0-flash",       input="...", tools=[...])
client.responses.create(model="groq/openai/gpt-oss-120b",     input="...", tools=[...])
```

### 2. Model Context Protocol (MCP)
Tools are defined once in `mcp_server.py`. Any LLM discovers them dynamically at runtime. The MCP server runs as a subprocess and communicates over `stdio` — the same mechanism used by Claude Desktop, Cursor, and VS Code.

```python
# LLM gets the tool list at runtime — you never hardcode tool schemas per model
tools_response = await session.list_tools()
tool_result    = await session.call_tool("get_weather", {"city": "Tokyo"})
```

**Result: no vendor lock-in at any layer.** The API layer is provider-agnostic (OpenResponses). The tool layer is provider-agnostic (MCP).

---

## How It Works — Step by Step

```
User asks: "What's the weather in Tokyo?"
          │
          ▼
   agent_loop.py                         ← orchestrator
          │
          ├─ 1. Spawns mcp_server.py as subprocess (stdio)
          │      └─ session.list_tools() → [get_weather, get_current_time, geocode_city]
          │
          ├─ 2. Sends query + tool definitions to the LLM
          │      client.responses.create(
          │        model  = "groq/llama-3.3-70b-versatile",
          │        input  = "What's the weather in Tokyo?",
          │        tools  = [...MCP tools converted to OpenAI schema...]
          │      )
          │      └─ POST http://localhost:8080/responses   ← OpenResponses runtime
          │                └─ LiteLLM routes to Groq API
          │
          ├─ 3. LLM responds with a tool intent
          │      response.output[0].type == "function_call"   ← Responses API format
          │      response.output[0].name == "get_weather"
          │      response.output[0].arguments == '{"city": "Tokyo"}'
          │
          ├─ 4. Tool executes on the MCP server (real HTTP to Open-Meteo)
          │      session.call_tool("get_weather", {"city": "Tokyo"})
          │      └─ Returns: {"temperature_celsius": 8.2, "condition": "Overcast", ...}
          │
          └─ 5. Real data fed back to LLM → final natural language answer
                 client.responses.create(model=..., input="[data] Now answer the user...")
```

---

## The Routing Chain (Explicit)

```
streamlit_app.py
  └─ _run_agent_sync()
       └─ import agent_loop → run_agent()
            └─ import openresponses_client → chat_with_tools()
                 └─ openai.OpenAI(base_url="http://localhost:8080")
                      └─ client.responses.create()
                           └─ POST http://localhost:8080/responses
                                └─ LiteLLM inside Docker
                                     └─ Groq / Gemini / etc. API
```

The Streamlit file doesn't directly import `openresponses_client` — it calls `agent_loop`, which calls `openresponses_client`. The routing happens transparently through the call chain.

---

## The Key Insight

The runtime at `localhost:8080` is a **hardened fork of the Julep backend**. It speaks the OpenAI Responses API spec on the outside, translates internally via LiteLLM, and forwards to real providers. That's why `client.responses.create()` works identically for all models — the SDK talks one spec, the runtime handles the rest.

You can verify this: every successful response has an `id` field starting with `resp_` (the signature of the Responses API) and the model string prefix (`groq/`, `gemini/`) tells LiteLLM which backend to route to.

---

## To Extend

**Add a provider:** One line in `PROVIDERS` in `run_demo.py` or `streamlit_app.py`.

**Add a tool:**
```python
# mcp_server.py
@mcp.tool()
def my_tool(query: str) -> str:
    """Description the LLM will use to decide when to call this."""
    return json.dumps(real_api_call(query))
```

All models pick it up automatically on the next run — no changes anywhere else.
