from __future__ import annotations

import numpy as np
import pandas as pd


def missing_runs(mask: pd.Series) -> pd.DataFrame:
    """Return start/end/length for contiguous True runs."""
    mask = mask.fillna(False).astype(bool).reset_index(drop=True)
    if not mask.any():
        return pd.DataFrame(columns=["start_pos", "end_pos", "length"])
    group = mask.ne(mask.shift(fill_value=False)).cumsum()
    rows = []
    for _, idx in mask[mask].groupby(group[mask]).groups.items():
        pos = list(idx)
        rows.append({"start_pos": pos[0], "end_pos": pos[-1], "length": len(pos)})
    return pd.DataFrame(rows)


def coverage_report(df: pd.DataFrame, *, ts_col: str = "datetime_utc", value_col: str) -> dict:
    x = df.sort_values(ts_col)
    ts = pd.to_datetime(x[ts_col], utc=True)
    if len(x) == 0:
        return {"rows": 0}
    full = pd.date_range(ts.min(), ts.max(), freq="h", tz="UTC")
    unique = ts.nunique()
    return {
        "rows": int(len(x)),
        "unique_timestamps": int(unique),
        "first_timestamp": ts.min().isoformat(),
        "last_timestamp": ts.max().isoformat(),
        "expected_hours_between_endpoints": int(len(full)),
        "missing_timestamp_hours": int(len(full) - unique),
        "duplicate_timestamp_rows": int(ts.duplicated().sum()),
        "missing_value_rows": int(pd.to_numeric(x[value_col], errors="coerce").isna().sum()),
    }


def demand_anomaly_flags(df: pd.DataFrame, value_col: str = "demand_mwh") -> pd.DataFrame:
    x = df.copy()
    v = pd.to_numeric(x[value_col], errors="coerce")
    x["is_nonpositive"] = v <= 0
    x["delta_1h"] = v.diff()
    abs_delta = x["delta_1h"].abs()
    # Robust descriptive flag, not automatic deletion.
    med = abs_delta.median(skipna=True)
    mad = (abs_delta - med).abs().median(skipna=True)
    threshold = med + 10 * mad if np.isfinite(mad) else np.inf
    x["is_large_jump_robust"] = abs_delta > threshold
    return x


def variable_missingness(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    rows = []
    n = len(df)
    for c in columns:
        missing = df[c].isna()
        runs = missing_runs(missing)
        rows.append({
            "variable": c,
            "rows": n,
            "missing": int(missing.sum()),
            "missing_pct": float(missing.mean() * 100) if n else np.nan,
            "longest_missing_run": int(runs["length"].max()) if not runs.empty else 0,
            "number_missing_runs": int(len(runs)),
        })
    return pd.DataFrame(rows)
