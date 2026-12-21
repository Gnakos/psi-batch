import json
from pathlib import Path

import pytest
import requests

from psi_batch.api import fetch, fetch_all

FIXTURES = Path(__file__).parent / "fixtures"


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    """Replays a queue of responses and records the requests made."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def payload():
    return json.loads((FIXTURES / "response.json").read_text(encoding="utf-8"))


def test_a_successful_call_is_parsed(payload):
    session = FakeSession([FakeResponse(200, payload)])

    result = fetch("https://example.com/", session=session, sleep=lambda _: None)

    assert result.score == 62
    assert result.error is None
    assert session.calls[0]["url"] == "https://example.com/"
    assert session.calls[0]["strategy"] == "mobile"


def test_the_api_key_is_passed_when_given(payload):
    session = FakeSession([FakeResponse(200, payload)])

    fetch("https://example.com/", api_key="abc123", session=session, sleep=lambda _: None)

    assert session.calls[0]["key"] == "abc123"


def test_no_key_means_no_key_parameter(payload):
    session = FakeSession([FakeResponse(200, payload)])

    fetch("https://example.com/", session=session, sleep=lambda _: None)

    assert "key" not in session.calls[0]


def test_rate_limiting_is_retried(payload):
    session = FakeSession([
        FakeResponse(429),
        FakeResponse(429),
        FakeResponse(200, payload),
    ])
    waits = []

    result = fetch("https://example.com/", session=session, sleep=waits.append)

    assert result.score == 62
    assert len(session.calls) == 3
    assert waits == [2, 4]


def test_retries_give_up_and_report_the_last_error():
    session = FakeSession([FakeResponse(503), FakeResponse(503), FakeResponse(503)])

    result = fetch("https://example.com/", session=session, sleep=lambda _: None)

    assert result.error == "HTTP 503"
    assert result.score is None


def test_a_client_error_is_not_retried():
    session = FakeSession([
        FakeResponse(400, {"error": {"message": "Invalid value for url"}}),
        FakeResponse(200, {}),
    ])

    result = fetch("https://example.com/", session=session, sleep=lambda _: None)

    assert "Invalid value for url" in result.error
    assert len(session.calls) == 1


def test_a_network_error_is_retried_then_reported():
    session = FakeSession([
        requests.ConnectionError("name resolution failed"),
        requests.ConnectionError("name resolution failed"),
        requests.ConnectionError("name resolution failed"),
    ])

    result = fetch("https://example.com/", session=session, sleep=lambda _: None)

    assert "name resolution" in result.error


def test_fetch_all_covers_every_url_and_strategy(payload):
    responses = [FakeResponse(200, payload) for _ in range(4)]
    session = FakeSession(responses)
    seen = []

    results = fetch_all(
        ["https://a/", "https://b/"],
        ["mobile", "desktop"],
        session=session,
        on_result=lambda r, done, total: seen.append((done, total)),
        pause=0,
        sleep=lambda _: None,
    )

    assert len(results) == 4
    assert [params["strategy"] for params in session.calls] == [
        "mobile", "desktop", "mobile", "desktop",
    ]
    assert seen[-1] == (4, 4)


def test_fetch_all_pauses_between_requests_but_not_after_the_last(payload):
    session = FakeSession([FakeResponse(200, payload) for _ in range(3)])
    waits = []

    fetch_all(
        ["https://a/", "https://b/", "https://c/"],
        ["mobile"],
        session=session,
        pause=1.5,
        sleep=waits.append,
    )

    assert waits == [1.5, 1.5]
