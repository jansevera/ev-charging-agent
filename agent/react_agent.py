from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

import asyncio
import sys
import os
from dotenv import load_dotenv
from pathlib import Path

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
        # more servers go here, e.g. an HTTP one:
        # "other": {"url": "http://localhost:8000/mcp", "transport": "streamable_http"},
    }
)

llm = ChatOpenAI(
    base_url="http://localhost:8888/v1", 
    model= "unsloth/gemma-4-E4B-it-GGUF",
    api_key=os.environ.get("OPENAI_API_KEY"),
)



async def main():
    tools = await client.get_tools()          # tools from all servers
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
            system_prompt="You are a helpful assistant. Be concise and accurate.",
            checkpointer=checkpointer,
        )

        # Same thread_id = same conversation, even after restarting the script
        config = {"configurable": {"thread_id": "default"}}

        if "--forget" in sys.argv:
            await checkpointer.adelete_thread("default")  # every checkpoint of the thread is gone
            print("Thread 'default' deleted. Run the script again to start over.")
            return
        
        while True:
            user_input = input("User: ")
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