"""Daily mean temperature from the Open-Meteo historical archive.

No print() here: this module is used by the stdio MCP server, where anything
written to stdout corrupts the protocol stream.
"""

import math
from datetime import date, timedelta

import openmeteo_requests

# Setup the Open-Meteo API client
openmeteo = openmeteo_requests.Client()

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
LATITUDE = 49.1952   # Brno
LONGITUDE = 16.608
TIMEZONE = "Europe/Prague"


def get_weather(start_date: str, end_date: str) -> list[dict]:
	"""Return [{"date": "YYYY-MM-DD", "temperature_c": float | None}, ...] for each day
	in [start_date, end_date] (inclusive). Days without data have temperature_c None."""
	params = {
		"latitude": LATITUDE,
		"longitude": LONGITUDE,
		"start_date": start_date,
		"end_date": end_date,
		"daily": "temperature_2m_mean",
		"timezone": TIMEZONE,
	}
	response = openmeteo.weather_api(ARCHIVE_URL, params=params)[0]

	# Daily values come back as one array, one value per day starting at start_date.
	values = response.Daily().Variables(0).ValuesAsNumpy()
	first_day = date.fromisoformat(start_date)
	return [
		{
			"date": (first_day + timedelta(days=i)).isoformat(),
			"temperature_c": None if math.isnan(v) else round(float(v), 1),
		}
		for i, v in enumerate(values)
	]


if __name__ == "__main__":
	for row in get_weather(start_date="2026-10-01", end_date="2026-10-07"):
		print(row)
