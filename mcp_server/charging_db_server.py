"""Charging MCP server — FastMCP.

"""

from mcp.server.fastmcp import FastMCP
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
    "location": "Free-text name of the charging place (e.g. 'Home', 'Public charger A').",
    "location_type": "Category of the place: 'home' or 'public' (lowercase). See notes for how it affects cost and solar.",
    "cost_czk": "Price paid for the session, in CZK (Czech crowns). 0 at home means fully solar-charged.",
    "energy_kwh": "Total energy delivered to the car in the session, in kWh.",
    "petrol_price": "Petrol price at the time of the session, in CZK per litre; used to compare EV cost with a petrol car.",
    "duration_min": "Session duration in minutes.",
    "grid_kwh": "Part of energy_kwh drawn from the electricity grid (derived, see notes).",
    "solar_kwh": "Part of energy_kwh supplied by home solar panels (derived, see notes). Always 0 for public sessions.",
}

NOTES = [
    "One row per EV charging session.",
    "All money is in CZK; all energy is in kWh.",
    f"Home charging uses solar first; whatever solar cannot cover is bought from the grid at a fixed {HOME_GRID_PRICE_CZK_KWH} CZK/kWh.",
    "So at home: cost_czk = 0 means 100 % solar; cost_czk > 0 means part (or all) came from the grid.",
    f"grid_kwh (home) = min(cost_czk / {HOME_GRID_PRICE_CZK_KWH}, energy_kwh); solar_kwh = energy_kwh - grid_kwh.",
    "Public charging is always 100 % grid: grid_kwh = energy_kwh, solar_kwh = 0, price per kWh varies by charger.",
    "Effective price per kWh of a session = cost_czk / energy_kwh.",
    "Filter on location_type (not location) to split home vs public.",
    "To filter by month use strftime('%Y-%m', date) = '2026-10', or a half-open range date >= '2026-10-01' AND date < '2026-11-01'. Never BETWEEN ... AND '…-31'."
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

if __name__ == "__main__":
    # stdio is the default transport.
    mcp.run()
