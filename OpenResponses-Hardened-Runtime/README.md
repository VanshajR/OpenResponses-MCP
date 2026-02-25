# Open Responses - Hardened Runtime (Standalone)

This standalone folder packages the hardened, production-ready backend for the [OpenAI Responses API specification](https://community.openai.com/t/introducing-the-responses-api/1140929). It uses a highly-customized Julep backend, with advanced patches for modern TimescaleDB migrations and universal multi-provider routing (OpenAI, Anthropic, Gemini, Groq, Ollama).

## What are the "Patches"?
The official `julepai/agents-api` docker images limit which LLM providers can be used and crash when migrating databases on PSQL 17. This runtime contains two localized Dockerfile builders that rewrite internal Python router logic and SQL templates during the Docker Compose build.

## Quick Start Guide

### 1. Environment Setup
Copy the example environment template to activate the backend:
```bash
cp .env.example .env
```

### 2. Add Your LLM API Keys
Open `.env` and add the API keys for the providers you wish to use. The internal LiteLLM router will automatically route requests based on standard model IDs (e.g., `openai/gpt-4o-mini`, `anthropic/claude-3-5-sonnet-latest`, `groq/llama-3.3-70b-versatile`).

### 3. Build & Boot the Stack
Run Docker Compose to build the patched images and start the services. This will consume around 2-4GB of RAM.
```bash
docker compose up -d --build
```
*Note: The first boot will execute complex SQL vector migrations. Allow 60-90 seconds for initialization.*

### 4. Verify the Deployment
We have included a Python CLI demonstration script that tests standard chat and tool calling across multiple model providers.
Make sure you have `requests` installed (`pip install requests` or `uv pip install requests`), then run:
```bash
python demo.py
```
*Note: Make sure to edit `demo.py` and uncomment the providers you have added API keys for.*

## MCP Tools Next Steps
This runtime is explicitly prepared for integration with MCP (Model Context Protocol) testing. The endpoint runs locally at:
`http://localhost:8080/responses`

This endpoint fully adheres to the OpenAI SDK signature. You can initialize an OpenAI client locally to point to it:
```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8080",
    api_key="resp_1a4514b4dc884a4993b6eb6b6251999fc32042b285fdd62f"
)

# Test the MCP integrations
res = client.responses.create(
   model="groq/llama-3.3-70b-versatile",
   input="Test MCP Tools",
   # tools=...
)
```
