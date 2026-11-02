from __future__ import annotations

import time
from pathlib import Path

import requests

NOAA_BASE = "https://www.ncei.noaa.gov/oa/local-climatological-data/v2/access"
STATIONS = {
    "dfw": "USW00003927",
    "houston": "USW00012960",
    "austin": "USW00013958",
    "san_antonio": "USW00012921",
}


def station_year_url(station_id: str, year: int) -> str:
    """Return the LCDv2 station-year URL documented by NCEI."""
    return f"{NOAA_BASE}/{year}/LCD_{station_id}_{year}.csv"


def download_station_year(station_id: str, year: int, destination: str | Path, *, session: requests.Session | None = None, retries: int = 4, timeout: int = 60) -> Path:
    """Download one immutable LCDv2 station-year CSV.

    Runtime callers should preserve this file unchanged. Parsing belongs in
    preprocessing. NOAA documents LCDv2 station-year CSVs in SI/metric units.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    sess = session or requests.Session()
    url = station_year_url(station_id, year)
    delay = 1.0
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            r = sess.get(url, timeout=timeout)
            r.raise_for_status()
            text = r.text
            if "STATION" not in text[:1000] or "DATE" not in text[:1000]:
                raise ValueError("Downloaded content does not look like an LCDv2 CSV")
            tmp = destination.with_suffix(destination.suffix + ".part")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(destination)
            return destination
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt == retries - 1:
                break
            time.sleep(delay)
            delay *= 2
    raise RuntimeError(f"NOAA download failed: {station_id} {year}") from last_error
