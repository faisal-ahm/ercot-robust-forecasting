import numpy as np
import pandas as pd

BASELINE_LAGS = {"persistence": 1, "seasonal_naive_daily": 24, "seasonal_naive_weekly": 168}


def predict_baseline(frame: pd.DataFrame, name: str) -> np.ndarray:
    if name not in BASELINE_LAGS:
        raise ValueError(f"Unknown baseline: {name}")
    return frame[f"demand_lag_{BASELINE_LAGS[name]}"].to_numpy(dtype=float, copy=True)
