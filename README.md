# psi-batch

Runs PageSpeed Insights over a list of URLs, appends the results to a CSV, and charts
how they move over time. Built to answer "is the site actually faster than it was in
March" with a line rather than a feeling.

## Why

The PSI web interface gives you one URL, one moment, no memory. The number it shows
bounces around by ten points between runs, so a single check after an optimisation
proves nothing. Keeping the history is the entire point.

## Install

```
pip install psi-batch
```

An API key is not required, but without one you get a handful of requests per minute
before 429s start. Keys are free from the Google Cloud console (enable the PageSpeed
Insights API):

```
export PSI_API_KEY=...
```

## Usage

```
# urls.txt - one per line, # comments allowed
https://example.com/
https://example.com/rooms/
```

```
psi-batch run urls.txt                    # mobile, appended to psi-history.csv
psi-batch run urls.txt --both             # mobile and desktop
psi-batch report                          # latest numbers per URL
psi-batch chart --metric field_lcp_ms     # trend as a PNG
```

```
[1/3] https://example.com/ (mobile)  score 62  LCP 3180ms
[2/3] https://example.com/rooms/ (mobile)  score 44  LCP 5310ms
[3/3] https://example.com/contact/ (mobile)  score 88  LCP 1920ms

3 rows appended to psi-history.csv
median score: 62
  poor: https://example.com/rooms/ -> field_lcp_ms
```

| Command | |
| --- | --- |
| `run <file>` | Check every URL and append to the history |
| `report` | Latest score and LCP per URL, worst first |
| `chart` | Trend PNG; `--metric`, `--strategy`, `--out` |

`--history` picks the CSV, and defaults to `psi-history.csv` in the working directory.

## Lab and field data

Two different things come back from PSI, and mixing them up is the usual mistake:

- **Lab** metrics (`lcp_ms`, `tbt_ms`, `cls`) come from a single Lighthouse run on
  Google's hardware. Reproducible-ish, useful for before/after, and *not* what Search
  Console reports.
- **Field** metrics (`field_lcp_ms`, `field_inp_ms`, `field_cls`) come from CrUX -
  real Chrome users over the last 28 days. These are the Core Web Vitals that count
  for ranking, and they only exist for URLs with enough traffic.

Both are stored. `report` prefers field data and falls back to lab when CrUX has
nothing, which is normal for a small site's inner pages.

Thresholds follow Google's published numbers: LCP 2.5s/4s, INP 200ms/500ms,
CLS 0.1/0.25.

## The CSV

One row per URL per strategy per run, columns in a fixed order so the file stays
diffable and an old file can be appended to by a newer version. Open it in anything -
the point is that it is not locked in a tool.

```
fetched_at,url,strategy,score,crux_category,lcp_ms,cls,tbt_ms,...,field_lcp_ms,...
```

## Charts

```
psi-batch chart --metric score --out reports/score-trend.png
psi-batch chart --metric field_lcp_ms --strategy mobile
```

One line per URL, with green/amber/red bands at the Core Web Vitals thresholds, so a
line crossing into the red is visible without reading the axis. A URL needs at least
two runs to appear.

## Rate limits

Requests are sequential and paused by a second. PSI really does load the page, so each
check takes 20-30 seconds, and running them in parallel produces 429s rather than
speed. 429s and 5xx are retried with a 2/4/8 second backoff; 4xx are not retried,
since a bad URL stays bad.

A weekly cron run over a dozen URLs is the shape this was built for:

```cron
0 4 * * 1  cd /srv/psi && /usr/local/bin/psi-batch run urls.txt --quiet
```

## Rounding

Milliseconds are rounded half-up explicitly rather than with `round()`, which rounds
halves to even - 1842.5 ms coming back as 1842 is a small thing that wastes a real
hour when two sources disagree.

## Tests

```
pip install -e ".[dev]"
pytest
```

The API client is tested against a fake session, so the suite runs offline and does
not burn quota. Retry and backoff behaviour is asserted directly.

## License

MIT
