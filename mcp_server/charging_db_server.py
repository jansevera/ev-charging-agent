"""Charging MCP server — FastMCP.

"""

from mcp.server.fastmcp import FastMCP
import ast
import operator
import sqlite3
import sys
from datetime import date
from pathlib import Path
import os
from dotenv import load_dotenv
from contextlib import closing

# The server is started as a script (python mcp_server/charging_db_server.py), so only
# mcp_server/ is on sys.path. Add the project root so the data package can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# Import at module level, NOT inside the tool: get_weather pulls in numpy (via
# openmeteo_sdk), and importing numpy for the first time inside a tool call kills
# the stdio server on Windows — the call then hangs until the client gives up.
from data.get_weather import get_weather


mcp = FastMCP("charging-fastmcp")
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "charging_data.sqlite"
TABLE = "charging_sessions"

def sql_query(sql: str, params: tuple = (), max_rows: int | None = None) -> list[dict]:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    # mode=ro: SQLite itself rejects any write (INSERT/UPDATE/DROP...)
    with closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql, params)
        rows = cur.fetchmany(max_rows) if max_rows else cur.fetchall()
        return [dict(r) for r in rows]

# grid price
load_dotenv(Path(__file__).resolve().parent.parent / ".env")
HOME_GRID_PRICE_CZK_KWH = float(os.getenv("HOME_GRID_PRICE_CZK_KWH", "6.5"))
PETROL_CAR_CONSUMPTION_PER_100_KM = float(os.getenv("PETROL_CAR_CONSUMPTION_PER_100_KM", "6.8"))

COLUMN_DESCRIPTIONS = {
    "date": "Start of the charging session, stored as text 'YYYY-MM-DD HH:MM:SS' (use strftime/date() on it).",
    "odometer": "Car odometer reading at the session, in km.",
    "soc_start": "Battery state of charge when plugged in, as a fraction 0-1 (0.5 = 50 %).",
    "soc_end": "Battery state of charge when unplugged, as a fraction 0-1 (0.63 = 63 %). Percentage points added = (soc_end - soc_start) * 100.",
    "location": "Free-text name of the charging place, in Czech (e.g. 'Domov - ...' = home, 'DC/AC Lidl ...' = public charger).",
    "location_type": "Category of the place: 'home' or 'public' (lowercase). See notes for how it affects cost and solar.",
    "cost_czk": "Price paid for the session, in CZK (Czech crowns). 0 at home means fully solar-charged.",
    "energy_kwh": "Total energy delivered to the car in the session, in kWh.",
    "petrol_price": "Petrol (Natural 95) price at the time of the session, in CZK per litre; used to compare EV cost with a petrol car. Always filled; see petrol_price_source for where the value comes from.",
    "petrol_price_estimated": "1 if petrol_price was not recorded in the spreadsheet and was filled in (from CSU or interpolation), 0 if it is the recorded price.",
    "petrol_price_source": "Where petrol_price comes from: 'sheet' = price recorded by the owner, 'csu' = Czech Statistical Office national weekly average for that week, 'interpolated' = estimated over time from neighbouring known prices.",
    "duration_min": "Session duration in minutes.",
    "grid_kwh": "Part of energy_kwh drawn from the electricity grid (derived, see notes).",
    "solar_kwh": "Part of energy_kwh supplied by home solar panels (derived, see notes). Always 0 for public sessions.",
    "km_since_last_charge": "Km driven since the previous session (odometer - previous row's odometer). NULL on the first row. Sum it for total distance driven in a period.",
    "drive_kwh_battery": "Battery energy used for driving since the previous session taken from the battery, not energy taken from the charger, in kWh: (previous soc_end - soc_start) * battery capacity. NULL on the first row. Consumption kWh/100 km = SUM(drive_kwh_battery) / SUM(km_since_last_charge) * 100. ",

}

