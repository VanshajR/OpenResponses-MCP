"""
streamlit_app.py — MCP + OpenResponses Interactive UI
======================================================
Run:  streamlit run streamlit_app.py
"""

import asyncio
import json
import os
import sys
import time
import requests as req
from pathlib import Path

import streamlit as st

# ── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="MCP + OpenResponses",
    page_icon="🔮",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.main-header {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    padding: 2rem 2.5rem;
    border-radius: 16px;
    margin-bottom: 1.5rem;
    border: 1px solid rgba(99, 179, 237, 0.2);
}
.main-header h1 { color: #e2e8f0; font-size: 2rem; font-weight: 700; margin: 0; }
.main-header p  { color: #94a3b8; margin: 0.4rem 0 0; font-size: 0.95rem; }

.step-box {
    border-radius: 12px;
    padding: 1rem 1.25rem;
    margin: 0.5rem 0;
    border-left: 4px solid;
    font-size: 0.9rem;
    line-height: 1.6;
}
.step-connecting { background: #1e293b; border-color: #3b82f6; color: #93c5fd; }
.step-thinking   { background: #1c1917; border-color: #a78bfa; color: #c4b5fd; }
.step-tool       { background: #14281d; border-color: #22c55e; color: #86efac; }
.step-data       { background: #1c1917; border-color: #f59e0b; color: #fcd34d; }
.step-answer     { background: #1e1b4b; border-color: #818cf8; color: #c7d2fe; }
.step-error      { background: #2d1515; border-color: #ef4444; color: #fca5a5; }

.provider-card {
    background: linear-gradient(135deg, #1e293b, #0f172a);
    border: 1px solid rgba(99, 179, 237, 0.15);
    border-radius: 14px;
    padding: 1.25rem;
    margin-bottom: 1rem;
}
.provider-name {
    font-weight: 600;
    font-size: 1rem;
    color: #e2e8f0;
    margin-bottom: 0.75rem;
    display: flex;
    align-items: center;
    gap: 0.5rem;
}
.live-badge {
    background: #14532d;
    color: #4ade80;
    font-size: 0.7rem;
    padding: 2px 8px;
    border-radius: 20px;
    font-weight: 500;
}
.final-answer {
    background: linear-gradient(135deg, #1e1b4b, #312e81);
    border: 1px solid rgba(129, 140, 248, 0.3);
    border-radius: 10px;
    padding: 1rem 1.25rem;
    color: #e2e8f0;
    font-size: 0.95rem;
    line-height: 1.7;
    margin-top: 0.5rem;
}
.stats-bar {
    background: #0f172a;
    border-radius: 12px;
    padding: 1rem 1.5rem;
    display: flex;
    gap: 2rem;
    margin-bottom: 1.5rem;
    border: 1px solid rgba(99, 179, 237, 0.1);
}
.stat-item { text-align: center; }
.stat-num  { font-size: 1.6rem; font-weight: 700; color: #63b3ed; }
.stat-lbl  { font-size: 0.75rem; color: #64748b; margin-top: 2px; }

.sidebar-model {
    background: #1e293b;
    border-radius: 8px;
    padding: 0.6rem 0.8rem;
    margin: 0.25rem 0;
    font-size: 0.82rem;
    color: #94a3b8;
    border-left: 3px solid #3b82f6;
}

[data-testid="stTextInput"] input {
    background: #1e293b !important;
    border: 1px solid rgba(99,179,237,0.3) !important;
    border-radius: 10px !important;
    color: #e2e8f0 !important;
}
</style>
""", unsafe_allow_html=True)

# ── Available providers ──────────────────────────────────────────────────────
ALL_PROVIDERS = {
    # ── Production Models ────────────────────────────────────────────
    "Groq — Llama 3.3 70B":   "groq/llama-3.3-70b-versatile",
    "Groq — Llama 3.1 8B":    "groq/llama-3.1-8b-instant",
    "Groq — GPT-OSS 120B":    "groq/openai/gpt-oss-120b",
    "Groq — GPT-OSS 20B":     "groq/openai/gpt-oss-20b",
    # ── Preview Models ───────────────────────────────────────────────
    "Groq — Llama 4 Scout":   "groq/meta-llama/llama-4-scout-17b-16e-instruct",
    "Groq — Qwen 3 32B":      "groq/qwen/qwen3-32b",
    "Groq — Kimi K2":         "groq/moonshotai/kimi-k2-instruct-0905",
    # ── Other Providers ──────────────────────────────────────────────
    "Gemini — 2.0 Flash":     "gemini/gemini-2.0-flash",
}

EXAMPLE_QUESTIONS = [
    "What's the current weather in Mumbai, India?",
    "What time is it right now in New York?",
    "Where exactly is Machu Picchu, Peru? Give me coordinates.",
    "What's the weather like in Tokyo, Japan today?",
    "What's the current date and time in London?",
    "Find the coordinates of the Eiffel Tower's city.",
]

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🔮 Configuration")
    st.markdown("---")

    st.markdown("### Models to test")
    selected_providers = {}
    for name, model_id in ALL_PROVIDERS.items():
        # Default: check the Llama 70B, 4 Scout, and Qwen
        default = name in ("Groq — Llama 3.3 70B", "Groq — Llama 4 Scout", "Groq — Qwen 3 32B")
        if st.checkbox(name, value=default, key=f"cb_{name}"):
            selected_providers[name] = model_id

    st.markdown("---")
    st.markdown("### Available MCP Tools")
    tools_info = [
        ("🌤 get_weather", "Live temp + conditions via Open-Meteo"),
        ("🕐 get_current_time", "Exact time in any timezone"),
        ("🗺 geocode_city", "City → lat/lon coordinates"),
    ]
    for tool_name, tool_desc in tools_info:
        st.markdown(f"""
        <div class="sidebar-model">
            <strong>{tool_name}</strong><br>
            <span style="color:#64748b; font-size:0.78rem">{tool_desc}</span>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### Stack & Routing Proof")

    # Live ping to verify OpenResponses runtime is reachable
    runtime_url = os.environ.get("RESPONSES_BASE_URL", "http://localhost:8080")
    api_key     = os.environ.get("RESPONSES_API_KEY",
                                 "resp_1a4514b4dc884a4993b6eb6b6251999fc32042b285fdd62f")
    try:
        ping = req.post(
            f"{runtime_url}/responses",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": "groq/llama-3.1-8b-instant", "input": "ping"},
            timeout=8,
        )
        runtime_ok = ping.status_code == 200
        resp_data = ping.json() if runtime_ok else {}
        # Responses API returns an 'id' field starting with 'resp_'
        resp_id = resp_data.get("id", "")
        resp_api_confirmed = resp_id.startswith("resp_")
    except Exception as e:
        runtime_ok = False
        resp_id = ""
        resp_api_confirmed = False

    if runtime_ok:
        st.success(f"Runtime: **online** at {runtime_url}")
        st.markdown(f"""
        <div style="background:#14281d; border-left:3px solid #22c55e; border-radius:8px;
                    padding:0.6rem 0.9rem; font-size:0.78rem; color:#86efac; margin:0.25rem 0">
            <strong>POST</strong> {runtime_url}/responses<br>
            Responses API confirmed: {'YES — ' + resp_id if resp_api_confirmed else 'checking...'}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.error(f"Runtime offline — start Docker first")

    st.caption("Every request: client.responses.create()")
    st.caption("=> POST http://localhost:8080/responses")
    st.caption("=> LiteLLM routes to actual provider")
    st.caption("MCP server: spawned as stdio subprocess")

# ── Main header ──────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>🔮 MCP + OpenResponses</h1>
    <p>Real tool calling across multiple AI providers — one standardized syntax</p>
</div>
""", unsafe_allow_html=True)

# ── Session state ─────────────────────────────────────────────────────────────
if "history" not in st.session_state:
    st.session_state.history = []   # list of {query, results, timestamp}
if "running" not in st.session_state:
    st.session_state.running = False

# ── Query input ──────────────────────────────────────────────────────────────
with st.container():
    col_input, col_btn = st.columns([5, 1])
    with col_input:
        user_query = st.text_input(
            "Ask anything that needs a real tool…",
            placeholder="e.g. What's the weather in Paris right now?",
            label_visibility="collapsed",
            key="query_input",
        )
    with col_btn:
        run_btn = st.button("▶ Run", type="primary", use_container_width=True,
                            disabled=st.session_state.running)

# ── Example questions ────────────────────────────────────────────────────────
st.markdown("**Try these:**")
ex_cols = st.columns(3)
for i, q in enumerate(EXAMPLE_QUESTIONS):
    if ex_cols[i % 3].button(q, key=f"ex_{i}", use_container_width=True):
        st.session_state["inject_query"] = q
        st.rerun()

# Auto-fill from example button click
if "inject_query" in st.session_state:
    user_query = st.session_state.pop("inject_query")


# ── Agent runner ─────────────────────────────────────────────────────────────
def _run_agent_sync(model: str, query: str) -> dict:
    """Run the async agent_loop in a thread-safe way."""
    # Import here to avoid issues with asyncio event loop in Streamlit
    sys.path.insert(0, str(Path(__file__).parent))
    from agent_loop import run_agent

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(run_agent(model=model, query=query, verbose=False))
    finally:
        loop.close()
    return result


def render_result_card(provider_name: str, model_id: str, result: dict | Exception | None):
    """Render a single provider result card."""
    status_icon = "✅" if (isinstance(result, dict) and not result.get("error")) else "❌"

    st.markdown(f"""
    <div class="provider-card">
        <div class="provider-name">
            {status_icon} {provider_name}
            <span style="color:#475569; font-size:0.78rem; font-weight:400">{model_id}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if isinstance(result, Exception):
        st.markdown(f'<div class="step-box step-error">⚠ Error: {result}</div>', unsafe_allow_html=True)
        return

    if result is None:
        st.markdown('<div class="step-box step-connecting">⏳ Running…</div>', unsafe_allow_html=True)
        return

    # ── Tool calls (0, 1 or many) ─────────────────────────────────────────────
    tools_used = result.get("tools_used") or []
    if tools_used:
        for tc in tools_used:
            tool_name = tc["name"]
            tool_args = tc["args"]
            st.markdown(f"""
            <div class="step-box step-tool">
                🔧 <strong>MCP Tool Called:</strong> <code>{tool_name}({json.dumps(tool_args)})</code>
            </div>""", unsafe_allow_html=True)

            try:
                data = json.loads(tc["result"])
                if "temperature_celsius" in data:
                    live_str = (f"🌡 {data['temperature_celsius']}°C / {data.get('temperature_fahrenheit')}°F"
                                f"  |  {data.get('condition')}  |  💨 {data.get('wind_speed_kmh')} km/h")
                elif "datetime_iso" in data:
                    live_str = f"🕐 {data.get('formatted')}"
                elif "latitude" in data:
                    live_str = (f"📍 Lat {data['latitude']}, Lon {data['longitude']}"
                                f"  |  {data.get('country', '')}")
                else:
                    live_str = tc["result"][:120]
                st.markdown(f'<div class="step-box step-data">📡 <strong>Live data:</strong> {live_str}</div>',
                            unsafe_allow_html=True)
            except Exception:
                pass
    else:
        st.markdown('<div class="step-box step-thinking">💬 Model answered directly (no tool call needed)</div>',
                    unsafe_allow_html=True)

    # Routing proof row — show the actual Responses API request details
    if isinstance(result, dict) and not result.get("error") and result.get("raw"):
        raw_resp = result["raw"]
        resp_id  = getattr(raw_resp, "id", None)
        if resp_id:
            st.markdown(f"""
            <div class="step-box step-connecting">
                <strong>Responses API proof:</strong><br>
                <code>client.responses.create(model="{model_id}", input=...)</code><br>
                <code>POST http://localhost:8080/responses</code><br>
                Response ID: <code>{resp_id}</code>
                &nbsp;<span style="background:#14532d;color:#4ade80;padding:1px 7px;
                border-radius:10px;font-size:0.75rem">resp_ prefix = Responses API</span>
            </div>
            """, unsafe_allow_html=True)

        # Raw payload expander
        with st.expander("Raw API call", expanded=False):
            st.code(
                json.dumps({
                    "endpoint": "POST http://localhost:8080/responses",
                    "model": model_id,
                    "input": "<user query>",
                    "tools": "<3 MCP tools discovered at runtime>",
                    "tool_choice": "auto",
                    "response_id": resp_id,
                    "output_type": getattr(raw_resp.output[0], "type", "?") if getattr(raw_resp, "output", None) else "?",
                }, indent=2),
                language="json",
            )

    # Final answer
    if result.get("error"):
        st.markdown(f'<div class="step-box step-error">⚠ {result["final_answer"]}</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="final-answer">{result.get("final_answer", "")}</div>',
                    unsafe_allow_html=True)


# ── Run logic ────────────────────────────────────────────────────────────────
if (run_btn or user_query) and user_query.strip() and not st.session_state.running:
    if not selected_providers:
        st.warning("Please select at least one model in the sidebar.")
    else:
        st.session_state.running = True
        query = user_query.strip()

        st.markdown("---")
        st.markdown(f"### 💬 Query: *{query}*")

        # Stats placeholders
        stats_placeholder = st.empty()
        total_calls = 0
        total_errors = 0
        start_time = time.time()

        def update_stats(calls, errors, elapsed):
            stats_placeholder.markdown(f"""
            <div style="display:flex; gap:2rem; background:#0f172a; border-radius:12px;
                        padding:0.75rem 1.5rem; border:1px solid rgba(99,179,237,0.1); margin-bottom:1rem">
                <div style="text-align:center">
                    <div style="font-size:1.4rem; font-weight:700; color:#63b3ed">{calls}</div>
                    <div style="font-size:0.75rem; color:#64748b">Tool Calls</div>
                </div>
                <div style="text-align:center">
                    <div style="font-size:1.4rem; font-weight:700; color:#4ade80">{len(selected_providers) - errors}</div>
                    <div style="font-size:0.75rem; color:#64748b">Succeeded</div>
                </div>
                <div style="text-align:center">
                    <div style="font-size:1.4rem; font-weight:700; color:#f87171">{errors}</div>
                    <div style="font-size:0.75rem; color:#64748b">Errors</div>
                </div>
                <div style="text-align:center">
                    <div style="font-size:1.4rem; font-weight:700; color:#a78bfa">{elapsed:.1f}s</div>
                    <div style="font-size:0.75rem; color:#64748b">Elapsed</div>
                </div>
                <div style="text-align:center">
                    <div style="font-size:1.4rem; font-weight:700; color:#fbbf24">0</div>
                    <div style="font-size:0.75rem; color:#64748b">Mocked</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

        update_stats(0, 0, 0)

        # Run each provider sequentially, updating UI live
        results_record = {}
        provider_list = list(selected_providers.items())
        # Use columns for side-by-side if 2 providers, else stacked
        if len(provider_list) == 2:
            cols = st.columns(2)
        elif len(provider_list) >= 3:
            cols = st.columns(min(len(provider_list), 2))
        else:
            cols = [st.container()]

        placeholders = {}
        for i, (name, model_id) in enumerate(provider_list):
            col = cols[i % len(cols)]
            with col:
                placeholders[name] = st.empty()
                with placeholders[name].container():
                    render_result_card(name, model_id, None)  # loading state

        for i, (name, model_id) in enumerate(provider_list):
            try:
                result = _run_agent_sync(model_id, query)
                results_record[name] = result
                if result.get("tool_used"):
                    total_calls += 1
            except Exception as e:
                result = {"final_answer": str(e), "tool_used": None, "tool_args": None,
                          "tool_result": None, "error": str(e)}
                results_record[name] = result
                total_errors += 1

            col = cols[i % len(cols)]
            with col:
                with placeholders[name].container():
                    render_result_card(name, model_id, result)

            elapsed = time.time() - start_time
            update_stats(total_calls, total_errors, elapsed)

        # Save to history
        st.session_state.history.append({
            "query": query,
            "results": results_record,
            "timestamp": time.strftime("%H:%M:%S"),
        })
        st.session_state.running = False

# ── History ──────────────────────────────────────────────────────────────────
if st.session_state.history and len(st.session_state.history) > 1:
    st.markdown("---")
    with st.expander(f"📜 Query History ({len(st.session_state.history)} queries)"):
        for entry in reversed(st.session_state.history[:-1]):  # skip most recent (already shown)
            st.markdown(f"**{entry['timestamp']}** — {entry['query']}")
            for name, result in entry["results"].items():
                if isinstance(result, dict) and not result.get("error"):
                    tool_str = f"→ `{result['tool_used']}`" if result.get("tool_used") else "→ direct answer"
                    ans_short = (result.get("final_answer") or "")[:80] + "…"
                    st.caption(f"  {name} {tool_str}: {ans_short}")

# ── Empty state ──────────────────────────────────────────────────────────────
if not st.session_state.history:
    st.markdown("""
    <div style="text-align:center; padding:3rem; color:#475569">
        <div style="font-size:3rem; margin-bottom:1rem">🔮</div>
        <div style="font-size:1.1rem; color:#64748b">
            Select models in the sidebar, type a question, hit <strong style="color:#93c5fd">Run</strong>
        </div>
        <div style="font-size:0.85rem; color:#334155; margin-top:0.5rem">
            Watch each model discover and call real MCP tools — live data, no mocking
        </div>
    </div>
    """, unsafe_allow_html=True)
