from __future__ import annotations

import numpy as np
import pandas as pd


def regression_metrics(y_true, y_pred) -> dict:
    y, pred = np.asarray(y_true, dtype=float), np.asarray(y_pred, dtype=float)
    if y.shape != pred.shape or y.ndim != 1:
        raise ValueError("Targets and predictions must be matched one-dimensional arrays")
    if not np.isfinite(y).all() or not np.isfinite(pred).all():
        raise ValueError("Nonfinite targets or predictions may not be silently removed")
    if not len(y):
        return dict(n=0, mae=np.nan, rmse=np.nan, mape_pct=np.nan, mean_signed_error=np.nan, p95_absolute_error=np.nan)
    e = pred - y
    return dict(n=len(y), mae=float(np.abs(e).mean()), rmse=float(np.sqrt((e ** 2).mean())),
                mape_pct=float((np.abs(e) / y).mean() * 100) if (y > 0).all() else np.nan,
                mean_signed_error=float(e.mean()), p95_absolute_error=float(np.quantile(np.abs(e), .95)))


def daily_peak_metrics(timestamps, y_true, y_pred) -> dict:
    x = pd.DataFrame({"time": pd.to_datetime(timestamps, utc=True), "actual": np.asarray(y_true), "prediction": np.asarray(y_pred)})
    if x.time.duplicated().any():
        raise ValueError("Daily peak timestamps must be unique")
    x["date"] = x.time.dt.tz_convert("America/Chicago").dt.strftime("%Y-%m-%d")
    errors = []
    for date, g in x.groupby("date"):
        start = pd.Timestamp(date, tz="America/Chicago")
        expected = pd.date_range(start, start + pd.DateOffset(days=1), freq="h", inclusive="left").tz_convert("UTC")
        actual = pd.DatetimeIndex(g.time.sort_values())
        if len(actual) == len(expected) and np.array_equal(actual.as_unit("ns").asi8, expected.as_unit("ns").asi8):
            errors.append(float(g.prediction.max() - g.actual.max()))
    return dict(complete_local_days=len(errors), daily_peak_mae=float(np.abs(errors).mean()) if errors else np.nan,
                daily_peak_bias=float(np.mean(errors)) if errors else np.nan)


def forecast_metrics(frame: pd.DataFrame, prediction, *, high_threshold: float) -> dict:
    pred = np.asarray(prediction)
    result = regression_metrics(frame.y_true, pred)
    high = frame.y_true.to_numpy() >= high_threshold
    peak = regression_metrics(frame.y_true.to_numpy()[high], pred[high])
    result.update(high_demand_n=peak["n"], high_demand_mae=peak["mae"], high_demand_bias=peak["mean_signed_error"])
    result.update(daily_peak_metrics(frame.target_time, frame.y_true, pred))
    return result


def add_baseline_improvements(scores: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    out = scores.copy()
    for name in ["persistence", "seasonal_naive_daily", "seasonal_naive_weekly"]:
        baseline = scores.loc[scores.model.eq(name), keys + ["mae"]]
        if baseline.duplicated(keys).any():
            raise ValueError("Multiple baseline scores for a comparison population")
        out = out.merge(baseline.rename(columns={"mae": "_base"}), on=keys, how="left", validate="many_to_one")
        out[f"improvement_vs_{name}_pct"] = np.where(out._base > 0, 100 * (1 - out.mae / out._base), np.nan)
        out = out.drop(columns="_base")
    return out
