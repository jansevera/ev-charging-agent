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

 "Is my 12.3 kWh/100 km good?"

 "How much did solar save me at current public charging prices?"

question:
 ´Why was my consumption higher in November than in September?´
 returned from agent with made-up numbers:
 ´Based on your data, your energy consumption was significantly **lower** in November (48.0 kWh) compared to September (141.5 kWh).

Here is a breakdown of the energy and distance:

| Month | Total Energy Consumption (kWh) | Total Distance Driven (km) |
| :--- | :--- | :--- |
| **September 2026** | 141.5 kWh | 1135 km |
| **November 2026** | 48.0 kWh | 258 km |

The primary reason for the lower consumption in November is a much lower total distance driven during that month. You drove about 877 km less in November than in September.
´
after creating tool ev_cunsumption and avg_temperature:
User: Why was my consumption higher in November than in September?
================================== Ai Message ==================================
Tool Calls:
  describe_table (K2rvC1KQlhpJLdka32ZRECNI2G0FkVEv)
 Call ID: K2rvC1KQlhpJLdka32ZRECNI2G0FkVEv
  Args:
================================= Tool Message =================================
Name: describe_table

[{'type': 'text', 'text': '{\n  "table": "charging_sessions",\n  "columns": [\n    {\n      "name": "date",\n      "type": "TIMESTAMP",\n      "description": "Start of the charging session, stored as text \'YYYY-MM-DD HH:MM:SS\' (use strftime/date() on it)."\n    },\n    {\n      "name": "odometer",\n      "type": "INTEGER",\n      "description": "Car odometer reading at the session, in km."\n    },\n    {\n      "name": "soc_start",\n      "type": "REAL",\n      "description": "Battery state of charge when plugged in, as a fraction 0-1 (0.5 = 50 %)."\n    },\n    {\n      "name": "soc_end",\n      "type": "REAL",\n      "description": "Battery state of charge when unplugged, as a fraction 0-1 (0.63 = 63 %). Percentage points added = (soc_end - soc_start) * 100."\n    },\n    {\n      "name": "location",\n      "type": "TEXT",\n      "description": "Free-text name of the charging place, in Czech (e.g. \'Domov - ...\' = home, \'DC/AC Lidl ...\' = public charger)."\n    },\n    {\n      "name": "location_type",\n      "type": "TEXT",\n      "description": "Category of the place: \'home\' or \'public\' (lowercase). See notes for how it affects cost and solar."\n    },\n    {\n      "name": "cost_czk",\n      "type": "REAL",\n      "description": "Price paid for the session, in CZK (Czech crowns). 0 at home means fully solar-charged."\n    },\n    {\n      "name": "energy_kwh",\n      "type": "REAL",\n      "description": "Total energy delivered to the car in the session, in kWh."\n    },\n    {\n      "name": "petrol_price",\n      "type": "REAL",\n      "description": "Petrol (Natural 95) price at the time of the session, in CZK per litre; used to compare EV cost with a petrol car. Always filled; see petrol_price_source for where the value comes from."\n    },\n    {\n      "name": "duration_min",\n      "type": "INTEGER",\n      "description": "Session duration in minutes."\n    },\n    {\n      "name": "grid_kwh",\n      "type": "REAL",\n      "description": "Part of energy_kwh drawn from the electricity grid (derived, see notes)."\n    },\n    {\n      "name": "solar_kwh",\n      "type": "REAL",\n      "description": "Part of energy_kwh supplied by home solar panels (derived, see notes). Always 0 for public sessions."\n    },\n    {\n      "name": "petrol_price_estimated",\n      "type": "INTEGER",\n      "description": "1 if petrol_price was not recorded in the spreadsheet and was filled in (from CSU or interpolation), 0 if it is the recorded price."\n    },\n    {\n      "name": "petrol_price_source",\n      "type": "TEXT",\n      "description": "Where petrol_price comes from: \'sheet\' = price recorded by the owner, \'csu\' = Czech Statistical Office national weekly average for that week, \'interpolated\' = estimated over time from neighbouring known prices."\n    },\n    {\n      "name": "km_since_last_charge",\n      "type": "INTEGER",\n      "description": "Km driven since the previous session (odometer - previous row\'s odometer). NULL on the first row. Sum it for total distance driven in a period."\n    },\n    {\n      "name": "drive_kwh_battery",\n      "type": "REAL",\n      "description": "Battery energy used for driving since the previous session taken from the battery, not energy taken from the charger, in kWh: (previous soc_end - soc_start) * battery capacity. NULL on the first row. Consumption kWh/100 km = SUM(drive_kwh_battery) / SUM(km_since_last_charge) * 100. "\n    }\n  ],\n  "distinct_location_type": [\n    "home",\n    "public"\n  ],\n  "stats": {\n    "row_count": 62,\n    "first_date": "2026-08-01 13:56:00",\n    "last_date": "2026-11-13 12:13:00"\n  },\n  "example_rows": [\n    {\n      "date": "2026-11-13 12:13:00",\n      "odometer": 68244,\n      "soc_start": 0.66,\n      "soc_end": 0.7,\n      "location": "Domov",\n      "location_type": "home",\n      "cost_czk": 8.5,\n      "energy_kwh": 1.6,\n      "petrol_price": 39.99,\n      "duration_min": 54,\n      "grid_kwh": 1.3076923076923077,\n      "solar_kwh": 0.2923076923076924,\n      "petrol_price_estimated": 0,\n      "petrol_price_source": "sheet",\n      "km_since_last_charge": 2,\n      "drive_kwh_battery": 0.0\n    },\n    {\n      "date": "2026-11-13 11:19:00",\n      "odometer": 68242,\n      "soc_start": 0.48,\n      "soc_end": 0.66,\n      "location": "DC/AC EVMapa",\n      "location_type": "public",\n      "cost_czk": 44.86,\n      "energy_kwh": 7.0,\n      "petrol_price": 39.99,\n      "duration_min": 43,\n      "grid_kwh": 7.0,\n      "solar_kwh": 0.0,\n      "petrol_price_estimated": 0,\n      "petrol_price_source": "sheet",\n      "km_since_last_charge": 0,\n      "drive_kwh_battery": 0.0\n    },\n    {\n      "date": "2026-11-13 11:12:00",\n      "odometer": 68242,\n      "soc_start": 0.45,\n      "soc_end": 0.48,\n      "location": "DC/AC EVMapa",\n      "location_type": "public",\n      "cost_czk": 0.0,\n      "energy_kwh": 2.0,\n      "petrol_price": 39.99,\n      "duration_min": 1,\n      "grid_kwh": 2.0,\n      "solar_kwh": 0.0,\n      "petrol_price_estimated": 0,\n      "petrol_price_source": "sheet",\n      "km_since_last_charge": 0,\n      "drive_kwh_battery": 0.0\n    }\n  ],\n  "notes": [\n    "One row per EV charging session.",\n    "All money is in CZK; all energy is in kWh.",\n    "\'Consumption\' always means kWh/100 km = SUM(drive_kwh_battery) / SUM(km_since_last_charge) × 100. Total kWh charged (energy_kwh) is NOT consumption.",\n    "Home charging uses solar first; whatever solar cannot cover is bought from the grid at a fixed 6.5 CZK/kWh.",\n    "So at home: cost_czk = 0 means 100 % solar; cost_czk > 0 means part (or all) came from the grid.",\n    "grid_kwh (home) = min(cost_czk / 6.5, energy_kwh); solar_kwh = energy_kwh - grid_kwh.",\n    "Public charging is always 100 % grid: grid_kwh = energy_kwh, solar_kwh = 0, price per kWh varies by charger. Public sessions with cost 0 are free charging at family; exclude them from price comparisons.",\n    "Effective price per kWh of a session = cost_czk / energy_kwh.",\n    "Filter on location_type (not location) to split home vs public.",\n    "To filter by month use strftime(\'%Y-%m\', date) = \'2026-10\', or a half-open range date >= \'2026-10-01\' AND date < \'2026-11-01\'. Never BETWEEN ... AND \'…-31\'.",\n    "Use tavily_search for current information not in the database (e.g. public charger tariffs, fuel prices).",\n    "petrol_price is filled for every session; missing values come from CSU weekly averages or interpolation (see petrol_price_source). When a petrol comparison relies on estimated prices (petrol_price_estimated = 1), say so briefly in the answer; do not search for historical petrol prices."\n  ]\n}', 'id': 'lc_da37d6e4-47d6-422e-bb90-593927b51551'}]
================================== Ai Message ==================================
Tool Calls:
  ev_consumption (WgZ2lnL1RMuqL5mRtFjscMmvggeeHlYQ)
 Call ID: WgZ2lnL1RMuqL5mRtFjscMmvggeeHlYQ
  Args:
    end_date: 2026-09-30
    start_date: 2026-09-01
