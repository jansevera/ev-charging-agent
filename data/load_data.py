import pandas as pd
from sqlite3 import connect
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent



# grid price
load_dotenv(BASE_DIR.parent / ".env")
HOME_GRID_PRICE_CZK_KWH = float(os.getenv("HOME_GRID_PRICE_CZK_KWH", "6.5"))

HEADER_NAMES = ["Date", "Odometer", "SOC start", "SOC end", "Location",	"location type",	"Cost CZK",	"Energy kwh",	"Time", "Delivered",	"Petrol Price"]

def load_data():
   conn = connect(BASE_DIR / "charging_data.sqlite")
   try:
      source_file = Path(BASE_DIR / 'historie-nabijeni.xlsx')

      if source_file.exists():
         print("Using main data file 'historie-nabijeni.xlsx'")
      else:
         print("Main data file 'historie-nabijeni.xlsx' not found. Using sample.")
         source_file = Path(BASE_DIR / 'sample_charging.xlsx')

      df = pd.read_excel(source_file, sheet_name=os.getenv("SHEET_NAME", "Charging"), engine="openpyxl", header=6, usecols="A, B, C, E, F, H, I, J, N, O, W", names=HEADER_NAMES)
      df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

      before = len(df)

      df["date"] = pd.to_datetime(df["date"], format="%d.%m.%Y %H:%M", errors="coerce")
      df = df.dropna(subset=["date"])

      if before - len(df) > 0:
         print(f"Dropped {before - len(df)} rows without a valid date")

      df["odometer"] = df["odometer"].str.replace(r"\D", "", regex=True).astype("Int64")

      parts = df["time"].str.extract(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*min)?").astype(float).fillna(0)
      df["duration_min"] = (parts[0] * 60 + parts[1]).astype("Int64")

      df["cost_czk"] = (
         df["cost_czk"].astype(str)
         .str.replace(r"\s", "", regex=True)       # drop spaces, incl. non-breaking (e.g. "1 234,50")
         .str.extract(r"(\d+(?:,\d+)?)")[0]        # "9,75CZK" -> "9,75", "--CZK" -> NaN
         .str.replace(",", ".")                    # Czech decimal comma -> dot
         .astype(float)
         .fillna(0)
      )

      # replacing values with delivered kWh
      df["energy_kwh"] = df["delivered"].where(df["delivered"] > 0, df["energy_kwh"])

      before = len(df)
      df = df[df["energy_kwh"] != 0]
      if before - len(df) > 0:
         print(f"Dropped {before - len(df)} rows with zero energy")

      # Home: the grid price is fixed, so cost / price = kWh drawn from the grid; the rest is solar.
      # Public: everything counts as grid, no solar.
      is_home = df["location"].fillna("").str.strip().str.lower().str.startswith("domov")
      df["location_type"] = is_home.map({True: "home", False: "public"})
      home_grid_kwh = (df["cost_czk"].fillna(0) / HOME_GRID_PRICE_CZK_KWH).clip(upper=df["energy_kwh"])
 

      df["grid_kwh"] = home_grid_kwh.where(is_home, df["energy_kwh"])
      df["solar_kwh"] = (df["energy_kwh"] - df["grid_kwh"]).clip(lower=0)


      df = df.drop(columns=["time", "delivered"])

      df = df.sort_values("date").reset_index(drop=True)
      
      df["km_since_last_charge"] = df["odometer"].diff()

      capacity = float(os.getenv("BATTERY_CAPACITY_KWH", "34.11"))
      df["drive_kwh_battery"] = (df["soc_end"].shift() - df["soc_start"]) * capacity

      df.to_sql("charging_sessions", conn, if_exists="replace", index=False)
   finally:
      conn.close()

if __name__ == "__main__":
    load_data()