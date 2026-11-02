from __future__ import annotations

import io
import json
import os
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

import requests

EIA_ENDPOINT = "https://api.eia.gov/v2/electricity/rto/region-data/data/"
EIA_PRE2019_BULK_URL = "https://www.eia.gov/opendata/bulk/EBA-pre2019.zip"

# EIA's current API route serves the 2019-present operating-data series.  The
# official bulk-download page exposes pre-2019 operating data separately.
API_START = "2019-01-01T00"
PRE2019_END = "2018-12-31T23"
ERCO_DEMAND_SERIES_ID = "EBA.ERCO-ALL.D.H"


def build_params(start: str, end: str, *, offset: int = 0, length: int = 5000) -> list[tuple[str, str | int]]:
    """Build deterministic EIA API v2 query parameters for ERCO actual demand.

    EIA's ``type=D`` records are hourly balancing-authority demand. Source
    timestamps are preserved and normalized later in preprocessing.
    """
    return [
        ("frequency", "hourly"),
        ("data[0]", "value"),
        ("facets[respondent][]", "ERCO"),
        ("facets[type][]", "D"),
        ("start", start),
        ("end", end),
        ("sort[0][column]", "period"),
        ("sort[0][direction]", "asc"),
        ("offset", offset),
        ("length", length),
    ]


