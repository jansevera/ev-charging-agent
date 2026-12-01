# EV Charging Agent

An LLM agent that answers questions about my EV charging history: costs, consumption, solar vs. grid energy, and a comparison with a petrol car. It works with tools served over **MCP**: an SQL database built from the MyBMW charging export, a calculator, historical weather and web search. It comes in two architectures built with **LangGraph**, **ReAct** and **Plan-Execute**, which are compared on the same questions with the same model.

> Example questions
> - *Why was my consumption higher in November than in September?*
> - *For each month since June, compare what I paid for charging with what a petrol car would have cost, tell me which month saved the most, and estimate yearly savings.*
> - *How much did I spend on public charging in August?*
> - *Is my 12.3 kWh/100 km good?* (the agent compares my consumption with official figures found on the web)

---

## How the assignment is covered

| Requirement | Solution |
|---|---|
| Agent with tools answering via an LLM | Two agents: **ReAct** (`agent/react_agent.py`) and **Plan-Execute** (`agent/plan_execute_agent.py`) |
| Framework | **LangChain 1.0 / LangGraph** (`create_agent`, `StateGraph`) |
| MCP instead of framework-specific tools | Own **FastMCP** server (stdio) + remote **Tavily MCP** server (HTTP), connected through `langchain-mcp-adapters` |
| Tools | SQL database (SQLite), web search (Tavily), calculator, weather archive (Open-Meteo) |

---

## Architecture

```mermaid
flowchart LR
    U[User CLI<br/>main.py] -->|--agent react| R[ReAct agent<br/>create_agent + memory]
    U -->|--agent plan| P[Plan-Execute agent<br/>LangGraph StateGraph]
    R --> C[MultiServerMCPClient]
    P --> C
    C -->|stdio| S[charging MCP server<br/>FastMCP]
    C -->|streamable HTTP| T[Tavily MCP<br/>tavily_search]
    S --> DB[(SQLite<br/>read-only)]
    S --> W[Open-Meteo<br/>weather archive]
    X[MyBMW export .xlsx] --> L[data/load_data.py]
    CSU[ČSÚ weekly<br/>petrol prices] --> L
    L --> DB
```

Both agents share the same MCP client, tools and LLM (`agent/common.py`), so the comparison is fair. Every tool call goes through a `tool_guard` middleware: a timeout or a crash becomes an error message for the model ("do not guess the result") instead of hanging the agent.

### Plan-Execute graph

```mermaid
flowchart LR
    START --> Describe --> Planner --> Executor --> Replanner
    Replanner -->|more steps| Executor
    Replanner -->|answer ready| END
```

- **Describe** calls `describe_table` once and lists the available tools, so every later node knows the schema, the business rules and what it can do.
- **Planner** (structured output, no tools) splits the question into at most 5 concrete steps.
- **Executor** is a ReAct agent that does **one** step, with the results of the previous steps in its context.
- **Replanner** either writes the final answer or returns the remaining steps. It is told to respond as soon as the results answer the question and to check that every number comes from a tool output.

The rendered graph is also saved to `graph.png`.

---

## Tools

