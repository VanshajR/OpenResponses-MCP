"""
agent_loop.py — The Orchestrating Agent (Multi-Tool Edition)
=============================================================
Multi-turn agentic loop with full tool chaining support.

The hardened OpenResponses runtime implements the Responses API spec but does
NOT support feeding function_call / function_call_output items back as input
(that part of the spec is not yet implemented in the Julep backend).

We work around this by using a text-accumulation strategy that is fully
compatible with the runtime:
  - Turn 1: send the original query
  - If tool call: execute it, then re-send with a growing context string that
    includes all prior tool calls and their results, asking the model to continue
  - Repeat until the model gives a final message with no more tool calls

The model sees a clear narrative of what tools were already called and what they
returned, so it can call the remaining tools it needs before giving a final answer.

Usage:
  result = await run_agent(model="groq/llama-3.3-70b-versatile", query="...")
  print(result["final_answer"])
  print(result["tools_used"])  # list of all tool calls made
"""

import asyncio
import json
import sys
from pathlib import Path


# MCP client imports
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# OpenResponses wrapper — single-turn call, multi-turn orchestrated here
from openresponses_client import chat_with_tools_turn


# Path to the MCP server script
MCP_SERVER_PATH = str(Path(__file__).parent / "mcp_server.py")

# Maximum number of tool-calling turns before we stop
MAX_TURNS = 8


def _mcp_tool_to_openai_schema(mcp_tool) -> dict:
    """Convert MCP tool definition → OpenAI Responses API function schema."""
    return {
        "type":        "function",
        "name":        mcp_tool.name,
        "description": mcp_tool.description or "",
        "parameters":  mcp_tool.inputSchema if mcp_tool.inputSchema else {
            "type": "object", "properties": {},
        },
    }


def _build_context_prompt(original_query: str, tool_history: list) -> str:
    """
    Build a prompt string that includes the original query plus all tool
    calls and results collected so far, instructing the model to continue.
    """
    if not tool_history:
        return original_query

    lines = [
        f"User question: {original_query}",
        "",
        "You have already called the following tools and received these results:",
        "",
    ]
    for i, tc in enumerate(tool_history, 1):
        lines.append(f"Tool call {i}: {tc['name']}({json.dumps(tc['args'])})")
        lines.append(f"Result {i}: {tc['result']}")
        lines.append("")

    lines += [
        "Based on these results, please continue answering the user's question.",
        "If you still need more information from other tools, call them now.",
        "Otherwise, give a complete final answer using all the data above.",
    ]
    return "\n".join(lines)


async def run_agent(
    model: str,
    query: str,
    verbose: bool = True,
) -> dict:
    """
    Run a complete multi-turn agentic query supporting multiple tool calls.

    Returns:
        {
          "final_answer": str,
          "tools_used":   list of {name, args, result} for every tool call made,
          "tool_used":    str  (first tool, backward compat),
          "tool_args":    dict (first tool args, backward compat),
          "tool_result":  str  (first tool result, backward compat),
          "steps":        list of log strings,
          "raw":          last raw response object,
        }
    """
    steps = []

    def log(msg: str):
        steps.append(msg)
        if verbose:
            print(msg)

    log(f"\n{'='*60}")
    log(f"  Agent Query : {query}")
    log(f"  Model       : {model}")
    log(f"{'='*60}")

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[MCP_SERVER_PATH],
        env=None,
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Discover tools once
            tools_response = await session.list_tools()
            openai_tools = [_mcp_tool_to_openai_schema(t) for t in tools_response.tools]
            log(f"\n[MCP] {len(openai_tools)} tools: {[t['name'] for t in openai_tools]}")

            # ── Multi-turn loop ───────────────────────────────────────────────
            all_tools_used = []
            last_raw = None

            for turn in range(MAX_TURNS):
                # Build the prompt — original query + all prior tool results
                prompt = _build_context_prompt(query, all_tools_used)
                log(f"\n[Turn {turn + 1}] Sending to {model}…")

                # ── LLM call ──────────────────────────────────────────────────
                try:
                    response = chat_with_tools_turn(
                        model=model,
                        conversation=prompt,
                        tools=openai_tools,
                        tool_choice="auto",
                    )
                except Exception as llm_err:
                    log(f"[LLM] ERROR: {llm_err}")
                    return {
                        "final_answer": f"[Provider error: {llm_err}]",
                        "tools_used":  all_tools_used,
                        "tool_used":   all_tools_used[0]["name"] if all_tools_used else None,
                        "tool_args":   all_tools_used[0]["args"]   if all_tools_used else None,
                        "tool_result": all_tools_used[0]["result"] if all_tools_used else None,
                        "steps":       steps,
                        "raw":         None,
                        "error":       str(llm_err),
                    }

                last_raw = response.get("raw")

                # ── Final answer ───────────────────────────────────────────────
                if response["type"] == "message":
                    log(f"[LLM] Final answer after {len(all_tools_used)} tool call(s).")
                    return {
                        "final_answer": response["text"],
                        "tools_used":   all_tools_used,
                        "tool_used":    all_tools_used[0]["name"] if all_tools_used else None,
                        "tool_args":    all_tools_used[0]["args"]   if all_tools_used else None,
                        "tool_result":  all_tools_used[0]["result"] if all_tools_used else None,
                        "steps":        steps,
                        "raw":          last_raw,
                    }

                # ── Execute all requested tool calls ──────────────────────────
                for tc in response["tool_calls"]:
                    tool_name = tc["name"]
                    tool_args = tc["arguments"]

                    log(f"[MCP] Calling `{tool_name}` with {json.dumps(tool_args)}")
                    try:
                        tool_result_obj = await session.call_tool(tool_name, tool_args)
                        raw_result = (
                            tool_result_obj.content[0].text
                            if tool_result_obj.content else "{}"
                        )
                    except Exception as tool_err:
                        raw_result = json.dumps({"error": str(tool_err)})

                    log(f"[MCP] Result: {raw_result[:200]}")
                    all_tools_used.append({
                        "name":   tool_name,
                        "args":   tool_args,
                        "result": raw_result,
                    })

            # Hit MAX_TURNS
            log(f"[Agent] Reached MAX_TURNS ({MAX_TURNS}).")
            return {
                "final_answer": "[Agent reached max turns without a final answer]",
                "tools_used":   all_tools_used,
                "tool_used":    all_tools_used[0]["name"] if all_tools_used else None,
                "tool_args":    all_tools_used[0]["args"]   if all_tools_used else None,
                "tool_result":  all_tools_used[0]["result"] if all_tools_used else None,
                "steps":        steps,
                "raw":          last_raw,
            }


if __name__ == "__main__":
    async def _test():
        result = await run_agent(
            model="groq/llama-3.3-70b-versatile",
            query=(
                "What is the weather in the city where the Taj Mahal is, "
                "what are its coordinates, and what is the current time there?"
            ),
        )
        print(f"\n✅ Final Answer:\n{result['final_answer']}")
        print(f"\n🔧 Tools used ({len(result['tools_used'])}):")
        for t in result["tools_used"]:
            print(f"   • {t['name']}({t['args']})")

    asyncio.run(_test())
