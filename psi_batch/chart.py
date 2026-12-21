from __future__ import annotations

from pathlib import Path

import matplotlib

# No display on a server, and this has to be set before pyplot is imported.
matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from datetime import datetime  # noqa: E402

from .metrics import THRESHOLDS  # noqa: E402

LABELS = {
    "score": "Performance score",
    "lcp_ms": "LCP (lab, ms)",
    "field_lcp_ms": "LCP (field, ms)",
    "field_inp_ms": "INP (field, ms)",
    "cls": "CLS (lab)",
    "field_cls": "CLS (field)",
    "tbt_ms": "Total blocking time (ms)",
    "ttfb_ms": "Server response (ms)",
}


def _parse_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def plot_trend(
    series: dict[str, list[tuple[str, float]]],
    metric: str,
    out_path: Path,
    title: str | None = None,
) -> Path:
    """One line per URL. Horizontal bands mark the good/poor thresholds where
    the metric has them, which is the whole point of looking at a trend."""
    if not series:
        raise ValueError("nothing to plot")

    fig, ax = plt.subplots(figsize=(10, 5.5))

    for label, points in sorted(series.items()):
        if not points:
            continue
        times = [_parse_time(t) for t, _ in points]
        values = [v for _, v in points]
        ax.plot(times, values, marker="o", markersize=4, linewidth=1.6, label=label)

    if metric in THRESHOLDS:
        good, poor = THRESHOLDS[metric]
        ax.axhspan(0, good, color="#d8efd8", zorder=0)
        ax.axhspan(good, poor, color="#fdf2d0", zorder=0)
        ax.axhspan(poor, max(poor * 2, ax.get_ylim()[1]), color="#fadddd", zorder=0)
        ax.axhline(good, color="#8bbf8b", linewidth=0.8)
        ax.axhline(poor, color="#d99b9b", linewidth=0.8)
    elif metric == "score":
        ax.set_ylim(0, 100)
        ax.axhline(90, color="#8bbf8b", linewidth=0.8)
        ax.axhline(50, color="#d99b9b", linewidth=0.8)

    ax.set_title(title or LABELS.get(metric, metric))
    ax.set_ylabel(LABELS.get(metric, metric))
    ax.grid(True, axis="y", alpha=0.25, linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.autofmt_xdate(rotation=0, ha="center")

    if len(series) > 1:
        ax.legend(frameon=False, fontsize=9, loc="best")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    plt.close(fig)

    return out_path
