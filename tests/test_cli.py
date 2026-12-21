from pathlib import Path

from psi_batch.cli import main, read_urls
from psi_batch.metrics import Result
from psi_batch.store import append


def test_urls_file_skips_comments_and_blanks(tmp_path):
    source = tmp_path / "urls.txt"
    source.write_text(
        "# the client's main pages\n"
        "https://example.com/\n"
        "\n"
        "example.com/rooms/   # missing scheme\n"
        "   \n",
        encoding="utf-8",
    )

    assert read_urls(source) == [
        "https://example.com/",
        "https://example.com/rooms/",
    ]


def seed(path: Path):
    append(path, [
        Result("https://a/", "mobile", "2026-06-01T00:00:00Z", score=48, lab={"lcp_ms": 4300}),
        Result("https://a/", "mobile", "2026-06-15T00:00:00Z", score=73, lab={"lcp_ms": 2400}),
        Result("https://b/", "mobile", "2026-06-15T00:00:00Z", score=91, lab={"lcp_ms": 1500}),
    ])


def test_report_lists_the_worst_first(tmp_path, capsys):
    history = tmp_path / "history.csv"
    seed(history)

    assert main(["--history", str(history), "report"]) == 0

    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("URL")
    assert lines[1].startswith("https://a/")


def test_report_without_history_fails(tmp_path, capsys):
    assert main(["--history", str(tmp_path / "none.csv"), "report"]) == 1
    assert "no history" in capsys.readouterr().err


def test_chart_writes_a_file(tmp_path):
    history = tmp_path / "history.csv"
    seed(history)
    out = tmp_path / "trend.png"

    assert main(["--history", str(history), "chart", "--out", str(out)]) == 0
    assert out.exists()


def test_chart_needs_two_runs(tmp_path, capsys):
    history = tmp_path / "history.csv"
    append(history, [Result("https://only/", "mobile", "2026-06-01T00:00:00Z", score=50)])

    assert main(["--history", str(history), "chart", "--out", str(tmp_path / "x.png")]) == 1
    assert "at least two runs" in capsys.readouterr().err


def test_run_without_urls_fails(tmp_path, capsys):
    urls = tmp_path / "urls.txt"
    urls.write_text("# nothing but a comment\n", encoding="utf-8")

    assert main(["--history", str(tmp_path / "h.csv"), "run", str(urls)]) == 1
    assert "no URLs" in capsys.readouterr().err
