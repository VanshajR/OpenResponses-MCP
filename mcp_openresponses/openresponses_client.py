"""
openresponses_client.py — Provider-Agnostic OpenResponses Client
================================================================
This is the KEY piece that gives you vendor independence.

It configures the official OpenAI Python SDK to point at your
hardened runtime (localhost:8080) instead of OpenAI's servers.
Because the runtime speaks 100% OpenAI Responses API spec,
the same client code works for Groq, Gemini, Anthropic, etc.
You just change the `model` string — nothing else changes.

This module exposes two clean functions:
  - simple_chat(model, prompt)               → plain conversation
  - chat_with_tools(model, prompt, tools)    → agentic tool calling

Both return parsed response objects you can inspect directly.
"""

import os
from openai import OpenAI
from typing import Optional

# -------------------------------------------------------------------------
# Client Configuration
# -------------------------------------------------------------------------
# The API key is your LOCAL runtime's auth token (not OpenAI's key).
# The models you pass (groq/..., gemini/...) are routed by LiteLLM inside
# the Docker container to the real providers.
# -------------------------------------------------------------------------

RESPONSES_API_KEY = os.environ.get(
    "RESPONSES_API_KEY",
    "resp_1a4514b4dc884a4993b6eb6b6251999fc32042b285fdd62f"
)
RESPONSES_BASE_URL = os.environ.get("RESPONSES_BASE_URL", "http://localhost:8080")

# Single shared client instance — initialize once, reuse everywhere
client = OpenAI(
    base_url=RESPONSES_BASE_URL,
    api_key=RESPONSES_API_KEY,
)


# -------------------------------------------------------------------------
# Available providers (just documentation — not enforced in code)
# Add/remove as you add API keys to your .env
# -------------------------------------------------------------------------
PROVIDERS = {
    "groq_fast":   "groq/llama-3.1-8b-instant",        # Fastest, good for quick tasks
    "groq_smart":  "groq/llama-3.3-70b-versatile",     # Smarter, good for reasoning
    "gemini_flash": "gemini/gemini-2.0-flash",          # Google, fast and capable
    # Uncomment when you add the key:
    # "openai":    "openai/gpt-4o-mini",
    # "anthropic": "anthropic/claude-3-5-haiku-latest",
}


def simple_chat(model: str, prompt: str, system: Optional[str] = None) -> dict:
    """
    Send a plain chat message to any provider via the OpenResponses runtime.

    Args:
        model:  Provider-prefixed model string (e.g., "groq/llama-3.3-70b-versatile")
        prompt: The user's message
        system: Optional system prompt/instructions

    Returns:
        A dict with keys:
          - text (str): The model's response text
          - model (str): The model that was used
          - usage (dict): Token counts if available
          - raw: The full raw response object
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})

    # Build the input: if we have a system message, use the messages list format
    # Otherwise, just pass the string directly (simplest form of the Responses API)
    kwargs = {"model": model}
    if messages:
        messages.append({"role": "user", "content": prompt})
        kwargs["input"] = messages
    else:
        kwargs["input"] = prompt

    response = client.responses.create(**kwargs)

    # Parse response — the Responses API wraps content in output[].content[]
    text = ""
    try:
        out = response.output[0]
        if hasattr(out, "content") and out.content:
            text = out.content[0].text
        elif hasattr(out, "text"):
            text = out.text
    except (IndexError, AttributeError):
        text = str(response)

    return {
        "text": text,
        "model": model,
        "usage": getattr(response, "usage", None),
        "raw": response,
    }


def chat_with_tools_turn(
    model: str,
    conversation,          # str (first turn) or list (subsequent turns)
    tools: list[dict],
    tool_choice: str = "auto",
) -> dict:
    """
    One turn in a multi-turn tool-calling conversation.

    Args:
        model:        Provider-prefixed model string
        conversation: Either a plain string (first turn) or a list of Responses API
                      input items built up from previous turns
        tools:        OpenAI-format tool definitions
        tool_choice:  "auto" | "required" | "none"

    Returns:
        {
          "type": "tool_calls" | "message",
          "tool_calls": [{"name", "arguments", "call_id", "raw_out"}],  # if tool_calls
          "text": str,                                                   # if message
          "raw": full response object,
        }
    """
    response = client.responses.create(
        model=model,
        input=conversation,
        tools=tools,
        tool_choice=tool_choice,
    )

    import json

    tool_calls = []
    message_text = ""

    for out in response.output:
        if out.type == "function_call":
            tool_calls.append({
                "name":      out.name,
                "arguments": json.loads(out.arguments),
                "call_id":   getattr(out, "call_id", None),
                "raw_out":   out,
            })
        elif out.type == "message":
            if hasattr(out, "content") and out.content:
                message_text = out.content[0].text

    if tool_calls:
        return {
            "type":       "tool_calls",
            "tool_calls": tool_calls,
            "text":       None,
            "raw":        response,
        }
    else:
        return {
            "type":       "message",
            "tool_calls": [],
            "text":       message_text,
            "raw":        response,
        }
