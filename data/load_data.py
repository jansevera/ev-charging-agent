import pandas as pd
from sqlite3 import connect
from pathlib import Path

BASE_DIR = Path(__file__).parent

conn = connect(BASE_DIR / "charging_data.sqlite")

HOME_GRID_PRICE_CZK_KWH = 6.5
 
df = pd.read_excel(BASE_DIR / "historie-nabijeni.xlsx", sheet_name="Charging", engine="openpyxl")
df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

df["odometer_km"] = df["odometr"].str.replace(r"\D", "", regex=True).astype("Int64")

df["date_formated"] = pd.to_datetime(df["date"], format="%d.%m.%Y %H:%M")

parts = df["time"].str.extract(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?").astype(float).fillna(0)
df["duration_min"] = (parts[0] * 60 + parts[1]).astype("Int64")

# Home: the grid price is fixed, so cost / price = kWh drawn from the grid; the rest is solar.
# Public: everything counts as grid, no solar.
is_home = df["location_type"].str.strip().str.lower() == "home"
home_grid_kwh = (df["costs"].fillna(0) / HOME_GRID_PRICE_CZK_KWH).clip(upper=df["energy"])

df["grid_kwh"] = home_grid_kwh.where(is_home, df["energy"])
df["solar_kwh"] = (df["energy"] - df["grid_kwh"]).clip(lower=0)

df.to_sql("q1_data", conn, if_exists="replace", index=False)
print(df.info())


sql = "SELECT strftime('%Y-%m', date_formated) AS month, SUM(costs) AS total_cost FROM q1_data GROUP BY month ORDER BY month;"


result = pd.read_sql_query(sql, conn)
print(result)

conn.close()