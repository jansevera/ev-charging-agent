"""Weekly average petrol prices from the Czech Statistical Office (CSU).

Source: open data set CENPHMT (average consumer fuel prices in CZ, weekly)
https://data.csu.gov.cz/opendata/sady/CENPHMT/distribuce/csv
Saved as data/avg_petrol_prices.xlsx. Prices are national averages valid on the
Monday of the given ISO week, in CZK per litre.
"""
import pandas as pd
from pathlib import Path

CSU_PETROL_FILE = Path(__file__).parent / "avg_petrol_prices.xlsx"
CSU_PRICE_INDICATOR = "6621T"  # average price CZK/litre (6621TI is an index, skipped)
CSU_NATURAL_95 = 722201        # CENPHM code 0722201, Excel drops the leading zero


def load_csu_petrol_prices(path: Path = CSU_PETROL_FILE) -> pd.Series:
   """Natural 95 prices indexed by ISO week key ('2026-W01'). Empty if the file is missing."""
   if not path.exists():
      print(f"CSU petrol price file '{path.name}' not found, skipping")
      return pd.Series(dtype=float)

   csu = pd.read_excel(path, engine="openpyxl")
   csu = csu[
      (csu["IndicatorType"].astype(str).str.strip() == CSU_PRICE_INDICATOR)
      & (pd.to_numeric(csu["CENPHM"], errors="coerce") == CSU_NATURAL_95)
   ]
   prices = pd.to_numeric(csu["Hodnota"], errors="coerce")
   return prices.set_axis(csu["CASTPHM"].astype(str).str.strip()).dropna()


def csu_price_for_dates(dates: pd.Series) -> pd.Series:
   """CSU weekly price for each date (NaN where the week isn't in the file)."""
   iso = dates.dt.isocalendar()
   week_key = iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)
   return week_key.map(load_csu_petrol_prices()).astype(float)
