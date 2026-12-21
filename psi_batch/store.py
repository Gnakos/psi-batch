from __future__ import annotations

import csv
from pathlib import Path

from .metrics import Result

# A fixed column order keeps the CSV diffable and lets a run append to a file
# written by an older version without shuffling columns.
COLUMNS = [
    "fetched_at",
    "url",
    "strategy",
    "score",
    "crux_category",
    "lcp_ms",
    "cls",
    "tbt_ms",
    "fcp_ms",
    "si_ms",
    "tti_ms",
    "ttfb_ms",
    "field_lcp_ms",
    "field_inp_ms",
    "field_cls",
    "field_fcp_ms",
    "field_ttfb_ms",
    "error",
]


def append(path: Path, results: list[Result]) -> int:
    """Appends rows, writing the header only when the file is new."""
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists() or path.stat().st_size == 0

    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        if is_new:
            writer.writeheader()

        for result in results:
            writer.writerow(result.flat())

    return len(results)


def read_history(path: Path) -> list[dict]:
    if not path.exists():
        return []

    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    for row in rows:
        for key, value in list(row.items()):
            if key in {"fetched_at", "url", "strategy", "crux_category", "error"}:
                continue
            if value in ("", None):
                row[key] = None
            else:
                try:
                    row[key] = float(value)
                except ValueError:
                    row[key] = None

    return rows


def latest_per_url(rows: list[dict], strategy: str | None = None) -> dict[str, dict]:
    """Most recent row for each URL, which is what a report wants."""
    newest: dict[str, dict] = {}

    for row in rows:
        if strategy and row.get("strategy") != strategy:
            continue

        key = row["url"]
        current = newest.get(key)
        if current is None or row["fetched_at"] > current["fetched_at"]:
            newest[key] = row

    return newest


def trend(rows: list[dict], url: str, metric: str, strategy: str = "mobile") -> list[tuple[str, float]]:
    points = [
        (row["fetched_at"], row[metric])
        for row in rows
        if row["url"] == url and row.get("strategy") == strategy and row.get(metric) is not None
    ]

    return sorted(points, key=lambda point: point[0])
