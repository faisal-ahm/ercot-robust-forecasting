"""Chronological selection, frozen evaluation, and reproducibility of Month 2."""
from __future__ import annotations

from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import hashlib
import json
import platform
import time

import joblib
import numpy as np
import pandas as pd
import yaml
from threadpoolctl import threadpool_limits

from ercot_robust.features.dataset import build_supervised, cohort_summary, feature_sets, load_frozen, model_matrix
from ercot_robust.modeling.baselines import BASELINE_LAGS, predict_baseline
from ercot_robust.modeling.metrics import add_baseline_improvements, daily_peak_metrics, forecast_metrics, regression_metrics
from ercot_robust.modeling.models import MODEL_NAMES, encoded_feature_count, make_model, parameter_candidates, parameter_complexity
from ercot_robust.modeling.validation import split_fold, split_holdout, validation_folds
from ercot_robust.utils.manifest import sha256_file


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_json(value):
    if isinstance(value, dict):
        return {str(k): clean_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_json(v) for v in value]
    if isinstance(value, np.generic):
        return clean_json(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean_json(value), indent=2, sort_keys=True, allow_nan=False) + "\n")


def digest_object(value) -> str:
    return hashlib.sha256(json.dumps(clean_json(value), sort_keys=True).encode()).hexdigest()


def runtime_versions() -> dict:
    return {"python": platform.python_version(), **{p: version(p) for p in ["numpy", "pandas", "scipy", "scikit-learn", "pyarrow", "joblib", "threadpoolctl"]}}


def science_fingerprint(root: Path) -> str:
    paths = sorted(p for directory in ["features", "modeling"] for p in (root / "src/ercot_robust" / directory).glob("*.py"))
    return digest_object({p.relative_to(root).as_posix(): sha256_file(p) for p in paths})


def read_config(root: Path, path: str) -> dict:
    config = yaml.safe_load((root / path).read_text())
    base = yaml.safe_load((root / config["base_config"]).read_text())
    if base["project"]["forecast_horizon_hours"] != 1:
        raise ValueError("Month 2 requires a one-hour forecast horizon")
    config["validation"] = base["validation"]
    config["base_config_sha256"] = sha256_file(root / config["base_config"])
    if not {1, 2, 24, 168}.issubset(config["features"]["demand_lags"]):
        raise ValueError("Required history and baseline lags are missing")
    validation_folds(config["validation"])
    return config


def training_thresholds(train: pd.DataFrame, settings: dict) -> dict:
    low, high = settings["temperature_quantiles"]
    return {"high_demand_threshold": float(train.y_true.quantile(settings["high_demand_quantile"])),
            "cold_threshold": float(train.mean_temperature_c.quantile(low)),
            "hot_threshold": float(train.mean_temperature_c.quantile(high))}


def prediction_frame(frame, prediction, model, group, fold, phase, thresholds):
    out = frame[["target_time", "origin_time", "y_true"]].copy()
    out["y_pred"] = prediction
    out["model"], out["feature_set"], out["fold"], out["phase"] = model, group, fold, phase
    for key, value in thresholds.items():
        out[key] = value
    return out


def validate_matched_predictions(predictions: pd.DataFrame) -> None:
    reference = None
    for name, g in predictions.groupby("model"):
        if g.target_time.duplicated().any() or not np.isfinite(g[["y_true", "y_pred"]]).all().all():
            raise ValueError(f"Invalid predictions: {name}")
        if not (g.target_time - g.origin_time).eq(pd.Timedelta(hours=1)).all():
            raise ValueError("Forecast horizon is not one hour")
        current = g.sort_values("target_time")[["target_time", "origin_time", "y_true"]].reset_index(drop=True)
        if reference is not None and not current.equals(reference):
            raise ValueError("Models must share identical evaluation timestamps and targets")
        reference = current
    if reference is None or reference.empty:
        raise ValueError("Empty prediction population")


