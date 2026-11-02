from __future__ import annotations

from functools import reduce

import pandas as pd


def merge_weather(station_frames: list[pd.DataFrame]) -> pd.DataFrame:
    if not station_frames:
        raise ValueError("At least one station frame is required")
    out = reduce(lambda left, right: left.merge(right, on="datetime_utc", how="outer", validate="one_to_one"), station_frames)
    return out.sort_values("datetime_utc").reset_index(drop=True)


def merge_demand_weather(demand: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    out = demand.merge(weather, on="datetime_utc", how="left", validate="one_to_one")
    if out["datetime_utc"].duplicated().any():
        raise AssertionError("Merge unexpectedly duplicated timestamps")
    return out.sort_values("datetime_utc").reset_index(drop=True)
