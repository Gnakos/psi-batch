from pathlib import Path

from psi_batch.metrics import Result
from psi_batch.store import COLUMNS, append, latest_per_url, read_history, trend


def result(url, when, score, lcp=None, strategy="mobile"):
    return Result(
        url=url,
        strategy=strategy,
        fetched_at=when,
        score=score,
        lab={"lcp_ms": lcp} if lcp else {},
    )


def test_header_is_written_once(tmp_path):
    path = tmp_path / "history.csv"

    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50)])
    append(path, [result("https://a/", "2026-06-02T00:00:00Z", 55)])

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0].startswith("fetched_at,url,strategy")
    assert len(lines) == 3


def test_columns_stay_in_a_fixed_order(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50)])

    header = path.read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == COLUMNS


def test_parent_directory_is_created(tmp_path):
    path = tmp_path / "nested" / "deeper" / "history.csv"
    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50)])

    assert path.exists()


def test_numbers_come_back_as_numbers(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50, lcp=2400)])

    row = read_history(path)[0]
    assert row["score"] == 50.0
    assert row["lcp_ms"] == 2400.0
    assert row["url"] == "https://a/"
    assert row["error"] is None or row["error"] == ""


def test_blank_cells_become_none(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50)])

    assert read_history(path)[0]["field_lcp_ms"] is None


def test_reading_a_missing_file_gives_nothing(tmp_path):
    assert read_history(tmp_path / "nope.csv") == []


def test_latest_per_url_picks_the_newest_row(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [
        result("https://a/", "2026-06-01T00:00:00Z", 50),
        result("https://a/", "2026-06-10T00:00:00Z", 71),
        result("https://b/", "2026-06-05T00:00:00Z", 88),
    ])

    newest = latest_per_url(read_history(path))

    assert newest["https://a/"]["score"] == 71.0
    assert set(newest) == {"https://a/", "https://b/"}


def test_latest_per_url_can_filter_by_strategy(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [
        result("https://a/", "2026-06-01T00:00:00Z", 50, strategy="mobile"),
        result("https://a/", "2026-06-01T00:00:00Z", 95, strategy="desktop"),
    ])

    rows = read_history(path)
    assert latest_per_url(rows, "desktop")["https://a/"]["score"] == 95.0
    assert latest_per_url(rows, "mobile")["https://a/"]["score"] == 50.0


def test_trend_is_sorted_and_skips_blanks(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [
        result("https://a/", "2026-06-10T00:00:00Z", 60, lcp=2200),
        result("https://a/", "2026-06-01T00:00:00Z", 50, lcp=3100),
        result("https://a/", "2026-06-05T00:00:00Z", 55),          # no lcp
        result("https://b/", "2026-06-05T00:00:00Z", 90, lcp=900),
    ])

    points = trend(read_history(path), "https://a/", "lcp_ms")

    assert [value for _, value in points] == [3100.0, 2200.0]


def test_trend_for_an_unknown_url_is_empty(tmp_path):
    path = tmp_path / "history.csv"
    append(path, [result("https://a/", "2026-06-01T00:00:00Z", 50, lcp=1000)])

    assert trend(read_history(path), "https://zzz/", "lcp_ms") == []
