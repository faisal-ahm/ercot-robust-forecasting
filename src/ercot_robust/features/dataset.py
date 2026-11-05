from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
from ercot_robust.features.calendar import CALENDAR_FEATURES, calendar_features
from ercot_robust.features.demand import demand_features
from ercot_robust.features.weather import SOURCE_WEATHER_COLUMNS, TEMPERATURE_FEATURES, EXTRA_WEATHER_FEATURES, NONLINEAR_FEATURES, weather_features
from ercot_robust.utils.manifest import sha256_file


def assert_hourly_frame(frame: pd.DataFrame) -> None:
    if frame.empty or "datetime_utc" not in frame:
        raise ValueError("A nonempty timestamped dataset is required")
    ts = frame.datetime_utc
    if not isinstance(ts.dtype, pd.DatetimeTZDtype) or str(ts.dt.tz) != "UTC":
        raise ValueError("datetime_utc must be timezone-aware UTC")
    if ts.isna().any() or ts.duplicated().any() or not ts.is_monotonic_increasing:
        raise ValueError("UTC timestamps must be nonmissing, unique, and ordered")
    if (ts != ts.dt.floor("h")).any() or not ts.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
        raise ValueError("An uncompressed complete hourly grid is required")


def load_frozen(root: Path, settings: dict) -> pd.DataFrame:
    path = root / settings["path"]
    if not path.is_file():
        raise FileNotFoundError(f"Missing frozen input: {settings['path']}")
    if sha256_file(path) != settings["sha256"]:
        raise ValueError("Frozen input checksum mismatch; refusing replacement or rebuild")
    frame = pd.read_parquet(path)
    assert_hourly_frame(frame)
    if set(frame) != {"datetime_utc", "datetime_local", "demand_mwh", *SOURCE_WEATHER_COLUMNS}:
        raise ValueError("Frozen input schema mismatch")
    actual = {"rows": len(frame), "columns": len(frame.columns), "missing_demand": int(frame.demand_mwh.isna().sum())}
    if any(actual[k] != settings[k] for k in actual):
        raise ValueError("Frozen input structural invariant mismatch")
    if frame.datetime_utc.iloc[0] != pd.Timestamp(settings["start"]) or frame.datetime_utc.iloc[-1] != pd.Timestamp(settings["end"]):
        raise ValueError("Frozen input coverage mismatch")
    y = frame.demand_mwh.dropna()
    if not np.isfinite(y).all() or (y <= 0).any():
        raise ValueError("Observed demand must be finite and positive")
    return frame


def feature_sets(settings: dict) -> dict[str, list[str]]:
    lags = [f"demand_lag_{k}" for k in settings["demand_lags"]]
    rolling = [f"demand_{stat}_{w}" for w in settings["rolling_windows"] for stat in ("mean", "std")]
    history = lags + rolling + ["demand_change_1h"]
    calendar = history + CALENDAR_FEATURES
    core = calendar + TEMPERATURE_FEATURES + NONLINEAR_FEATURES
    return {"A": history, "B": calendar, "C": core, "D": core + EXTRA_WEATHER_FEATURES,
            "E": [c for c in core if c not in rolling],
            "F": calendar + ["mean_temperature_c"] + NONLINEAR_FEATURES,
            "G": calendar + TEMPERATURE_FEATURES}


def build_supervised(frame: pd.DataFrame, settings: dict) -> pd.DataFrame:
    assert_hourly_frame(frame)
    x = frame.reset_index(drop=True)
    demand = demand_features(x.demand_mwh, settings["demand_lags"], settings["rolling_windows"])
    weather = weather_features(x, bucket_lag=settings["weather_bucket_lag"], hinge_c=settings["temperature_hinge_c"])
    out = pd.DataFrame({"target_time": x.datetime_utc, "origin_time": x.datetime_utc - pd.Timedelta(hours=1), "y_true": x.demand_mwh})
    out = pd.concat([out, demand, calendar_features(x.datetime_utc), weather], axis=1)
    out["weather_bucket_time"] = out.target_time - pd.Timedelta(hours=2)
    warmup = max(*settings["demand_lags"], *settings["rolling_windows"], 2)
    out["excluded_warmup"] = np.arange(len(out)) < warmup
    out["excluded_target"] = ~np.isfinite(out.y_true)
    out["excluded_demand_history"] = ~np.isfinite(demand).all(axis=1)
    out["excluded_weather"] = ~np.isfinite(out[[f"{c}_available" for c in SOURCE_WEATHER_COLUMNS]]).all(axis=1)
    out["eligible_clean"] = ~out[[c for c in out if c.startswith("excluded_")]].any(axis=1)
    columns = list(dict.fromkeys(c for group in feature_sets(settings).values() for c in group))
    if not np.isfinite(out.loc[out.eligible_clean, columns]).all().all():
        raise AssertionError("Clean cohort contains invalid predictors")
    return out


def model_matrix(frame: pd.DataFrame, columns: list[str], settings: dict) -> pd.DataFrame:
    allowed = {c for group in feature_sets(settings).values() for c in group}
    if not columns or len(columns) != len(set(columns)) or not set(columns).issubset(allowed):
        raise ValueError("Predictors must be a unique subset of the feature allowlist")
    x = frame[columns].copy()
    if not np.isfinite(x).all().all():
        raise ValueError("Model inputs must be complete and finite")
    return x


def cohort_summary(frame: pd.DataFrame) -> pd.DataFrame:
    groups = [("all", "all", frame)]
    groups += [("year", str(k), g) for k, g in frame.groupby(frame.target_time.dt.year)]
    groups += [("season", k, g) for k, g in frame.groupby("season")]
    rows = []
    for grouping, period, g in groups:
        row = {"grouping": grouping, "period": period, "grid_rows": len(g), "eligible_rows": int(g.eligible_clean.sum()), "excluded_union": int((~g.eligible_clean).sum()), "coverage_pct": float(g.eligible_clean.mean() * 100)}
        row.update({c: int(g[c].sum()) for c in frame if c.startswith("excluded_")})
        rows.append(row)
    return pd.DataFrame(rows)
