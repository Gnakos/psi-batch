import json
from pathlib import Path

from psi_batch.metrics import Result, parse, rate, summarize

FIXTURES = Path(__file__).parent / "fixtures"


def parsed(name="response.json", url="https://example.com/"):
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return parse(payload, url, "mobile", "2026-06-21T08:14:02Z")


def test_score_is_scaled_to_0_100():
    assert parsed().score == 62


def test_lab_metrics_are_rounded_to_whole_milliseconds():
    result = parsed()

    assert result.lab["lcp_ms"] == 4121
    assert result.lab["fcp_ms"] == 1843
    assert result.lab["tbt_ms"] == 410
    assert result.lab["ttfb_ms"] == 940


def test_cls_keeps_its_decimals():
    assert parsed().lab["cls"] == 0.041


def test_audits_without_a_numeric_value_are_skipped():
    result = parsed()
    assert "uses-long-cache-ttl" not in result.lab
    assert len(result.lab) == 7


def test_field_data_is_read_from_crux():
    result = parsed()

    assert result.field_data["field_lcp_ms"] == 3180
    assert result.field_data["field_inp_ms"] == 243
    assert result.crux_category == "AVERAGE"


def test_crux_cls_is_divided_by_one_hundred():
    # CrUX reports CLS as an integer percentile of the value times 100.
    assert parsed().field_data["field_cls"] == 0.08


def test_a_page_without_crux_data_still_parses():
    result = parsed("no-field-data.json")

    assert result.score == 94
    assert result.lab["lcp_ms"] == 1820
    assert result.field_data == {}
    assert result.crux_category is None


def test_an_error_payload_is_recorded():
    result = parse(
        {"error": {"message": "Unable to process request"}},
        "https://example.com/",
        "mobile",
        "2026-06-21T08:14:02Z",
    )

    assert result.error == "Unable to process request"
    assert result.score is None


def test_an_empty_payload_gets_a_default_message():
    assert parse({}, "u", "mobile", "t").error == "empty response"


def test_rate_uses_the_core_web_vitals_thresholds():
    assert rate("field_lcp_ms", 2400) == "good"
    assert rate("field_lcp_ms", 2500) == "good"
    assert rate("field_lcp_ms", 3000) == "needs-improvement"
    assert rate("field_lcp_ms", 4001) == "poor"

    assert rate("field_inp_ms", 199) == "good"
    assert rate("field_cls", 0.3) == "poor"


def test_rate_is_unknown_without_a_threshold_or_a_value():
    assert rate("si_ms", 3000) == "unknown"
    assert rate("field_lcp_ms", None) == "unknown"


def test_flat_row_merges_lab_and_field_columns():
    row = parsed().flat()

    assert row["url"] == "https://example.com/"
    assert row["score"] == 62
    assert row["lcp_ms"] == 4121
    assert row["field_lcp_ms"] == 3180
    assert row["error"] is None


def test_summary_reports_the_median_score():
    results = [
        Result("a", "mobile", "t", score=40),
        Result("b", "mobile", "t", score=60),
        Result("c", "mobile", "t", score=90),
    ]

    assert summarize(results)["median_score"] == 60


def test_summary_averages_the_middle_two_when_even():
    results = [
        Result("a", "mobile", "t", score=40),
        Result("b", "mobile", "t", score=70),
    ]

    assert summarize(results)["median_score"] == 55


def test_summary_lists_the_worst_pages_first():
    results = [
        Result("fast", "mobile", "t", score=95),
        Result("slow", "mobile", "t", score=22),
    ]

    assert summarize(results)["worst"][0]["url"] == "slow"


def test_summary_flags_poor_field_metrics():
    result = Result("slow", "mobile", "t", score=30, field_data={"field_lcp_ms": 5200})
    failing = summarize([result])["failing_cwv"]

    assert failing[0]["url"] == "slow"
    assert "field_lcp_ms" in failing[0]["metrics"]


def test_summary_falls_back_to_lab_metrics_without_crux():
    result = Result("quiet", "mobile", "t", score=30, lab={"lcp_ms": 6000, "cls": 0.01})
    failing = summarize([result])["failing_cwv"]

    assert failing[0]["metrics"] == ["lcp_ms"]


def test_summary_counts_failures():
    results = [Result("a", "mobile", "t", error="HTTP 429")]
    summary = summarize(results)

    assert summary["checked"] == 1
    assert summary["failed"] == 1
    assert summary["median_score"] is None
