"""MCP client
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Resolve relative to this file so the client works from any working directory.
SERVER_SCRIPT = Path(__file__).parent / "charging_db_server.py"

# Spawn the server with the same Python interpreter running this client.
SERVER_PARAMS = StdioServerParameters(command=sys.executable, args=[str(SERVER_SCRIPT)])


async def main() -> None:
    async with stdio_client(SERVER_PARAMS) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()

            tools = await client.list_tools()
            print("tools:", [t.name for t in tools.tools])

            table = await client.call_tool("describe_table")
            print("describe_table: ", table.structuredContent or table.content)

            sql = await client.call_tool("run_query", {"sql": "SELECT strftime('%Y-%m', date) AS month, SUM(cost_czk) AS total_cost FROM charging_sessions GROUP BY month ORDER BY month;"})
            print("run_query: ", sql.structuredContent or sql.content)

            sql2 = await client.call_tool("run_query", {"sql": "DROP TABLE charging_sessions"})
            print("run_query: ", sql2.structuredContent or sql2.content)

            distance = 250
            petrol = await client.call_tool("petrol_car_consumption", {"distance_km": distance})
            print(f"Consumption for {distance} km is ", petrol.structuredContent)

if __name__ == "__main__":
    asyncio.run(main())
