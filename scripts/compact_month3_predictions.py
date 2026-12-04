"""Losslessly compact completed November predictions for portable delivery.

Only Parquet encoding and checkpoint file hashes change. The frozen scientific
code, experiment specification, predictions, statuses and metrics do not change.
Run after the experiment stages; already compacted deliveries are only checked.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import shutil
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/month3_robustness"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_table(before, after):
    """Check schemas, null locations, integer/status values and float bits."""
    if not before.schema.equals(after.schema, check_metadata=True):
        raise AssertionError("Parquet schema or metadata changed")
    if before.num_rows != after.num_rows:
        raise AssertionError("Prediction row count changed")
    for left, right in zip(before.columns, after.columns):
        left, right = left.combine_chunks(), right.combine_chunks()
        if not left.is_null().equals(right.is_null()):
            raise AssertionError("Null locations changed")
        if pa.types.is_floating(left.type):
            a = left.to_numpy(zero_copy_only=False)
            b = right.to_numpy(zero_copy_only=False)
            unsigned = np.dtype(f"uint{a.dtype.itemsize * 8}")
            if not np.array_equal(a.view(unsigned), b.view(unsigned)):
                raise AssertionError("Prediction bits changed")
        elif not left.equals(right):
            raise AssertionError("Target indices or statuses changed")


def main():
    manifest_path = OUT / "prediction_storage_compaction.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for entry in manifest["files"]:
            if sha(ROOT / entry["path"]) != entry["after_sha256"]:
                raise ValueError(f"Compacted prediction checksum mismatch: {entry['path']}")
        for entry in manifest["checkpoints"]:
            if sha(ROOT / entry["path"]) != entry["after_sha256"]:
                raise ValueError(f"Compacted checkpoint checksum mismatch: {entry['path']}")
        print(f"Verified existing compaction: {len(manifest['files'])} predictions.")
        return

    spec_hash = sha(OUT / "experiment_spec.json")
    checkpoint_paths = sorted((OUT / "runs").glob("*/*/checkpoint.json"))
    if len(checkpoint_paths) != 581:
        raise ValueError("Expected the complete pilot, holdout and replay checkpoints")
    checkpoints = []
    for path in checkpoint_paths:
        checkpoint = json.loads(path.read_text())
        if checkpoint["status"] != "complete":
            raise ValueError(f"Incomplete checkpoint: {path}")
        for relative, expected in checkpoint["outputs"].items():
            if sha(path.parent / relative) != expected:
                raise ValueError(f"Original checkpoint integrity failure: {path.parent / relative}")
        checkpoints.append((path, checkpoint))

    records, checkpoint_records, staged = [], [], []
    with tempfile.TemporaryDirectory(prefix="month3-pack-", dir=ROOT.parent) as temporary:
        temporary = Path(temporary)
        for cp_path, checkpoint in checkpoints:
            old_cp_hash = sha(cp_path)
            for evaluation in checkpoint["evaluations"]:
                name = evaluation["prediction_file"]
                path = cp_path.parent / name
                relative = path.relative_to(ROOT)
                candidate = temporary / "candidate" / relative
                candidate.parent.mkdir(parents=True, exist_ok=True)
                before = pq.read_table(path)
                if before.column_names != ["target_index", "y_pred", "valid"]:
                    raise ValueError(f"Unexpected prediction schema: {path}")
                pq.write_table(
                    before, candidate, compression="zstd", compression_level=19,
                    use_dictionary=False,
                    use_byte_stream_split=["target_index", "y_pred"],
                )
                exact_table(before, pq.read_table(candidate))
                smaller = candidate.stat().st_size < path.stat().st_size
                new_path = candidate if smaller else path
                record = dict(
                    path=relative.as_posix(), rows=before.num_rows,
                    before_bytes=path.stat().st_size, after_bytes=new_path.stat().st_size,
                    before_sha256=sha(path), after_sha256=sha(new_path),
                    reencoded=smaller, float_bits_indices_statuses_nulls_schema_exact=True,
                )
                records.append(record)
                if smaller:
                    staged.append((path, candidate))
                    checkpoint["outputs"][name] = record["after_sha256"]
            candidate = temporary / "candidate" / cp_path.relative_to(ROOT)
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.write_text(json.dumps(checkpoint, indent=2, sort_keys=True) + "\n")
            if sha(candidate) != old_cp_hash:
                staged.append((cp_path, candidate))
            checkpoint_records.append(dict(
                path=cp_path.relative_to(ROOT).as_posix(),
                before_sha256=old_cp_hash, after_sha256=sha(candidate),
            ))

        if len(records) != 5434:
            raise ValueError("Expected exactly 5,434 complete prediction artifacts")
        if sha(OUT / "experiment_spec.json") != spec_hash:
            raise ValueError("Frozen experiment specification changed")
        for path, _ in staged:
            backup = temporary / "backup" / path.relative_to(ROOT)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        committed = []
        try:
            for path, candidate in staged:
                candidate.replace(path)
                committed.append(path)
            for record in records:
                if sha(ROOT / record["path"]) != record["after_sha256"]:
                    raise AssertionError("Committed prediction checksum mismatch")
            result = dict(
                status="passed", completed_at=datetime.now(timezone.utc).isoformat(),
                encoding="Parquet Zstandard level 19, byte-stream split for numeric columns, no dictionary",
                scope="November prediction files only; original artifacts and frozen science unchanged",
                verified_files=len(records), reencoded_files=sum(r["reencoded"] for r in records),
                before_bytes=sum(r["before_bytes"] for r in records),
                after_bytes=sum(r["after_bytes"] for r in records),
                experiment_specification_file_sha256=spec_hash,
                exact_float_bits_indices_statuses_nulls_and_schema=True,
                checkpoint_changes="Output byte checksums only; experiment identities and run timestamps retained",
                files=records, checkpoints=checkpoint_records,
            )
            manifest_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        except BaseException:
            for path in committed:
                shutil.copy2(temporary / "backup" / path.relative_to(ROOT), path)
            raise
    print(json.dumps({k: v for k, v in result.items() if k not in ("files", "checkpoints")}, indent=2))


if __name__ == "__main__":
    main()
