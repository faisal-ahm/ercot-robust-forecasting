from __future__ import annotations

import pandas as pd

CALENDAR_FEATURES = ["target_hour", "target_weekday", "target_month"]
CALENDAR_CATEGORIES = [list(range(24)), list(range(7)), list(range(1, 13))]


def calendar_features(timestamps: pd.Series) -> pd.DataFrame:
    local = pd.to_datetime(timestamps, utc=True).dt.tz_convert("America/Chicago")
    out = pd.DataFrame(index=timestamps.index)
    out["target_hour"] = local.dt.hour
    out["target_weekday"] = local.dt.day_of_week
    out["target_month"] = local.dt.month
    out["is_weekend"] = local.dt.day_of_week >= 5
    out["season"] = local.dt.month.map({12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"})
    out["local_date"] = local.dt.strftime("%Y-%m-%d")
    return out
