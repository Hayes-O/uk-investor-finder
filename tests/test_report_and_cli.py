from datetime import date

import pytest

from investor_finder import cli
from investor_finder.collect import Collection
from investor_finder.config import RankingConfig
from investor_finder.models import Appearance
from investor_finder.ranking import rank_investors
from investor_finder.report import ReportData, render_html, render_markdown


def test_demo_runs_offline_and_writes_outputs(tmp_path, sample_dir):
    out = tmp_path / "demo"
    assert cli.main(["demo", "--output", str(out), "--sample-dir", str(sample_dir)]) == 0
    for name in (
        "ranked_investors.csv",
        "evidence.csv",
        "share_allotments.csv",
        "report.md",
        "report.html",
    ):
        assert (out / name).is_file(), name
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "NORTHBANK SEED FUND LP" in report
    assert "news" not in report.lower()


def test_run_without_api_key_exits_with_message(monkeypatch, tmp_path):
    monkeypatch.delenv("COMPANIES_HOUSE_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)  # no .env here
    config = tmp_path / "c.toml"
    config.write_text('[search]\nkeywords = ["x"]\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="API key"):
        cli.main(["run", "--config", str(config)])


def test_bad_config_returns_error_code(tmp_path):
    config = tmp_path / "bad.toml"
    config.write_text("[search]\n", encoding="utf-8")
    assert cli.main(["run", "--config", str(config)]) == 2


def _report_data(name: str) -> ReportData:
    def a(company):
        return Appearance(
            name,
            name.upper(),
            "person",
            company,
            f"Co {company}",
            "shareholder",
            date(2025, 1, 1),
            "CS01: 10 shares",
            "https://example.com/x",
        )

    appearances = [a("1"), a("2")]
    return ReportData(
        title="Test report",
        collection=Collection(appearances=appearances),
        ranked=rank_investors(appearances, RankingConfig(min_companies=2), date(2026, 1, 1)),
    )


def test_markdown_has_ranked_table_and_judgement_note():
    md = render_markdown(_report_data("Avery Example"))
    assert "| 1 | Avery Example |" in md
    assert md.index("## Ranked investors") < md.index("## How to read this report")
    assert "Person or organisation" in md


def test_html_escapes_names():
    page = render_html(_report_data("<script>alert(1)</script>"))
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def _run_args(*argv):
    return cli.build_parser().parse_args(["run", *argv])


def test_run_needs_no_config_file():
    cfg = cli.config_from_args(_run_args("--keyword", "brewery", "--max-companies", "20"))
    assert cfg.search.keywords == ["brewery"]
    assert cfg.search.max_companies == 20


def test_command_line_overrides_config_file(tmp_path):
    config = tmp_path / "c.toml"
    config.write_text('[search]\nkeywords = ["x"]\nmax_companies = 150\n', encoding="utf-8")
    cfg = cli.config_from_args(
        _run_args("--config", str(config), "--sic", "11050", "--max-companies", "5")
    )
    assert (cfg.search.keywords, cfg.search.sic_codes) == (["x"], ["11050"])
    assert cfg.search.max_companies == 5


def test_run_without_any_search_is_an_error():
    assert cli.main(["run"]) == 2
