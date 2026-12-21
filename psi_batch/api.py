from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

from .metrics import Result, parse

ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

# PSI is slow (it really does load the page) and rate limited. Without a key you
# get a handful of requests per minute, which is the usual reason a batch dies
# half way through.
TIMEOUT = 120
RETRY_STATUSES = {429, 500, 502, 503, 504}


class PsiError(RuntimeError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(
    url: str,
    strategy: str = "mobile",
    api_key: str | None = None,
    retries: int = 3,
    session: requests.Session | None = None,
    sleep=time.sleep,
) -> Result:
    params = {
        "url": url,
        "strategy": strategy,
        "category": "performance",
    }
    if api_key:
        params["key"] = api_key

    http = session or requests.Session()
    last_error = "unknown error"

    for attempt in range(retries):
        try:
            response = http.get(ENDPOINT, params=params, timeout=TIMEOUT)
        except requests.RequestException as err:
            last_error = str(err)
        else:
            if response.status_code == 200:
                return parse(response.json(), url, strategy, now())

            last_error = f"HTTP {response.status_code}"
            if response.status_code not in RETRY_STATUSES:
                try:
                    message = response.json()["error"]["message"]
                    last_error = f"HTTP {response.status_code}: {message}"
                except (ValueError, KeyError):
                    pass
                break

        if attempt < retries - 1:
            # Plain exponential backoff: 2s, 4s, 8s. PSI's rate limit resets on
            # a minute boundary, so waiting is the only thing that helps.
            sleep(2 ** (attempt + 1))

    return Result(url=url, strategy=strategy, fetched_at=now(), error=last_error)


def fetch_all(
    urls: list[str],
    strategies: list[str],
    api_key: str | None = None,
    on_result=None,
    pause: float = 1.0,
    sleep=time.sleep,
    session: requests.Session | None = None,
) -> list[Result]:
    """Sequential on purpose - PSI rate limits hard and parallel requests just
    turn into 429s with extra steps."""
    http = session or requests.Session()
    results = []

    jobs = [(url, strategy) for url in urls for strategy in strategies]

    for i, (url, strategy) in enumerate(jobs):
        result = fetch(url, strategy, api_key, session=http, sleep=sleep)
        results.append(result)

        if on_result:
            on_result(result, i + 1, len(jobs))

        if pause and i < len(jobs) - 1:
            sleep(pause)

    return results
