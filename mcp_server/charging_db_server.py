"""Charging MCP server — FastMCP.

"""

from mcp.server.fastmcp import FastMCP
import ast
import operator
import sqlite3
from pathlib import Path
import os
from dotenv import load_dotenv
from contextlib import closing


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

COLUMN_DESCRIPTIONS = {
    "date": "Start of the charging session, stored as text 'YYYY-MM-DD HH:MM:SS' (use strftime/date() on it).",
    "odometer": "Car odometer reading at the session, in km.",
    "soc_start": "Battery state of charge when plugged in, as a fraction 0-1 (0.5 = 50 %).",
    "soc_end": "Battery state of charge when unplugged, as a fraction 0-1 (0.63 = 63 %). Percentage points added = (soc_end - soc_start) * 100.",
    "location": "Free-text name of the charging place, in Czech (e.g. 'Domov - ...' = home, 'DC/AC Lidl ...' = public charger).",
    "location_type": "Category of the place: 'home' or 'public' (lowercase). See notes for how it affects cost and solar.",
    "cost_czk": "Price paid for the session, in CZK (Czech crowns). 0 at home means fully solar-charged.",
    "energy_kwh": "Total energy delivered to the car in the session, in kWh.",
    "petrol_price": "Petrol price at the time of the session, in CZK per litre; used to compare EV cost with a petrol car.",
    "duration_min": "Session duration in minutes.",
    "grid_kwh": "Part of energy_kwh drawn from the electricity grid (derived, see notes).",
    "solar_kwh": "Part of energy_kwh supplied by home solar panels (derived, see notes). Always 0 for public sessions.",
    "km_since_last_charge": "Km driven since the previous session (odometer - previous row's odometer). NULL on the first row. Sum it for total distance driven in a period.",
    "drive_kwh_battery": "Battery energy used for driving since the previous session taken from the battery, not energy taken from the charger, in kWh: (previous soc_end - soc_start) * battery capacity. NULL on the first row. Consumption kWh/100 km = SUM(drive_kwh_battery) / SUM(km_since_last_charge) * 100. ",

}

NOTES = [
    "One row per EV charging session.",
    "All money is in CZK; all energy is in kWh.",
    f"Home charging uses solar first; whatever solar cannot cover is bought from the grid at a fixed {HOME_GRID_PRICE_CZK_KWH} CZK/kWh.",
    "So at home: cost_czk = 0 means 100 % solar; cost_czk > 0 means part (or all) came from the grid.",
    f"grid_kwh (home) = min(cost_czk / {HOME_GRID_PRICE_CZK_KWH}, energy_kwh); solar_kwh = energy_kwh - grid_kwh.",
    "Public charging is always 100 % grid: grid_kwh = energy_kwh, solar_kwh = 0, price per kWh varies by charger. Public sessions with cost 0 are free charging at family; exclude them from price comparisons.",
    "Effective price per kWh of a session = cost_czk / energy_kwh.",
    "Filter on location_type (not location) to split home vs public.",
    "To filter by month use strftime('%Y-%m', date) = '2026-10', or a half-open range date >= '2026-10-01' AND date < '2026-11-01'. Never BETWEEN ... AND '…-31'.",
    "Use tavily_search for current information not in the database (e.g. public charger tariffs, fuel prices).",
    "If petrol price is not available for the charging session, use tavily_search to find it."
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

if __name__ == "__main__":
    # stdio is the default transport.
    mcp.run()