| Server | Tool | What it does |
|---|---|---|
| charging (own, stdio) | `describe_table()` | Columns with units and meaning, `location_type` values, date range, example rows and **business rules** (notes) |
| | `run_query(sql, max_rows)` | Read-only SQL. Returns `rows`, `row_count` and `truncated` so the model knows when a result was cut off |
| | `ev_consumption(start, end)` | Consumption in kWh/100 km for a period (the most important metric, precomputed so the model can't define it wrong) |
| | `petrol_car_consumption(distance_km)` | Litres a comparable petrol car would burn (assumed l/100 km from config) |
| | `calculate(expression)` | Safe arithmetic, so the LLM doesn't do maths in its head (see [Security](#security)) |
| | `avg_temperature(start, end)` | Average daily temperature from the Open-Meteo archive, to explain changes in consumption |
| Tavily (remote MCP) | `tavily_search` | Current information that isn't in the database (e.g. charging tariffs). Other Tavily tools are filtered out |

---

## Data

`data/load_data.py` turns the MyBMW charging export into the SQLite table `charging_sessions`. It runs automatically when you start `main.py`. If the real export (`data/historie-nabijeni.xlsx`, gitignored) is missing, it falls back to the anonymised **`data/sample_charging.xlsx`**.

> **The sheet with the charging data must be named `Charging`.** If your export uses a different sheet name, rename the sheet or set `SHEET_NAME` in `.env`.

Cleaning:
- Czech dates and numbers (`22.11.2026 10:40`, `68 578 km` with a non-breaking space, `9,75 CZK`, `3h 24min`) are converted to ISO dates and numbers
- the BMW footer and empty rows are dropped (`to_datetime(errors="coerce")` + `dropna`)
- failed sessions (0 kWh) are dropped **before** the "since last charge" columns are computed

Derived columns, so the model doesn't have to do the tricky parts itself:

| Column | Meaning |
|---|---|
| `grid_kwh`, `solar_kwh` | Home charging is solar first; any cost at home is grid power at a fixed price, so `grid_kwh = cost / price`. Public charging is 100 % grid |
| `km_since_last_charge` | `odometer.diff()` after sorting by date (the export is newest-first) |
| `drive_kwh_battery` | Battery energy used for driving since the previous charge: `(previous soc_end − soc_start) × capacity` |
| `petrol_price`, `petrol_price_source` | The price recorded in my sheet → else the **ČSÚ** national weekly average (`data/csu_petrol.py`) → else interpolated over time. The source is kept so the agent can say when a price is estimated |

**Consumption is measured from the battery, not from the charger.** The kWh in the export are 18–44 % higher than the energy that actually ends up in the battery (charging losses etc.). With the battery-based formula, October comes out at **12.3 kWh/100 km**, which matches the car's own trip computer (about 13). That validates both the formula and the battery capacity setting.

---

## Setup

Requires **Python 3.12+**.

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then fill in your keys
```

`.env` settings:

| Variable | Meaning |
|---|---|
| `OPENAI_API_KEY` | API key (any string for a local server) |
| `LLM_BASE_URL` | Empty = OpenAI API, or an OpenAI-compatible local server (e.g. `http://localhost:8888/v1`) |
| `LLM_MODEL` | Model name, e.g. an OpenAI model or `unsloth/gemma-4-E4B-it-GGUF` |
| `TAVILY_API_KEY` | Key for Tavily web search |
| `SHEET_NAME` | Sheet with charging data in the export (default `Charging`) |
| `BATTERY_CAPACITY_KWH` | Usable battery capacity, used for `drive_kwh_battery` |
| `HOME_GRID_PRICE_CZK_KWH` | Grid price at home, used for the solar/grid split |
| `PETROL_CAR_CONSUMPTION_PER_100_KM` | Assumed consumption of a comparable petrol car |
| `TOOL_TIMEOUT_SECONDS` | Max time for one tool call |

## Running

```powershell
python main.py --agent react     # ReAct chat loop (default), remembers the conversation
python main.py --agent plan      # Plan-Execute, one question
```

To see every tool call, tool result and the model's reasoning, run an agent module directly with `--info` (the database must already exist, e.g. after one run of `main.py` or `python data/load_data.py`):

```powershell
python main.py --agent react --info     # also: --tools (list tools), --forget (delete saved conversation)
python -m agent.plan_execute_agent --info
```

The MCP server can also be tested on its own, without an LLM: `python mcp_server/client.py` (or with MCP Inspector).

---

## Experiments: ReAct vs. Plan-Execute

All runs used the same local model (**Gemma 4 E4B**, a small 4B model) and the same tools. Between runs I changed one thing at a time: the notes in `describe_table`, the tool set, or the planner prompt. Runs 1–2 used the sample dataset, the rest the full dataset.

### Question 1: *"Why was my consumption higher in November than in September?"*

Correct answer (full dataset): **10.52 → 17.26 kWh/100 km**, with the average temperature dropping from **16.5 °C to 3.3 °C**.

| # | Agent | Setup | Numbers | Wrong conclusions | Complete | Tool calls |
|---|---|---|---|---|---|---|
| 1 | ReAct | no `ev_consumption`, original notes | ❌ wrong metric (kWh charged), **invented distances** | ❌ "consumption was *lower*" | ❌ | 3 |
| 2 | ReAct | + `ev_consumption`, `avg_temperature` | ✅ | ✅ none | ✅ | 5 |
| 3 | Plan-Execute | + `ev_consumption` | ✅ | ❌ blamed where I charged | ✅ | ~10 |
| 4 | Plan-Execute | no `ev_consumption` | ✅ | ❌ "vehicle degradation", charging location | ✅ | ~13 |
| 5 | ReAct | no `ev_consumption`, **new notes** | ✅ | ✅ none | ✅ | 7 |
| 6 | Plan-Execute | new notes + max steps + "respond when answered" | ✅ | ✅ none | ❌ no temperature step ("no weather data available") | 4 |
| 7 | Plan-Execute | + **tool list given to the planner** | ✅ | ✅ none | ✅ | 4 |

Run 1 is worth showing, because the answer looks convincing and almost none of it is true:

> *"Your energy consumption was significantly **lower** in November (48.0 kWh) compared to September (141.5 kWh) … November: 258 km"*

The agent added up the kWh charged instead of calculating kWh/100 km, never queried the distance, and made up 1,135 km and 258 km. The real distances were 739 km and 152 km. Run 5 shows that the fix was the **definition in the notes**, not the architecture.

### Question 2: *"For each month since June, compare what I paid for charging with what a petrol car would have cost…"*

Correct answer (petrol at 6.8 l/100 km, petrol price weighted by km):

| Month | EV cost | Petrol cost | Saving |
|---|---|---|---|
| 2026-06 | 1,956.03 | 4,438.99 | 2,482.96 |
| 2026-07 | 94.17 | 1,729.75 | 1,635.58 |
| **2026-08** | 789.20 | 6,773.04 | **5,983.84** |
| 2026-09 | 0.00 | 2,247.73 | 2,247.73 |
| 2026-10 | 0.00 | 2,112.96 | 2,112.96 |
| 2026-11 | 562.11 | 1,853.76 | 1,291.65 |
| **Total** | | | **15,754.71** (≈ 31,500 / year extrapolated) |

| # | Agent | Setup | Result | Tool calls |
|---|---|---|---|---|
| 8 | Plan-Execute | original | ❌ calculated June only, **invented the other 5 months** (mostly off by ×10) | 4 |
| 9 | ReAct | original | ✅ all months via `calculate`, ❌ no yearly estimate | 12 |
| 10 | Plan-Execute | + replanner checks | ✅ calculations, ❌ **savings put in the "petrol cost" column** and subtracted again | 9 |
| 11 | ReAct | + note with an **example SQL query** | ✅ one query, ✅ yearly estimate, ⚠️ total summed in its head (off by 0.10) | 2 |
| 12 | Plan-Execute | + same note | ✅ exact (total via `calculate`), ✅ yearly estimate | 2 |

### Conclusions

1. **Data, tools and notes mattered more than the architecture.** The biggest improvements came from a clear definition of "consumption", a dedicated `ev_consumption` tool, an example SQL query in the notes, and giving the planner the tool list. With those, both agents reached the right answer in 2–7 tool calls.
2. **Plan-Execute** is good at not skipping steps (runs 3–4 got the numbers right even without the dedicated tool), but its planner tends to add exploratory steps, and those produce **invented causes**. The split between executor and replanner also loses track of what a number means (run 10) or whether a step was done correctly (run 8).
3. **ReAct** keeps everything in one context, so it keeps track of numbers well and stops when it has enough. Its weakness is answering only part of a question (run 9 ignored "yearly").
4. **A small model's mistakes in arithmetic and in labelling numbers** are best prevented by computing in SQL or a dedicated tool with **named result columns**, not by better prompting.
5. **Results vary between runs** (the LLM isn't deterministic): the same Plan-Execute question once returned the full table and once only a summary. Each row above is one sample.

---

## Lessons learned

Ways to steer the agent, from least to most reliable: **conversation memory → system prompt → tool descriptions/notes → the shape of the data and dedicated tools.**

- **Dates stored as text:** `BETWEEN '2026-10-01' AND '2026-10-31'` silently drops every session on the 31st (`'2026-10-31 14:00' > '2026-10-31'`). For May this meant 375.54 instead of **466.77 CZK**. Fixed with a note: use `strftime('%Y-%m', date)` or a half-open range.
- **Stale memory:** after fixing the notes, the ReAct agent still made the old mistake, because its saved conversation contained the old schema and its own old queries. Solved with `--forget`. Tests should always start with a fresh thread.
- **The off-by-one in "since last charge":** the energy charged at a session replaces the driving *since the previous charge*. Counting the distance from the first session of the month misses the driving before it (17.3 instead of 15.3 kWh/100 km in an early version).
- **Averaging ratios:** `AVG(cost / energy)` is wrong. The average price is `SUM(cost) / SUM(energy)` (4.32 vs. **3.98 CZK/kWh** for November). The same goes for petrol prices weighted by km.
- **Correlation vs. cause:** given room, the model "explained" consumption with where I charged. A note now says that consumption doesn't depend on where or how the car was charged.
- **Tavily wasn't used** for "why is consumption higher in winter?", because the model already knows that. That's the right decision; the `avg_temperature` tool brought real evidence instead.
- **A Python trap found thanks to a trace:** a missing comma in the `NOTES` list merged two notes into one, because `"a" "b"` becomes `"ab"`.
- **No `print()` in a stdio MCP server:** stdout is the protocol channel, and any print corrupts it.

---

## Security

- **Read-only database:** SQLite is opened with `?mode=ro`, so the database itself rejects writes, which is more robust than checking that the SQL starts with `SELECT`:
  ```
  run_query("DROP TABLE charging_sessions")
  → Error executing tool run_query: SQL error: attempt to write a readonly database
  ```
- **`calculate` never uses `eval()`.** `eval()` runs any Python code, so an expression like `__import__('os').remove('data/charging_data.sqlite')` (from a confused model or a prompt injection in web search results) would delete files. The expression is parsed with the `ast` module instead, and only numbers, `+ - * /`, unary `+/-` and parentheses are allowed. `**` is left out on purpose, because `9**9**9` would freeze the server. Input is capped at 200 characters.
  ```
  calculate("102.4 * 7.5")                    -> 768.0
  calculate("__import__('os').remove('x')")   -> Error: Unsupported element: Call
  ```
- **Secrets and personal data stay local:** API keys are in `.env`. The real charging export, the database and the agent's memory are gitignored, and the repository only contains an anonymised sample.

---

## Limitations

- **Battery level is in whole percent.** Over a month the error is small (about ±0.5 kWh), but for short distances (e.g. one short trip) the consumption figure is unreliable.
- **Assumptions from config:** petrol car consumption (6.8 l/100 km), grid price at home and battery capacity are fixed values.
- **Temperature comes from one fixed location**, not from where the car actually drove.
- **The yearly estimate** extrapolates June–November. The missing months are winter and spring, with less solar and more paid charging, so it is probably too high.
- **One run per configuration** with a small local model. Results vary between runs.

---

## Repository layout

```
ev-charging-agent/
├── main.py                       # entry point: loads data, then runs --agent react|plan
├── agent/
│   ├── common.py                 # shared MCP client, LLM and tool_guard middleware
│   ├── react_agent.py            # ReAct agent with persistent memory (SQLite checkpointer)
│   ├── plan_execute_agent.py     # Plan-Execute graph (Describe → Planner → Executor → Replanner)
│   └── visualizer.py             # saves the graph as graph.png
├── mcp_server/
│   ├── charging_db_server.py     # FastMCP server with all charging tools
│   └── client.py                 # tests the server without an LLM (incl. the DROP TABLE test)
├── data/
│   ├── load_data.py              # MyBMW export → SQLite (cleaning + derived columns)
│   ├── csu_petrol.py             # ČSÚ weekly petrol prices
│   ├── get_weather.py            # Open-Meteo historical temperature
│   ├── sample_charging.xlsx      # anonymised sample data
│   └── avg_petrol_prices.xlsx    # ČSÚ open data (CENPHMT)
├── graph.png                     # Plan-Execute graph
├── .env.example
└── requirements.txt
```
