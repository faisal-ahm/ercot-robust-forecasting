from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

EXPECTED_SHA256 = "5b46ca731e3b11c0cd797cb755c5986e3c440e73a7b701e9471e58ed4ed79d14"
EXPECTED_ROWS = 92082
EXPECTED_COLUMNS = 19
EXPECTED_START = pd.Timestamp("2015-07-01T06:00:00Z")
EXPECTED_END = pd.Timestamp("2025-12-31T23:00:00Z")
EXPECTED_MISSING_DEMAND = 241


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    root = Path.cwd()
    candidate = root / "data" / "processed" / "candidate_v1" / "modeling_base.parquet"
    if not candidate.exists():
        raise SystemExit(
            "Candidate dataset not found at data/processed/candidate_v1/modeling_base.parquet. "
            "Run scripts/finalize_month1.py first."
        )

    digest = sha256_file(candidate)
    if digest != EXPECTED_SHA256:
        raise SystemExit(
            f"Checksum mismatch. Expected {EXPECTED_SHA256}, found {digest}. "
            "Refusing to promote an unreviewed candidate."
        )

    df = pd.read_parquet(candidate)
    errors: list[str] = []
    if len(df) != EXPECTED_ROWS:
        errors.append(f"rows={len(df)} (expected {EXPECTED_ROWS})")
    if len(df.columns) != EXPECTED_COLUMNS:
        errors.append(f"columns={len(df.columns)} (expected {EXPECTED_COLUMNS})")
    if "datetime_utc" not in df.columns or "demand_mwh" not in df.columns:
        errors.append("required columns datetime_utc/demand_mwh are missing")
    else:
        if df["datetime_utc"].min() != EXPECTED_START:
            errors.append(f"start={df['datetime_utc'].min()} (expected {EXPECTED_START})")
        if df["datetime_utc"].max() != EXPECTED_END:
            errors.append(f"end={df['datetime_utc'].max()} (expected {EXPECTED_END})")
        missing_demand = int(df["demand_mwh"].isna().sum())
        if missing_demand != EXPECTED_MISSING_DEMAND:
            errors.append(
                f"missing_demand={missing_demand} (expected {EXPECTED_MISSING_DEMAND})"
            )
        if df["datetime_utc"].duplicated().any():
            errors.append("duplicate datetime_utc values detected")
        if not df["datetime_utc"].is_monotonic_increasing:
            errors.append("datetime_utc is not monotonic increasing")

    if errors:
        raise SystemExit("Dataset invariant check failed:\n- " + "\n- ".join(errors))

    target_dir = root / "data" / "processed" / "v1"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "modeling_base.parquet"

    if target.exists():
        target_digest = sha256_file(target)
        if target_digest != EXPECTED_SHA256:
            raise SystemExit(
                f"Existing {target} has a different checksum ({target_digest}); refusing overwrite."
            )
        print(f"Dataset v1.0 already exists and matches reviewed checksum: {target}")
    else:
        shutil.copy2(candidate, target)
        print(f"Promoted reviewed candidate to {target}")

    manifest = {
        "status": "DATASET_V1_0_FROZEN",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_candidate": "data/processed/candidate_v1/modeling_base.parquet",
        "dataset": "data/processed/v1/modeling_base.parquet",
        "sha256": EXPECTED_SHA256,
        "rows": EXPECTED_ROWS,
        "columns": list(df.columns),
        "start_utc": EXPECTED_START.isoformat(),
        "end_utc": EXPECTED_END.isoformat(),
        "missing_demand_rows": EXPECTED_MISSING_DEMAND,
        "progress_report": "reports/monthly/2026-09_progress_report.pdf",
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (target_dir / "FROZEN").write_text(
        "Dataset v1.0. Do not modify in place; create a new version for changes.\n",
        encoding="utf-8",
    )

    print(f"SHA-256: {EXPECTED_SHA256}")
    print("Dataset v1.0 freeze complete.")


if __name__ == "__main__":
    main()
