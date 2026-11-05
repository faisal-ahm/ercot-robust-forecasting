from __future__ import annotations

import pandas as pd


def demand_features(values: pd.Series, lags=(1, 2, 3, 24, 48, 168), windows=(24, 168)) -> pd.DataFrame:
    """Features at target time tau use demand no later than tau-1 hour."""
    if not lags or any(k < 1 for k in (*lags, *windows)):
        raise ValueError("Lags and windows must be positive")
    y = pd.to_numeric(values, errors="raise")
    out = pd.DataFrame(index=y.index)
    for lag in lags:
        out[f"demand_lag_{lag}"] = y.shift(lag)
    for window in windows:
        rolling = y.shift(1).rolling(window, min_periods=window)
        out[f"demand_mean_{window}"] = rolling.mean()
        out[f"demand_std_{window}"] = rolling.std(ddof=0)
    out["demand_change_1h"] = y.shift(1) - y.shift(2)
    return out
