# ev-charging-agent

require Python 3.12+

# set up
create the venv, then pip install -r requirements.txt, 
then copy .env.example .env and add your key.

# notes
home charging from solar (no cost available)

Step 4: "How much did my solar panels save me compared to charging at public stations?" The agent has to combine home kWh from SQL with an average public price per kWh, and possibly a current price from the web. It's a good multi-tool question for your README.

 client.call_tool("run_query", {"sql": "DROP TABLE charging_sessions"}) returns:
 [TextContent(type='text', text='Error executing tool run_query: SQL error: attempt to write a readonly database', annotations=None, meta=None)]

# steps I did
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install openai
pip install langchain
pip install langgraph    
pip install mcp
pip install langchain-mcp-adapters
pip install langchain-openai
pip install "pandas[excel]"
pip install fastmcp

pip freeze | Out-File -Encoding utf8 requirements.txt
```
delete line pywin32==312

uv run fastmcp dev inspector .\mcp_server\charging_db_server.py