NOTES = [
    "One row per EV charging session.",
    "All money is in CZK; all energy is in kWh.",
    "'Consumption' always means kWh/100 km = SUM(drive_kwh_battery) / SUM(km_since_last_charge) × 100. Total kWh charged (energy_kwh) is NOT consumption.",
    "Consumption (kWh/100 km) is independent of where or how the car was charged; cost and energy source don't affect it.",
    "Average price per kWh = SUM(cost_czk) / SUM(energy_kwh), never AVG of ratios.",
    f"Home charging uses solar first; whatever solar cannot cover is bought from the grid at a fixed {HOME_GRID_PRICE_CZK_KWH} CZK/kWh.",
    "So at home: cost_czk = 0 means 100 % solar; cost_czk > 0 means part (or all) came from the grid.",
    f"grid_kwh (home) = min(cost_czk / {HOME_GRID_PRICE_CZK_KWH}, energy_kwh); solar_kwh = energy_kwh - grid_kwh.",
    "Public charging is always 100 % grid: grid_kwh = energy_kwh, solar_kwh = 0, price per kWh varies by charger. Public sessions with cost 0 are free charging at family; exclude them from price comparisons.",
    "Effective price per kWh of a session = cost_czk / energy_kwh.",
    "Filter on location_type (not location) to split home vs public.",
    "To filter by month use strftime('%Y-%m', date) = '2026-10', or a half-open range date >= '2026-10-01' AND date < '2026-11-01'. Never BETWEEN ... AND '…-31'.",
    "Use tavily_search for current information not in the database (e.g. public charger tariffs, fuel prices).",
    "petrol_price is filled for every session; missing values come from CSU weekly averages or interpolation (see petrol_price_source). When a petrol comparison relies on estimated prices (petrol_price_estimated = 1), say so briefly in the answer; do not search for historical petrol prices.",
    f"For per-row calculations across many rows (e.g. monthly petrol cost), compute them in SQL, not with calculate. The petrol car consumption is {PETROL_CAR_CONSUMPTION_PER_100_KM} l/100 km (a value from config).",
    "Every number must come from a tool result",
    f"Petrol car comparison: assume a petrol car uses {PETROL_CAR_CONSUMPTION_PER_100_KM} l/100 km (a value from config). "
    f"Compute it in ONE SQL query, never month by month with calculate: "
    f"SELECT strftime('%Y-%m', date) AS month, SUM(cost_czk) AS ev_cost_czk, "
    f"SUM(km_since_last_charge * petrol_price) / 100 * {PETROL_CAR_CONSUMPTION_PER_100_KM} AS petrol_cost_czk, "
    f"SUM(km_since_last_charge * petrol_price) / 100 * {PETROL_CAR_CONSUMPTION_PER_100_KM} - SUM(cost_czk) AS saving_czk "
    f"FROM charging_sessions WHERE ... GROUP BY month",
    "For a yearly estimate from fewer than 12 months, extrapolate (total / months × 12) and state the assumption; mention that summer months may differ (solar).",
]


@mcp.tool()
def describe_table() -> dict:
    """Describe the charging_sessions table (one row per EV charging session):
    columns with type, unit and meaning, distinct location_type values, date range,
    example rows, and business rules (currency, home solar vs grid logic).
    Call this before writing any SQL for run_query."""
    columns = [
        {
            "name": r["name"],
            "type": r["type"],
            "description": COLUMN_DESCRIPTIONS.get(r["name"], ""),
        }
        for r in sql_query(f'PRAGMA table_info("{TABLE}")')
    ]
    location_types = [
        r["location_type"]
        for r in sql_query(f'SELECT DISTINCT location_type FROM "{TABLE}" ORDER BY 1')
    ]
    stats = sql_query(
        f'SELECT COUNT(*) AS row_count, MIN(date) AS first_date, MAX(date) AS last_date FROM "{TABLE}"'
    )[0]
    examples = sql_query(f'SELECT * FROM "{TABLE}" ORDER BY date DESC', max_rows=3)

    return {
        "table": TABLE,
        "columns": columns,
        "distinct_location_type": location_types,
        "stats": stats,
        "example_rows": examples,
        "notes": NOTES,
    }



@mcp.tool()
def run_query(sql: str, max_rows: int = 100) -> dict:
    """Run a read-only SQL query (SQLite dialect) against the charging database.
    Use describe_table first to learn column names.
    Returns {"rows": [...], "row_count": n, "truncated": bool}. If truncated is true,
    the query matched more than max_rows rows and only the first max_rows are returned:
    do NOT treat them as the full result. Aggregate in SQL (COUNT/SUM/GROUP BY) or
    narrow the query instead."""
    limit = max(1, min(max_rows, 1000))
    try:
        # Fetch one extra row to detect whether the result was cut off.
        rows = sql_query(sql, max_rows=limit + 1)
    except sqlite3.Error as e:
        raise ValueError(f"SQL error: {e}") from e
    truncated = len(rows) > limit
    rows = rows[:limit]
    return {"rows": rows, "row_count": len(rows), "truncated": truncated}