def summarize_predictions(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (phase, model), g in predictions.groupby(["phase", "model"]):
        populations = [(str(year), part) for year, part in g.groupby(g.target_time.dt.year)] + [("pooled", g)]
        for period, part in populations:
            row = {"phase": phase, "model": model, "period": period, "feature_set": part.feature_set.iloc[0]}
            row.update(regression_metrics(part.y_true, part.y_pred))
            high = part.y_true >= part.high_demand_threshold
            high_scores = regression_metrics(part.loc[high, "y_true"], part.loc[high, "y_pred"])
            row.update(high_demand_n=high_scores["n"], high_demand_mae=high_scores["mae"], high_demand_bias=high_scores["mean_signed_error"])
            row.update(daily_peak_metrics(part.target_time, part.y_true, part.y_pred))
            rows.append(row)
    return add_baseline_improvements(pd.DataFrame(rows), ["phase", "period"])


class Benchmark:
    def __init__(self, root: Path, config_path="configs/month2.yaml", output=None):
        self.root = Path(root).resolve()
        self.config = read_config(self.root, config_path)
        self.output = self.root / (output or self.config["benchmark"]["output"])
        self.output.mkdir(parents=True, exist_ok=True)
        self.groups = feature_sets(self.config["features"])
        self.folds = validation_folds(self.config["validation"])
        self.code_hash = science_fingerprint(self.root)
        self.config_hash = digest_object(self.config)
        self.context_hash = digest_object([self.code_hash, self.config_hash, runtime_versions()])
        self.cache = self.root / ".cache/month2" / self.context_hash
        self._frame = None

    @property
    def frame(self):
        if self._frame is None:
            self._frame = build_supervised(load_frozen(self.root, self.config["dataset"]), self.config["features"])
        return self._frame

    def cohort_hash(self):
        timestamps = self.frame.loc[self.frame.eligible_clean, "target_time"].astype(str).tolist()
        return digest_object(timestamps)

    def prepare(self):
        path = self.root / self.config["benchmark"]["processed"]
        path.parent.mkdir(parents=True, exist_ok=True)
        self.frame.to_parquet(path, index=False)
        cohort_summary(self.frame).to_csv(self.output / "cohort_summary.csv", index=False)
        print(f"Clean cohort: {self.frame.eligible_clean.sum():,}/{len(self.frame):,} hours", flush=True)

    def _fit(self, model, group, params, train, test):
        columns = self.groups[group]
        pipeline = make_model(model, columns, params, seed=self.config["benchmark"]["seed"], workers=self.config["benchmark"]["workers"])
        x_train = model_matrix(train, columns, self.config["features"])
        x_test = model_matrix(test, columns, self.config["features"])
        with threadpool_limits(limits=1, user_api="blas"), threadpool_limits(limits=min(4, self.config["benchmark"]["workers"]), user_api="openmp"):
            start = time.perf_counter()
            pipeline.fit(x_train, train.y_true)
            fit_seconds = time.perf_counter() - start
            start = time.perf_counter()
            prediction = pipeline.predict(x_test)
            predict_seconds = time.perf_counter() - start
            train_mae = regression_metrics(train.y_true, pipeline.predict(x_train))["mae"]
        return pipeline, prediction, dict(fit_seconds=fit_seconds, predict_seconds=predict_seconds, train_mae=train_mae, train_n=len(train), encoded_features=encoded_feature_count(columns))

    def cv(self, model, group, params):
        trial = digest_object([model, group, params])[:16]
        scores, predictions = [], []
        for fold in self.folds:
            directory = self.cache / trial / fold.name
            score_path, pred_path = directory / "score.json", directory / "predictions.parquet"
            if score_path.exists() and pred_path.exists():
                score = json.loads(score_path.read_text())
                prediction = pd.read_parquet(pred_path)
            else:
                train, valid = split_fold(self.frame, fold)
                thresholds = training_thresholds(train, self.config["benchmark"])
                print(f"Fit {model} / {group} / {fold.name} / {params}", flush=True)
                _, values, costs = self._fit(model, group, params, train, valid)
                score = dict(trial=trial, model=model, feature_set=group, fold=fold.name, period=str(fold.start.year), parameters=json.dumps(params, sort_keys=True), context_sha256=self.context_hash)
                score.update(forecast_metrics(valid, values, high_threshold=thresholds["high_demand_threshold"]), **costs, **thresholds)
                prediction = prediction_frame(valid, values, model, group, fold.name, "validation", thresholds)
                directory.mkdir(parents=True, exist_ok=True)
                prediction.to_parquet(pred_path, index=False)
                write_json(score_path, score)
            scores.append(score)
            predictions.append(prediction)
        return pd.DataFrame(scores), pd.concat(predictions, ignore_index=True)

    def _choose(self, scores, model):
        options = []
        for (group, parameters), g in scores.loc[scores.model.eq(model)].groupby(["feature_set", "parameters"]):
            if set(g.fold) != {f.name for f in self.folds} or g.fold.duplicated().any():
                raise ValueError("Selection requires exactly one score from each validation fold")
            options.append(dict(feature_set=group, parameters=json.loads(parameters), validation_macro_mae=float(g.mae.mean()), encoded_features=encoded_feature_count(self.groups[group])))
        best = min(o["validation_macro_mae"] for o in options)
        near = [o for o in options if o["validation_macro_mae"] <= best * (1 + self.config["benchmark"]["selection_tolerance"])]
        return min(near, key=lambda o: (o["encoded_features"], parameter_complexity(model, o["parameters"]), o["validation_macro_mae"], o["feature_set"]))

    def validate(self):
        if (self.output / "benchmark_spec.json").exists():
            raise ValueError("Selection is frozen; use a new output directory for a new study")
        self.prepare()
        initial, comparison, chosen = [], [], {}
        for model in MODEL_NAMES:
            scores = [self.cv(model, "C", params)[0] for params in parameter_candidates(self.config["models"][model])]
            combined = pd.concat(scores, ignore_index=True)
            initial.append(combined)
            chosen[model] = self._choose(combined, model)
            for group in self.config["benchmark"]["family_sets"]:
                row, _ = self.cv(model, group, chosen[model]["parameters"])
                comparison.append(row.assign(comparison="family"))
        tree = min(["random_forest", "hist_gradient_boosting"], key=lambda m: chosen[m]["validation_macro_mae"])
        for model in ["ridge", tree]:
            for group in self.config["benchmark"]["ablation_sets"]:
                row, _ = self.cv(model, group, chosen[model]["parameters"])
                comparison.append(row.assign(comparison="ablation"))
        pd.concat(initial, ignore_index=True).assign(stage="initial_tuning").to_csv(self.output / "validation_scores.csv", index=False)
        pd.concat(comparison, ignore_index=True).to_csv(self.output / "feature_comparison.csv", index=False)

    def _baseline_predictions(self, holdout=False):
        parts = []
        splits = [("holdout", *split_holdout(self.frame, self.config["validation"]))] if holdout else [(fold.name, *split_fold(self.frame, fold)) for fold in self.folds]
        for fold, train, test in splits:
            thresholds = training_thresholds(train, self.config["benchmark"])
            for model in BASELINE_LAGS:
                parts.append(prediction_frame(test, predict_baseline(test, model), model, "baseline", fold, "holdout" if holdout else "validation", thresholds))
        return pd.concat(parts, ignore_index=True)

    def freeze(self):
        if (self.output / "benchmark_spec.json").exists():
            raise ValueError("Benchmark specification already exists")
        initial = pd.read_csv(self.output / "validation_scores.csv")
        comparison = pd.read_csv(self.output / "feature_comparison.csv")
        for table in [initial, comparison]:
            if set(table.context_sha256) != {self.context_hash}:
                raise ValueError("Selection artifacts do not match current code, configuration, or software")
        selected, tuning, predictions = {}, [], [self._baseline_predictions()]
        for model in MODEL_NAMES:
            group = self._choose(comparison, model)["feature_set"]
            scores = pd.concat([self.cv(model, group, p)[0] for p in parameter_candidates(self.config["models"][model])], ignore_index=True)
            selected[model] = self._choose(scores, model)
            selected[model]["columns"] = self.groups[group]
            if group != "C":
                tuning.append(scores.assign(stage="final_tuning"))
            _, prediction = self.cv(model, group, selected[model]["parameters"])
            predictions.append(prediction)
        pred = pd.concat(predictions, ignore_index=True)
        validate_matched_predictions(pred)
        pred.to_parquet(self.output / "predictions_validation.parquet", index=False)
        summary = summarize_predictions(pred).assign(stage="selected")
        pd.concat([initial, *tuning, summary], ignore_index=True).to_csv(self.output / "validation_scores.csv", index=False)
        best = min(s["validation_macro_mae"] for s in selected.values())
        near = [m for m in MODEL_NAMES if selected[m]["validation_macro_mae"] <= best * (1 + self.config["benchmark"]["selection_tolerance"])]
        order = ["ridge", "hist_gradient_boosting", "random_forest"]
        reference = min(near, key=lambda m: (selected[m]["encoded_features"], order.index(m)))
        spec = dict(author="Faisal Ahmad", supervisor="Professor Negin Fraidouni", frozen_at_utc=utc_now(), dataset=self.config["dataset"], config_sha256=self.config_hash, science_code_sha256=self.code_hash,
                    versions=runtime_versions(), context_sha256=self.context_hash, validation=self.config["validation"], features=self.config["features"], models=selected, reference_model=reference,
                    seed=self.config["benchmark"]["seed"], cohort_sha256=self.cohort_hash(), eligible_hours=int(self.frame.eligible_clean.sum()),
                    forecast="Target tau; origin tau-1h; demand through origin; completed NOAA bucket tau-2h; target calendar known in advance.",
                    availability_assumption="Archived observations are assumed available once their completed bucket ends. Publication/revision latency is not measured by these archives.",
                    cohort="Complete target and union of candidate features; no imputation; identical timestamps for all comparisons.",
                    selection="Mean annual validation MAE; within 1% prefer fewer encoded features, then simpler parameters. Between models prefer Ridge, HGB, RF after feature count.",
                    holdout="2023-2025 excluded from model selection; inspected previously during September EDA. Final fit through 2022, no holdout refit; observed past holdout demand supplies later one-step lags.",
                    development_artifacts={name: sha256_file(self.output / name) for name in ["validation_scores.csv", "feature_comparison.csv", "predictions_validation.parquet"]})
        write_json(self.output / "benchmark_spec.json", spec)
        print(f"Frozen reference: {reference}, feature set {selected[reference]['feature_set']}", flush=True)
        return spec

    def load_spec(self):
        spec = json.loads((self.output / "benchmark_spec.json").read_text())
        if spec["config_sha256"] != self.config_hash or spec["science_code_sha256"] != self.code_hash or spec["cohort_sha256"] != self.cohort_hash():
            raise ValueError("Frozen benchmark does not match current input, code, or configuration")
        for name, expected in spec["development_artifacts"].items():
            if sha256_file(self.output / name) != expected:
                raise ValueError(f"Frozen development artifact changed: {name}")
        return spec

    def holdout(self):
        spec = self.load_spec()
        train, test = split_holdout(self.frame, self.config["validation"])
        thresholds = training_thresholds(train, self.config["benchmark"])
        parts, costs = [self._baseline_predictions(holdout=True)], {}
        (self.output / "models").mkdir(exist_ok=True)
        for model, settings in spec["models"].items():
            print(f"Final fit: {model}, {settings['feature_set']}", flush=True)
            fitted, values, costs[model] = self._fit(model, settings["feature_set"], settings["parameters"], train, test)
            joblib.dump(fitted, self.output / "models" / f"{model}.joblib", compress=3)
            parts.append(prediction_frame(test, values, model, settings["feature_set"], "holdout", "holdout", thresholds))
        pred = pd.concat(parts, ignore_index=True)
        validate_matched_predictions(pred)
        pred.to_parquet(self.output / "predictions_holdout.parquet", index=False)
        scores = summarize_predictions(pred)
        for field in next(iter(costs.values())):
            scores[field] = scores.model.map({model: c[field] for model, c in costs.items()})
        scores.to_csv(self.output / "holdout_scores.csv", index=False)
        self.write_manifest(costs=costs)

    def write_manifest(self, costs=None, verification=None):
        spec = self.load_spec()
        path = self.output / "run_manifest.json"
        previous = json.loads(path.read_text()) if path.exists() else {}
        files = {p.relative_to(self.output).as_posix(): sha256_file(p) for p in sorted(self.output.rglob("*")) if p.is_file() and p != path}
        current_hash = sha256_file(self.root / self.config["dataset"]["path"])
        if current_hash != self.config["dataset"]["sha256"]:
            raise ValueError("Frozen input changed during execution")
        result = dict(author="Faisal Ahmad", completed_at_utc=utc_now(), input_sha256=current_hash, input_unchanged=True,
                      config_sha256=self.config_hash, science_code_sha256=self.code_hash, versions=runtime_versions(),
                      seed=self.config["benchmark"]["seed"], workers=self.config["benchmark"]["workers"], reference_model=spec["reference_model"],
                      eligible_hours=int(self.frame.eligible_clean.sum()), final_fit_costs=costs or previous.get("final_fit_costs", {}),
                      deterministic_verification=verification or ({"status": "not_run"} if costs is not None else previous.get("deterministic_verification", {"status": "not_run"})), artifacts=files)
        write_json(path, result)

    def verify(self):
        spec = self.load_spec()
        saved = pd.read_parquet(self.output / "predictions_holdout.parquet")
        validate_matched_predictions(saved)
        train, test = split_holdout(self.frame, self.config["validation"])
        checks = {}
        for model, settings in spec["models"].items():
            print(f"Reproducibility refit: {model}", flush=True)
            _, values, _ = self._fit(model, settings["feature_set"], settings["parameters"], train, test)
            expected = saved.loc[saved.model.eq(model)].sort_values("target_time")
            if not np.array_equal(expected.target_time.to_numpy(), test.target_time.to_numpy()) or not np.allclose(expected.y_pred, values, rtol=1e-10, atol=1e-6):
                raise AssertionError(f"Deterministic verification failed: {model}")
            checks[model] = {"n": len(values), "max_absolute_difference": float(np.abs(expected.y_pred.to_numpy() - values).max())}
        self.write_manifest(verification={"status": "passed", "rtol": 1e-10, "atol": 1e-6, "models": checks})