================================= Tool Message =================================
Name: ev_consumption

[{'type': 'text', 'text': '{\n  "start_date": "2026-09-01",\n  "end_date": "2026-09-30",\n  "sessions": 10,\n  "distance_km": 739,\n  "drive_kwh_battery": 77.77,\n  "kwh_per_100km": 10.52\n}', 'id': 'lc_4f9565ff-d872-49ac-9ea8-38e5343fab5a'}]
================================== Ai Message ==================================
Tool Calls:
  ev_consumption (GqAhfEkx99GgJuiRii0f470cq9VpSckr)
 Call ID: GqAhfEkx99GgJuiRii0f470cq9VpSckr
  Args:
    end_date: 2026-11-30
    start_date: 2026-11-01
================================= Tool Message =================================
Name: ev_consumption

[{'type': 'text', 'text': '{\n  "start_date": "2026-11-01",\n  "end_date": "2026-11-30",\n  "sessions": 7,\n  "distance_km": 152,\n  "drive_kwh_battery": 26.95,\n  "kwh_per_100km": 17.73\n}', 'id': 'lc_b8587e4f-175a-46e2-a616-e49afd1f5a00'}]
================================== Ai Message ==================================

Based on the data provided:

*   **September 2026:** Your consumption was **10.52 kWh/100 km** over a distance of 739 km.
*   **November 2026:** Your consumption was **17.73 kWh/100 km** over a distance of 152 km.