@mcp.tool()
def petrol_car_consumption(distance_km: float) -> dict:
    """Return litres of petrol a comparable petrol car would burn over distance_km kilometres."""
    consumption = distance_km / 100 * float(os.getenv("PETROL_CAR_CONSUMPTION_PER_100_KM", "6.8"))
    return {"litres": consumption, "consumption_l_per_100km": float(os.getenv("PETROL_CAR_CONSUMPTION_PER_100_KM", "6.8"))}

###
# @mcp.tool()
# def ev_consumption(start_date: str, end_date: str) -> dict:
    """EV consumption (kWh/100 km) between start_date and end_date, both 'YYYY-MM-DD'
    and inclusive. Computed as SUM(drive_kwh_battery) / SUM(km_since_last_charge) * 100
    over the charging sessions in that range. Each session's values cover the driving
    since the previous charge, so period boundaries are approximate (by session date)."""
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as e:
        raise ValueError("Dates must be in 'YYYY-MM-DD' format.") from e
    if start > end:
        raise ValueError("start_date must not be after end_date.")

    # Half-open range on the text timestamp: date >= start AND date < end + 1 day.
    end_exclusive = date.fromordinal(end.toordinal() + 1)
    row = sql_query(
        f"""SELECT COUNT(*) AS sessions,
                   SUM(km_since_last_charge) AS distance_km,
                   SUM(drive_kwh_battery) AS drive_kwh_battery
            FROM "{TABLE}"
            WHERE date >= ? AND date < ?
              AND km_since_last_charge IS NOT NULL
              AND drive_kwh_battery IS NOT NULL""",
        (start.isoformat(), end_exclusive.isoformat()),
    )[0]

    distance = row["distance_km"] or 0
    kwh = row["drive_kwh_battery"] or 0
    if distance <= 0:
        raise ValueError(f"No driving data between {start} and {end}.")

    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "sessions": row["sessions"],
        "distance_km": round(distance, 1),
        "drive_kwh_battery": round(kwh, 2),
        "kwh_per_100km": round(kwh / distance * 100, 2),
    }

# Safe arithmetic: never eval() text from an LLM. We parse it into an AST and
# only walk node types we explicitly allow (numbers and + - * / with parentheses).
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_MAX_EXPRESSION_LEN = 200

def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        return _BIN_OPS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError(f"Unsupported element: {type(node).__name__}")


@mcp.tool()
def calculate(expression: str) -> dict:
    """Evaluate an arithmetic expression and return the exact result.
    Only numbers, + - * / and parentheses are allowed, e.g. "(102.4 * 7.5) / 3".
    Use this for any arithmetic on numbers from other tools instead of computing in your head."""
    if len(expression) > _MAX_EXPRESSION_LEN:
        raise ValueError(f"Expression too long (max {_MAX_EXPRESSION_LEN} characters).")
    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval_node(tree.body)
    except SyntaxError as e:
        raise ValueError(f"Invalid expression: {expression!r}") from e
    except ZeroDivisionError as e:
        raise ValueError("Division by zero.") from e
    return {"expression": expression, "result": result}

@mcp.tool()
def avg_temperature(start_date: str, end_date: str) -> dict:
    """Average daily mean air temperature (°C) in Brno between start_date and end_date,
    both 'YYYY-MM-DD' and inclusive. Historical data only: the archive lags a few days
    behind today, so recent days may be missing (reported in days_missing).
    Useful for explaining changes in consumption (kWh/100 km) between periods."""
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as e:
        raise ValueError("Dates must be in 'YYYY-MM-DD' format.") from e
    if start > end:
        raise ValueError("start_date must not be after end_date.")
    if start > date.today():
        raise ValueError("start_date is in the future; no temperature data available.")
    end = min(end, date.today())

    days = get_weather(start.isoformat(), end.isoformat())
    temps = [d["temperature_c"] for d in days if d["temperature_c"] is not None]
    if not temps:
        raise ValueError(f"No temperature data available for {start} to {end}.")

    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "avg_temperature_c": round(sum(temps) / len(temps), 1),
        "min_daily_mean_c": min(temps),
        "max_daily_mean_c": max(temps),
        "days_with_data": len(temps),
        "days_missing": len(days) - len(temps),
    }

if __name__ == "__main__":
    # stdio is the default transport.
    mcp.run()
