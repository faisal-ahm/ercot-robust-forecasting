from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

WEATHER_FIELDS = {
    "HourlyDryBulbTemperature": "temp_c",
    "HourlyDewPointTemperature": "dewpoint_c",
    "HourlyRelativeHumidity": "relative_humidity_pct",
    "HourlyWindSpeed": "wind_speed_ms",
}

_NUMERIC_PREFIX = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))")


def parse_numeric(value):
    """Parse NOAA numeric cells while preserving invalid/blank values as NaN.

    LCD data can carry non-numeric qualifiers. We parse a leading numeric value
    only and do not coerce trace precipitation because precipitation is not a
    Month-1 modeling variable.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    s = str(value).strip()
    if not s:
        return np.nan
    m = _NUMERIC_PREFIX.match(s)
    return float(m.group(1)) if m else np.nan


def load_station_csv(path: str | Path, *, station_key: str) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str)
    required = {"STATION", "DATE"}
    if not required.issubset(raw.columns):
        raise ValueError(f"NOAA file lacks columns {sorted(required.difference(raw.columns))}")
    x = raw.copy()
    # GHCNh, which underlies LCDv2 hourly rows, indexes observations in UTC.
    # Do NOT localize these timestamps to America/Chicago first.
    x["datetime_utc"] = pd.to_datetime(x["DATE"], utc=True, errors="raise")
    out = x[["datetime_utc"]].copy()
    for source, canonical in WEATHER_FIELDS.items():
        if source in x.columns:
            out[f"{station_key}_{canonical}"] = x[source].map(parse_numeric)
    out["station_id"] = x["STATION"].astype(str)
    return out.sort_values("datetime_utc", kind="stable").reset_index(drop=True)


def aggregate_station_to_hour(df: pd.DataFrame, *, station_key: str) -> pd.DataFrame:
    """Aggregate multiple within-hour reports to one UTC row using last valid report.

    This is a deterministic Month-1 rule. The unaggregated station file is kept
    separately so this decision remains auditable.
    """
    x = df.copy()
    x["hour_utc"] = x["datetime_utc"].dt.floor("h")
    value_cols = [c for c in x.columns if c.startswith(f"{station_key}_")]
    grouped = x.groupby("hour_utc", sort=True)[value_cols].last().reset_index()
    return grouped.rename(columns={"hour_utc": "datetime_utc"})