Your EV consumption (kWh/100 km) was higher in November. A common reason for this difference is weather, as colder temperatures significantly increase battery heating requirements. I will check the average temperatures for both months to confirm this.
Tool Calls:
  avg_temperature (bx4fzkb0zz8i1bvEARBcVulMfDBbZ3ov)
 Call ID: bx4fzkb0zz8i1bvEARBcVulMfDBbZ3ov
  Args:
    end_date: 2026-09-30
    start_date: 2026-09-01
================================= Tool Message =================================
Name: avg_temperature

[{'type': 'text', 'text': '{\n  "start_date": "2026-09-01",\n  "end_date": "2026-09-30",\n  "avg_temperature_c": 16.5,\n  "min_daily_mean_c": 10.8,\n  "max_daily_mean_c": 23.0,\n  "days_with_data": 30,\n  "days_missing": 0\n}', 'id': 'lc_4e6c6060-5ed4-4654-b423-17e703476803'}]
================================== Ai Message ==================================
Tool Calls:
  avg_temperature (42by8NxCPZYCBimabGzEwWPDuTfZems3)
 Call ID: 42by8NxCPZYCBimabGzEwWPDuTfZems3
  Args:
    end_date: 2026-11-30
    start_date: 2026-11-01
================================= Tool Message =================================
Name: avg_temperature

[{'type': 'text', 'text': '{\n  "start_date": "2026-11-01",\n  "end_date": "2026-11-30",\n  "avg_temperature_c": 3.3,\n  "min_daily_mean_c": -4.8,\n  "max_daily_mean_c": 9.2,\n  "days_with_data": 30,\n  "days_missing": 0\n}', 'id': 'lc_cf7be1eb-4ebb-4075-be44-dadeab47e902'}]
================================== Ai Message ==================================

The primary reason for your higher consumption in November (17.73 kWh/100 km) compared to September (10.52 kWh/100 km) is the significant drop in average air temperature.

*   **September 2026** had an average temperature of **16.5°C**.
*   **November 2026** had a much colder average temperature of **3.3°C**.

Colder weather forces the EV's battery management system to use more energy for cabin and battery thermal management, which substantially increases the energy consumed per kilometer.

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
pip install openmeteo-requests
py -m pip install visualizer

pip freeze | Out-File -Encoding utf8 requirements.txt
```
delete line pywin32==312

uv run fastmcp dev inspector .\mcp_server\charging_db_server.py

      print(df.info())
            #print(df.iloc[117])

# Repo layout

ev-charging-agent/
├── mcp_server/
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
