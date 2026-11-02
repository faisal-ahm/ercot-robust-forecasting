from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(path: str | Path, *, source: str, files: list[str | Path], metadata: dict[str, Any]) -> None:
    payload = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "files": [
            {
                "path": str(Path(f)),
                "bytes": Path(f).stat().st_size,
                "sha256": sha256_file(f),
            }
            for f in files
        ],
        "metadata": metadata,
    }
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
