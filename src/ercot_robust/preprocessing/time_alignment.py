from __future__ import annotations

import pandas as pd


def add_central_local_time(df: pd.DataFrame, utc_col: str = "datetime_utc") -> pd.DataFrame:
    x = df.copy()
    s = pd.to_datetime(x[utc_col], utc=True, errors="raise")
    x["datetime_local"] = s.dt.tz_convert("America/Chicago")
    return x


def complete_hourly_grid(start, end) -> pd.DataFrame:
    idx = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="h", tz="UTC")
    return pd.DataFrame({"datetime_utc": idx})


def expected_hours(start, end) -> int:
    return len(pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="h", tz="UTC"))
