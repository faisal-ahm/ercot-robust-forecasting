from __future__ import annotations

from dataclasses import dataclass
import pandas as pd


@dataclass(frozen=True)
class Fold:
    name: str
    start: pd.Timestamp
    end: pd.Timestamp


def validation_folds(settings: dict) -> list[Fold]:
    if "folds" in settings:
        folds = [Fold(r["name"], pd.Timestamp(r["start"]), pd.Timestamp(r["end"])) for r in settings["folds"]]
    else:
        folds = [Fold(f"V{i}", pd.Timestamp(f"{y}-01-01", tz="UTC"), pd.Timestamp(f"{y}-12-31T23:00Z")) for i, y in enumerate(settings["rolling_validation_years"], 1)]
    development_end = pd.Timestamp(settings["development_end"])
    holdout_start = pd.Timestamp(settings["locked_holdout_start"])
    holdout_end = pd.Timestamp(settings["locked_holdout_end"])
    if not folds or development_end >= holdout_start or holdout_start > holdout_end:
        raise ValueError("Invalid development/holdout boundaries")
    previous_end = None
    for fold in folds:
        if fold.start.tzinfo is None or fold.end.tzinfo is None or fold.start > fold.end or fold.end > development_end:
            raise ValueError("Invalid chronological validation fold")
        if previous_end is not None and fold.start <= previous_end:
            raise ValueError("Overlapping or unordered folds")
        previous_end = fold.end
    return folds


def split_fold(frame: pd.DataFrame, fold: Fold) -> tuple[pd.DataFrame, pd.DataFrame]:
    train = frame.loc[frame.eligible_clean & (frame.target_time < fold.start)].copy()
    valid = frame.loc[frame.eligible_clean & frame.target_time.between(fold.start, fold.end)].copy()
    if train.empty or valid.empty or train.target_time.max() > valid.origin_time.min():
        raise ValueError(f"Invalid or empty chronological split: {fold.name}")
    return train, valid


def split_holdout(frame: pd.DataFrame, settings: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    validation_folds(settings)
    train = frame.loc[frame.eligible_clean & (frame.target_time <= pd.Timestamp(settings["development_end"]))].copy()
    test = frame.loc[frame.eligible_clean & frame.target_time.between(pd.Timestamp(settings["locked_holdout_start"]), pd.Timestamp(settings["locked_holdout_end"]))].copy()
    if train.empty or test.empty or train.target_time.max() > test.origin_time.min():
        raise ValueError("Invalid or empty holdout")
    return train, test
