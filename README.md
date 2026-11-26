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

 Sheet name needs to be "Charging"

# Security: the calculate tool never uses eval()
The `calculate(expression)` tool takes text written by the LLM, e.g. `"102.4 * 7.5"`.
Python's `eval()` would be the obvious one-liner, but `eval()` runs **any** Python code, so an
expression like `__import__('os').remove('data/charging_data.sqlite')` (from a confused model or a
prompt injection in web search results) would delete files.

Instead the expression is parsed with the `ast` module and a whitelist walker computes it:
only number literals, `+ - * /`, unary `+/-` and parentheses are allowed. Anything else
(function calls, names, attributes, `**`) is rejected. `**` is left out on purpose because
`9**9**9` would freeze the server. Input is also capped at 200 characters.

```
calculate("102.4 * 7.5")                    -> 768.0
calculate("__import__('os').remove('x')")   -> Error: Unsupported element: Call
```

 sql = "SELECT strftime('%Y-%m', date) AS month, SUM(cost_czk) AS total_cost FROM charging_sessions GROUP BY month ORDER BY month;"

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

      print(df.info())
            #print(df.iloc[117])

# Repo layout

ev-charging-agent/
├── mcp_servers/
│   └── charging_db_server.py   # FastMCP server with SQL tools
├── agent/
│   ├── react_agent.py          # ReAct variant
│   └── plan_execute_agent.py   # Plan-Execute variant (LangGraph)
├── data/
│   └── load_data.py            # spreadsheet → SQLite
├── main.py                     # CLI chat loop
├── .env.example                # API key names, no real keys
├── requirements.txt
└── README.md                   # architecture diagram, setup, example Q&A
