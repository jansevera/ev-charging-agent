from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

import asyncio
import sys
import os
from dotenv import load_dotenv
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parent.parent

# Load environment variables
load_dotenv(ROOT / ".env")

MEMORY_FILE = ROOT / "data" / "memory.sqlite"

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
    model= os.getenv("LLM_MODEL"),
    api_key=os.getenv("OPENAI_API_KEY"),
)

TOOL_TIMEOUT_SECONDS = float(os.getenv("TOOL_TIMEOUT_SECONDS", "60"))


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



async def main():
    #tools = await client.get_tools()          # tools from all servers
    tools = [t for t in await client.get_tools() if not t.name.startswith("tavily_") or t.name == "tavily_search"]

    # tools = await client.get_tools(server_name="charging")  # just one server
    if "--tools" in sys.argv:
        for t in tools:
            print(t.name, "-", t.description)

    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Agent
    async with AsyncSqliteSaver.from_conn_string(str(MEMORY_FILE)) as checkpointer:
        agent = create_agent(
            llm,
            tools=tools,
            system_prompt=f"You are a helpful analyst of my EV charging data. Be concise and accurate. Call tool describe_table first. Aggregate in SQL. Amounts are in CZK. Today is {date.today():%A, %Y-%m-%d}. When a result is 0, surprising, or could be misread, explain it using the notes from describe_table (e.g. home charging is solar and free). Mention energy in kWh alongside cost where useful. Every number in your answer must come from a tool result in this conversation. If you need a number you don't have, query it.",
            checkpointer=checkpointer,
            middleware=[tool_guard],
        )

        # Same thread_id = same conversation, even after restarting the script
        config = {"configurable": {"thread_id": "default"}}

        if "--forget" in sys.argv:
            await checkpointer.adelete_thread("default")  # every checkpoint of the thread is gone
            print("Thread 'default' deleted. Run the script again to start over.")
            return
        
        while True:
            user_input = await asyncio.to_thread(input, "User: ")
            if user_input.lower() in ["quit", "exit", "q"]:
                print("Goodbye!")
                break

            if "--info" in sys.argv:
                async for chunk in agent.astream(
                    {"messages": [{"role": "user", "content": user_input}]},
                    config=config,
                    stream_mode="updates",
                ):
                    for node, update in chunk.items():
                        if not update:
                            continue
                        for msg in update.get("messages", []):
                            # Model reasoning, if the server sent it (see note below)
                            reasoning = msg.additional_kwargs.get("reasoning_content")
                            if reasoning:
                                print(f"\n--- reasoning ({node}) ---\n{reasoning}")
                            msg.pretty_print()  # AI text, tool calls, and tool results
            else:
                result = await agent.ainvoke(
                    {"messages": [{"role": "user", "content": user_input}]},
                    config=config,
                )
                print("Assistant:", result["messages"][-1].content)

if __name__ == "__main__":        
    asyncio.run(main())