from __future__ import annotations

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import ParameterGrid
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from ercot_robust.features.calendar import CALENDAR_FEATURES, CALENDAR_CATEGORIES

MODEL_NAMES = ["ridge", "random_forest", "hist_gradient_boosting"]


def parameter_candidates(settings: dict) -> list[dict]:
    return [dict(settings["fixed"], **p) for p in ParameterGrid(settings["grid"])]


def encoded_feature_count(columns: list[str]) -> int:
    return sum(len(CALENDAR_CATEGORIES[CALENDAR_FEATURES.index(c)]) if c in CALENDAR_FEATURES else 1 for c in columns)


def make_model(name: str, columns: list[str], params: dict, *, seed=42, workers=4) -> Pipeline:
    numerical = [c for c in columns if c not in CALENDAR_FEATURES]
    categorical = [c for c in CALENDAR_FEATURES if c in columns]
    transforms = []
    if numerical:
        transforms.append(("numerical", StandardScaler() if name == "ridge" else "passthrough", numerical))
    if categorical:
        categories = [CALENDAR_CATEGORIES[CALENDAR_FEATURES.index(c)] for c in categorical]
        transforms.append(("calendar", OneHotEncoder(categories=categories, handle_unknown="ignore", sparse_output=False, dtype=np.float64), categorical))
    preprocessor = ColumnTransformer(transforms, remainder="drop", sparse_threshold=0)
    if name == "ridge":
        estimator = Ridge(solver="cholesky", **params)
    elif name == "random_forest":
        estimator = RandomForestRegressor(random_state=seed, n_jobs=max(1, min(4, workers)), **params)
    elif name == "hist_gradient_boosting":
        if params.get("early_stopping", False) is not False:
            raise ValueError("Random internal early-stopping validation is disabled")
        estimator = HistGradientBoostingRegressor(random_state=seed, **dict(params, early_stopping=False))
    else:
        raise ValueError(f"Unknown model: {name}")
    return Pipeline([("preprocess", preprocessor), ("model", estimator)])


def parameter_complexity(name: str, params: dict) -> tuple:
    if name == "ridge":
        return (-float(params["alpha"]),)
    if name == "random_forest":
        return (params["n_estimators"], params["max_depth"] or 1000000, -params["min_samples_leaf"])
    return (params["max_iter"] * (params["max_leaf_nodes"] or 1000000), params["max_iter"])
