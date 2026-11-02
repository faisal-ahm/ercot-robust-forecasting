from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def basic_demand_summary(df: pd.DataFrame) -> pd.DataFrame:
    x = df.copy()
    x["datetime_utc"] = pd.to_datetime(x["datetime_utc"], utc=True)
    x["year"] = x["datetime_utc"].dt.year
    return x.groupby("year")["demand_mwh"].agg(["count", "mean", "std", "min", "max"])


def autocorrelation_table(df: pd.DataFrame, lags=(1, 2, 24, 48, 168)) -> pd.DataFrame:
    s = pd.to_numeric(df["demand_mwh"], errors="coerce")
    return pd.DataFrame({"lag_hours": list(lags), "autocorrelation": [s.corr(s.shift(k)) for k in lags]})


def save_demand_timeseries(df: pd.DataFrame, path: str | Path, *, title: str = "ERCOT hourly demand") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(pd.to_datetime(df["datetime_utc"], utc=True), df["demand_mwh"], linewidth=0.8)
    ax.set_title(title)
    ax.set_xlabel("UTC time")
    ax.set_ylabel("Demand (MWh for hour)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
