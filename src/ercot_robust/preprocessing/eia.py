from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

REQUIRED_SOURCE_COLUMNS = {"period", "respondent", "type", "value"}


def load_jsonl(path: str | Path) -> pd.DataFrame:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return pd.DataFrame(rows)


def normalize_eia_demand(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize raw EIA ERCO demand rows without imputing or deleting gaps."""
    missing = REQUIRED_SOURCE_COLUMNS.difference(df.columns)
    if missing:
        raise ValueError(f"Missing required EIA columns: {sorted(missing)}")
    x = df.copy()
    x = x[(x["respondent"] == "ERCO") & (x["type"] == "D")].copy()
    x["datetime_utc"] = pd.to_datetime(x["period"], utc=True, errors="raise")
    x["demand_mwh"] = pd.to_numeric(x["value"], errors="coerce")
    x = x.sort_values("datetime_utc", kind="stable")
    # Exact duplicate timestamp/value rows are harmless duplicates; conflicting
    # duplicates are retained for an explicit QA failure rather than guessed away.
    x = x.drop_duplicates(subset=["datetime_utc", "demand_mwh"], keep="last")
    return x[["datetime_utc", "demand_mwh"]].reset_index(drop=True)


def complete_hourly_grid(df: pd.DataFrame) -> pd.DataFrame:
    """Insert missing UTC hours without filling missing demand values."""
    if df.empty:
        return df.copy()
    start = df["datetime_utc"].min()
    end = df["datetime_utc"].max()
    grid = pd.DataFrame({
        "datetime_utc": pd.date_range(start, end, freq="h", tz="UTC")
    })
    return grid.merge(df, on="datetime_utc", how="left", validate="one_to_one")


def assert_unique_hourly_index(df: pd.DataFrame) -> None:
    if df["datetime_utc"].duplicated().any():
        dup = df.loc[df["datetime_utc"].duplicated(False), "datetime_utc"].astype(str).tolist()[:5]
        raise ValueError(f"Conflicting duplicate EIA timestamps: {dup}")
    if not df["datetime_utc"].is_monotonic_increasing:
        raise ValueError("EIA timestamps are not sorted")