def _request_json(
    session: requests.Session,
    params: list[tuple[str, str | int]],
    api_key: str,
    *,
    retries: int = 4,
    timeout: int = 60,
) -> dict:
    keyed = list(params) + [("api_key", api_key)]
    delay = 1.0
    last_error: Exception | None = None

    for attempt in range(retries):
        try:
            response = session.get(EIA_ENDPOINT, params=keyed, timeout=timeout)
            response.raise_for_status()
            payload = response.json()
            if "response" not in payload:
                raise ValueError(f"Unexpected EIA payload keys: {list(payload)}")
            return payload
        except (requests.RequestException, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == retries - 1:
                break
            time.sleep(delay)
            delay *= 2

    raise RuntimeError(f"EIA request failed after {retries} attempts") from last_error


def iter_records(
    start: str,
    end: str,
    *,
    api_key: str | None = None,
    page_size: int = 5000,
    session: requests.Session | None = None,
) -> Iterable[dict]:
    """Yield 2019-present ERCO demand records from EIA API v2."""
    key = api_key or os.getenv("EIA_API_KEY")
    if not key:
        raise RuntimeError(
            "EIA_API_KEY is required for EIA API v2. "
            "The pre-2019 bulk file itself does not require a key."
        )

    sess = session or requests.Session()
    offset = 0
    total: int | None = None

    while total is None or offset < total:
        payload = _request_json(
            sess,
            build_params(start, end, offset=offset, length=page_size),
            key,
        )
        response = payload["response"]
        data = response.get("data", [])
        total = int(response.get("total", len(data)))

        for row in data:
            yield row

        if not data:
            break

        offset += len(data)


def _parse_hour(value: str) -> datetime:
    """Parse an EIA hourly timestamp into a naive UTC hour for comparisons."""
    text = str(value).strip()

    # API-v2 format used by this project.
    for fmt in (
        "%Y-%m-%dT%H",
        # Legacy/bulk EBA series format.
        "%Y%m%dT%HZ",
        "%Y%m%dT%H",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass

    raise ValueError(f"Unsupported EIA hourly timestamp format: {value!r}")


def _canonical_period(value: str) -> str:
    return _parse_hour(value).strftime("%Y-%m-%dT%H")


def _download_binary(
    url: str,
    destination: Path,
    *,
    session: requests.Session | None = None,
    retries: int = 4,
    timeout: int = 120,
) -> Path:
    """Download a binary source file atomically, with retries."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(destination.suffix + ".part")
    sess = session or requests.Session()

    delay = 1.0
    last_error: Exception | None = None

    for attempt in range(retries):
        try:
            with sess.get(url, stream=True, timeout=timeout) as response:
                response.raise_for_status()

                with tmp.open("wb") as fh:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            fh.write(chunk)

            if not zipfile.is_zipfile(tmp):
                raise ValueError(
                    f"Downloaded file from {url} is not a valid ZIP archive"
                )

            tmp.replace(destination)
            return destination

        except (requests.RequestException, OSError, ValueError) as exc:
            last_error = exc
            tmp.unlink(missing_ok=True)

            if attempt == retries - 1:
                break

            time.sleep(delay)
            delay *= 2

    raise RuntimeError(
        f"Bulk EIA download failed after {retries} attempts: {url}"
    ) from last_error


def _find_bulk_text_member(zf: zipfile.ZipFile) -> str:
    """Locate the JSON-lines text member inside an EIA bulk ZIP."""
    candidates = [
        name for name in zf.namelist()
        if not name.endswith("/") and name.lower().endswith(".txt")
    ]

    if not candidates:
        raise ValueError(
            "EIA pre-2019 ZIP contains no .txt member; "
            f"archive members begin with: {zf.namelist()[:10]}"
        )

    # The official archive has historically used an EBA*.txt member. Prefer it
    # when present, while remaining tolerant of harmless filename changes.
    eba = [name for name in candidates if Path(name).name.upper().startswith("EBA")]
    return eba[0] if eba else candidates[0]


def _load_legacy_erco_series(zip_path: str | Path) -> dict:
    """Extract the ERCO hourly demand series object from EIA's pre-2019 bulk ZIP."""
    zip_path = Path(zip_path)

    with zipfile.ZipFile(zip_path) as zf:
        member = _find_bulk_text_member(zf)

        with zf.open(member, "r") as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig")

            for line_number, line in enumerate(text, start=1):
                line = line.strip()
                if not line:
                    continue

                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON in {zip_path.name}:{member} "
                        f"at line {line_number}"
                    ) from exc

                if obj.get("series_id") == ERCO_DEMAND_SERIES_ID:
                    if not isinstance(obj.get("data"), list):
                        raise ValueError(
                            f"{ERCO_DEMAND_SERIES_ID} has no list-valued 'data' field"
                        )
                    return obj

    raise ValueError(
        f"Series {ERCO_DEMAND_SERIES_ID!r} was not found in {zip_path}"
    )


def iter_pre2019_records(
    zip_path: str | Path,
    start: str,
    end: str,
) -> Iterable[dict]:
    """Yield pre-2019 ERCO demand as API-v2-shaped rows.

    The official legacy bulk archive stores one JSON object per time series,
    with observations in its ``data`` array.  We preserve the downloaded ZIP
    unchanged and only reshape the selected ERCO demand series into the same
    row schema used by the API-v2 acquisition output.
    """
    series = _load_legacy_erco_series(zip_path)

    start_dt = _parse_hour(start)
    end_dt = _parse_hour(end)
    units = series.get("units") or "megawatthours"

    rows: list[dict] = []
    for point in series["data"]:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            raise ValueError(
                f"Malformed point in {ERCO_DEMAND_SERIES_ID}: {point!r}"
            )

        period_raw, value = point[0], point[1]
        period_dt = _parse_hour(str(period_raw))

        if not (start_dt <= period_dt <= end_dt):
            continue

        rows.append(
            {
                "period": period_dt.strftime("%Y-%m-%dT%H"),
                "respondent": "ERCO",
                "respondent-name": "Electric Reliability Council of Texas, Inc.",
                "type": "D",
                "type-name": "Demand",
                "value": value,
                "value-units": units,
                "source-series-id": ERCO_DEMAND_SERIES_ID,
            }
        )

    # Legacy bulk series commonly store observations newest-first. Sort
    # explicitly so the combined raw extract is deterministic.
    rows.sort(key=lambda row: row["period"])
    yield from rows


def download_api(
    start: str,
    end: str,
    destination: str | Path,
    *,
    api_key: str | None = None,
) -> Path:
    """Acquire the requested ERCO demand history into one deterministic JSONL.

    Acquisition is split at 2019 because EIA publishes the operating-data
    history in two official products:

    * before 2019: ``EBA-pre2019.zip`` bulk archive;
    * 2019-present: API v2 ``electricity/rto/region-data``.

    The official pre-2019 ZIP is retained unchanged beside ``destination`` as
    ``EBA-pre2019.zip``.  ``destination`` is a row-oriented extraction combining
    that legacy ERCO series with API-v2 rows so downstream preprocessing can
    use one stable schema.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    start_dt = _parse_hour(start)
    end_dt = _parse_hour(end)
    if end_dt < start_dt:
        raise ValueError(f"EIA end precedes start: {start!r} > {end!r}")

    api_start_dt = _parse_hour(API_START)
    pre2019_end_dt = _parse_hour(PRE2019_END)

    rows: list[dict] = []

    # Pre-2019 portion: official bulk archive.
    if start_dt <= pre2019_end_dt:
        bulk_path = destination.parent / "EBA-pre2019.zip"
        if not bulk_path.exists():
            _download_binary(EIA_PRE2019_BULK_URL, bulk_path)

        legacy_end = min(end_dt, pre2019_end_dt)
        rows.extend(
            iter_pre2019_records(
                bulk_path,
                start=start_dt.strftime("%Y-%m-%dT%H"),
                end=legacy_end.strftime("%Y-%m-%dT%H"),
            )
        )

    # 2019-present portion: API v2.
    if end_dt >= api_start_dt:
        recent_start = max(start_dt, api_start_dt)
        rows.extend(
            iter_records(
                recent_start.strftime("%Y-%m-%dT%H"),
                end_dt.strftime("%Y-%m-%dT%H"),
                api_key=api_key,
            )
        )

    # Enforce deterministic order and reject conflicting source duplicates here
    # rather than silently allowing them to reach preprocessing.
    rows.sort(key=lambda row: _canonical_period(str(row["period"])))

    seen: dict[str, object] = {}
    for row in rows:
        period = _canonical_period(str(row["period"]))
        row["period"] = period
        value = row.get("value")

        if period in seen and seen[period] != value:
            raise ValueError(
                f"Conflicting EIA demand values at {period}: "
                f"{seen[period]!r} vs {value!r}"
            )
        seen[period] = value

    deduplicated: list[dict] = []
    emitted: set[str] = set()
    for row in rows:
        period = row["period"]
        if period in emitted:
            continue
        emitted.add(period)
        deduplicated.append(row)

    if not deduplicated:
        raise RuntimeError(
            f"EIA acquisition returned no ERCO demand rows for {start} through {end}"
        )

    tmp = destination.with_suffix(destination.suffix + ".part")
    with tmp.open("w", encoding="utf-8") as fh:
        for row in deduplicated:
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")

    tmp.replace(destination)
    return destination
