"""Shared setup for the agents: the MCP client (tools) and the LLM."""
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents.middleware import wrap_tool_call
from langchain_openai import ChatOpenAI
from langchain_core.messages import ToolMessage
from dotenv import load_dotenv
import os, sys, asyncio
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Load environment variables
load_dotenv(ROOT / ".env")

TOOL_TIMEOUT_SECONDS = float(os.getenv("TOOL_TIMEOUT_SECONDS", "60"))

client = MultiServerMCPClient(
    {
        "charging": {
            "command": sys.executable,  # the venv's python
            "args": [str(ROOT / "mcp_server" / "charging_db_server.py")],
            "transport": "stdio",
        },
        "tavily": {
            "url": "https://mcp.tavily.com/mcp/",
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {os.getenv('TAVILY_API_KEY')}"},
        },
        # more servers go here, e.g. an HTTP one:
        # "other": {"url": "http://localhost:8000/mcp", "transport": "streamable_http"},
    }
)

llm = ChatOpenAI(
    base_url=os.getenv("LLM_BASE_URL"),
    model=os.getenv("LLM_MODEL", ""),
    api_key=os.getenv("OPENAI_API_KEY", "")
)

@wrap_tool_call
async def tool_guard(request, handler):
    """Never let one tool call hang or crash the agent.

    A timeout or a crash (e.g. the MCP server process dying) becomes an error
    ToolMessage, so the model can tell the user, and every tool call in the saved
    thread still gets an answer. A tool call left without one breaks later turns.
    """
    call = request.tool_call
    try:
        return await asyncio.wait_for(handler(request), TOOL_TIMEOUT_SECONDS)
    except TimeoutError:
        error = f"timed out after {TOOL_TIMEOUT_SECONDS:g} s"
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    return ToolMessage(
        content=f"Tool '{call['name']}' failed ({error}). Do not guess the result; "
        "tell the user this data is unavailable right now.",
        tool_call_id=call["id"],
        name=call["name"],
        status="error",
    )


