"""Pulls the numbers we care about out of a PageSpeed Insights v5 response.

The response is large and deeply nested, and most of it is advice rather than
measurement. This keeps the lab metrics, the performance score, and - when CrUX
has enough traffic for the URL - the field data, which is the one that counts for
Core Web Vitals.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# Lighthouse audit id -> our column name. Times are milliseconds except CLS.
LAB_AUDITS = {
    "first-contentful-paint": "fcp_ms",
    "largest-contentful-paint": "lcp_ms",
    "total-blocking-time": "tbt_ms",
    "cumulative-layout-shift": "cls",
    "speed-index": "si_ms",
    "interactive": "tti_ms",
    "server-response-time": "ttfb_ms",
}

FIELD_METRICS = {
    "LARGEST_CONTENTFUL_PAINT_MS": "field_lcp_ms",
    "INTERACTION_TO_NEXT_PAINT": "field_inp_ms",
    "CUMULATIVE_LAYOUT_SHIFT_SCORE": "field_cls",
    "FIRST_CONTENTFUL_PAINT_MS": "field_fcp_ms",
    "EXPERIMENTAL_TIME_TO_FIRST_BYTE": "field_ttfb_ms",
}

# The thresholds Google publishes for Core Web Vitals. Field data first, lab as
# a stand-in when a URL has too little traffic for CrUX.
THRESHOLDS = {
    "lcp_ms": (2500, 4000),
    "field_lcp_ms": (2500, 4000),
    "field_inp_ms": (200, 500),
    "cls": (0.1, 0.25),
    "field_cls": (0.1, 0.25),
    "tbt_ms": (200, 600),
    "ttfb_ms": (800, 1800),
    "field_ttfb_ms": (800, 1800),
}


@dataclass
class Result:
    url: str
    strategy: str
    fetched_at: str
    score: float | None = None
    lab: dict[str, float] = field(default_factory=dict)
    field_data: dict[str, float] = field(default_factory=dict)
    crux_category: str | None = None
    error: str | None = None

    def flat(self) -> dict[str, Any]:
        """One row, ready for CSV."""
        row: dict[str, Any] = {
            "fetched_at": self.fetched_at,
            "url": self.url,
            "strategy": self.strategy,
            "score": self.score,
            "crux_category": self.crux_category,
            "error": self.error,
        }
        row.update(self.lab)
        row.update(self.field_data)
        return row

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def rate(metric: str, value: float | None) -> str:
    """good / needs-improvement / poor, or unknown when there is no threshold."""
    if value is None or metric not in THRESHOLDS:
        return "unknown"

    good, poor = THRESHOLDS[metric]
    if value <= good:
        return "good"
    if value <= poor:
        return "needs-improvement"
    return "poor"


def _round(value: Any, metric: str) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None

    # CLS is a small unitless number; everything else is whole milliseconds.
    if "cls" in metric:
        return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))

    # Explicit half-up, because round() rounds halves to even and 1842.5 ms
    # coming back as 1842 is the kind of thing that costs an hour later.
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse(payload: dict, url: str, strategy: str, fetched_at: str) -> Result:
    result = Result(url=url, strategy=strategy, fetched_at=fetched_at)

    lighthouse = payload.get("lighthouseResult") or {}

    categories = lighthouse.get("categories") or {}
    raw_score = (categories.get("performance") or {}).get("score")
    if isinstance(raw_score, (int, float)):
        # Lighthouse reports 0-1; everyone talks about it as 0-100.
        result.score = round(raw_score * 100)

    audits = lighthouse.get("audits") or {}
    for audit_id, name in LAB_AUDITS.items():
        audit = audits.get(audit_id) or {}
        value = _round(audit.get("numericValue"), name)
        if value is not None:
            result.lab[name] = value

    experience = payload.get("loadingExperience") or {}
    result.crux_category = experience.get("overall_category")

    for key, name in FIELD_METRICS.items():
        metric = (experience.get("metrics") or {}).get(key) or {}
        percentile = metric.get("percentile")
        if not isinstance(percentile, (int, float)):
            continue
        # CrUX reports CLS multiplied by 100.
        value = percentile / 100 if "cls" in name else percentile
        result.field_data[name] = _round(value, name)

    if not lighthouse and not experience:
        message = ((payload.get("error") or {}).get("message")) or "empty response"
        result.error = message

    return result


def summarize(results: list[Result]) -> dict[str, Any]:
    scored = [r.score for r in results if r.score is not None]
    failed = [r for r in results if r.error]

    summary: dict[str, Any] = {
        "checked": len(results),
        "failed": len(failed),
        "median_score": None,
        "worst": [],
        "failing_cwv": [],
    }

    if scored:
        ordered = sorted(scored)
        middle = len(ordered) // 2
        summary["median_score"] = (
            ordered[middle]
            if len(ordered) % 2
            else round((ordered[middle - 1] + ordered[middle]) / 2)
        )

    summary["worst"] = [
        {"url": r.url, "score": r.score}
        for r in sorted(
            (r for r in results if r.score is not None), key=lambda r: r.score
        )[:5]
    ]

    for result in results:
        bad = []
        for metric in ("field_lcp_ms", "field_inp_ms", "field_cls"):
            value = result.field_data.get(metric)
            if rate(metric, value) == "poor":
                bad.append(metric)

        # Fall back to lab metrics where CrUX has no data for the URL.
        if not result.field_data:
            for metric in ("lcp_ms", "cls", "tbt_ms"):
                if rate(metric, result.lab.get(metric)) == "poor":
                    bad.append(metric)

        if bad:
            summary["failing_cwv"].append({"url": result.url, "metrics": bad})

    return summary
