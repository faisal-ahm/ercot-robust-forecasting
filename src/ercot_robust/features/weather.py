from __future__ import annotations

import pandas as pd
from ercot_robust.acquisition.noaa import STATIONS

WEATHER_SUFFIXES = ["temp_c", "dewpoint_c", "relative_humidity_pct", "wind_speed_ms"]
SOURCE_WEATHER_COLUMNS = [f"{s}_{v}" for s in STATIONS for v in WEATHER_SUFFIXES]
TEMPERATURE_FEATURES = [f"{s}_temp_c_available" for s in STATIONS]
EXTRA_WEATHER_FEATURES = [f"{s}_{v}_available" for s in STATIONS for v in WEATHER_SUFFIXES[1:]]
NONLINEAR_FEATURES = ["heating_degree_c", "cooling_degree_c"]


def weather_features(frame: pd.DataFrame, *, bucket_lag=2, hinge_c=18.0) -> pd.DataFrame:
    """Bucket b contains reports in [b,b+1h); at origin t use bucket t-1h."""
    if bucket_lag != 2:
        raise ValueError("The completed-bucket contract requires weather_bucket_lag=2")
    missing = set(SOURCE_WEATHER_COLUMNS).difference(frame.columns)
    if missing:
        raise ValueError(f"Missing weather columns: {sorted(missing)}")
    out = frame[SOURCE_WEATHER_COLUMNS].shift(bucket_lag).copy()
    out.columns = [f"{c}_available" for c in out]
    out["mean_temperature_c"] = out[TEMPERATURE_FEATURES].mean(axis=1, skipna=False)
    out["heating_degree_c"] = (hinge_c - out.mean_temperature_c).clip(lower=0)
    out["cooling_degree_c"] = (out.mean_temperature_c - hinge_c).clip(lower=0)
    return out
