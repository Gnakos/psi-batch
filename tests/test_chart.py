import pytest

from psi_batch.chart import plot_trend


def series(url, values):
    return {url: [(f"2026-06-{day:02d}T00:00:00Z", value) for day, value in values]}


def test_writes_a_png(tmp_path):
    out = plot_trend(
        series("https://a/", [(1, 3400), (8, 2900), (15, 2200)]),
        "lcp_ms",
        tmp_path / "trend.png",
    )

    assert out.exists()
    assert out.read_bytes()[:4] == b"\x89PNG"


def test_creates_the_output_directory(tmp_path):
    out = plot_trend(
        series("https://a/", [(1, 50), (8, 70)]),
        "score",
        tmp_path / "reports" / "june" / "trend.png",
    )

    assert out.exists()


def test_several_urls_are_plotted_together(tmp_path):
    data = {
        **series("https://a/", [(1, 50), (8, 62)]),
        **series("https://b/", [(1, 88), (8, 91)]),
    }

    out = plot_trend(data, "score", tmp_path / "trend.png")
    assert out.stat().st_size > 5000


def test_an_empty_series_is_refused(tmp_path):
    with pytest.raises(ValueError):
        plot_trend({}, "score", tmp_path / "trend.png")
