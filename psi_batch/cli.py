from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .api import fetch_all
from .chart import plot_trend
from .metrics import rate, summarize
from .store import append, latest_per_url, read_history, trend


def read_urls(source: Path) -> list[str]:
    """One URL per line; blank lines and # comments ignored."""
    lines = source.read_text(encoding="utf-8").splitlines()
    urls = []

    for line in lines:
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if not line.startswith(("http://", "https://")):
            line = "https://" + line
        urls.append(line)

    return urls


def cmd_run(args) -> int:
    urls = read_urls(args.urls) if args.urls.exists() else []
    if not urls:
        print(f"psi-batch: no URLs in {args.urls}", file=sys.stderr)
        return 1

    strategies = ["mobile", "desktop"] if args.both else [args.strategy]
    api_key = args.key or os.environ.get("PSI_API_KEY")

    if not api_key:
        print(
            "psi-batch: no API key (PSI_API_KEY); expect to be rate limited after a few URLs",
            file=sys.stderr,
        )

    def progress(result, done, total):
        if result.error:
            print(f"[{done}/{total}] {result.url} ({result.strategy}) failed: {result.error}", file=sys.stderr)
            return
        lcp = result.field_data.get("field_lcp_ms") or result.lab.get("lcp_ms")
        line = f"[{done}/{total}] {result.url} ({result.strategy})  score {result.score}"
        if lcp:
            line += f"  LCP {lcp:.0f}ms"
        print(line, file=sys.stderr)

    results = fetch_all(urls, strategies, api_key, on_result=progress, pause=args.pause)
    written = append(args.history, results)

    summary = summarize(results)
    print(f"\n{written} rows appended to {args.history}", file=sys.stderr)
    print(f"median score: {summary['median_score']}", file=sys.stderr)

    for item in summary["failing_cwv"]:
        print(f"  poor: {item['url']} -> {', '.join(item['metrics'])}", file=sys.stderr)

    if args.json:
        print(json.dumps([r.as_dict() for r in results], indent=2))

    return 1 if summary["failed"] == len(results) else 0


def cmd_report(args) -> int:
    rows = read_history(args.history)
    if not rows:
        print(f"psi-batch: no history in {args.history}", file=sys.stderr)
        return 1

    newest = latest_per_url(rows, args.strategy)
    metric = "field_lcp_ms" if any(r.get("field_lcp_ms") for r in newest.values()) else "lcp_ms"

    width = max(len(url) for url in newest) if newest else 10
    print(f"{'URL'.ljust(width)}  score  {metric}  rating")

    for url, row in sorted(newest.items(), key=lambda kv: (kv[1].get("score") or 0)):
        value = row.get(metric)
        shown = f"{value:.3f}" if metric.endswith("cls") and value is not None else (
            f"{value:.0f}" if value is not None else "-"
        )
        score = row.get("score")
        score_text = f"{score:.0f}" if score is not None else "-"
        print(f"{url.ljust(width)}  {score_text.rjust(5)}  {shown.rjust(len(metric))}  {rate(metric, value)}")

    return 0


def cmd_chart(args) -> int:
    rows = read_history(args.history)
    if not rows:
        print(f"psi-batch: no history in {args.history}", file=sys.stderr)
        return 1

    urls = sorted({row["url"] for row in rows})
    series = {url: trend(rows, url, args.metric, args.strategy) for url in urls}
    series = {url: points for url, points in series.items() if len(points) > 1}

    if not series:
        print(
            f"psi-batch: need at least two runs per URL to chart {args.metric}",
            file=sys.stderr,
        )
        return 1

    out = plot_trend(series, args.metric, args.out)
    print(f"wrote {out}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="psi-batch",
        description="Run PageSpeed Insights over a list of URLs and keep the history.",
    )
    parser.add_argument(
        "--history",
        type=Path,
        default=Path("psi-history.csv"),
        help="CSV the results are appended to (default: psi-history.csv)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="check every URL and append to the history")
    run.add_argument("urls", type=Path, help="file with one URL per line")
    run.add_argument("--strategy", choices=["mobile", "desktop"], default="mobile")
    run.add_argument("--both", action="store_true", help="check mobile and desktop")
    run.add_argument("--key", help="PSI API key (or set PSI_API_KEY)")
    run.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    run.add_argument("--json", action="store_true", help="print full results as JSON")
    run.set_defaults(func=cmd_run)

    report = sub.add_parser("report", help="latest numbers per URL")
    report.add_argument("--strategy", default="mobile")
    report.set_defaults(func=cmd_report)

    chart = sub.add_parser("chart", help="trend chart from the history")
    chart.add_argument("--metric", default="score")
    chart.add_argument("--strategy", default="mobile")
    chart.add_argument("--out", type=Path, default=Path("psi-trend.png"))
    chart.set_defaults(func=cmd_chart)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
