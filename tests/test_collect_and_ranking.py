from datetime import date

import pytest

from investor_finder.collect import SampleSource, collect
from investor_finder.config import FilingsConfig, RankingConfig, SearchConfig
from investor_finder.models import Appearance
from investor_finder.ranking import rank_investors


@pytest.fixture
def collection(sample_dir):
    source = SampleSource(sample_dir)
    companies = source.find_comparables(SearchConfig(keywords=["x"], max_companies=50))
    return collect(source, companies, FilingsConfig(since=date(2020, 1, 1)))


def test_collect_reads_sample_companies(collection):
    assert collection.stats["companies"] == 5
    assert collection.stats["documents_without_text"] == 1  # the stand-in scanned form
    assert collection.stats["documents_read"] == 7
    assert {r.share_class for r in collection.rounds} == {"ORDINARY", "A ORDINARY"}


def test_collect_records_sources(collection):
    sources = {a.source for a in collection.appearances}
    assert sources == {"shareholder", "psc", "officer"}
    assert all(a.url.startswith("https://") for a in collection.appearances)
    officer = next(a for a in collection.appearances if a.source == "officer")
    assert "," not in officer.investor  # "SURNAME, Forename" turned around


def test_filings_before_since_date_are_skipped(sample_dir):
    source = SampleSource(sample_dir)
    companies = source.find_comparables(SearchConfig(keywords=["x"]))
    result = collect(source, companies, FilingsConfig(since=date(2025, 1, 1)))
    assert result.stats["filings_SH01"] == 0


def test_ranking_counts_distinct_companies(collection):
    ranked = rank_investors(
        collection.appearances, RankingConfig(min_companies=2), date(2026, 1, 1)
    )
    by_name = ranked.set_index("investor")
    # Shareholder at 3 companies; the PSC record at one of them is not double counted.
    assert by_name.loc["NORTHBANK SEED FUND LP", "companies"] == 3
    # "DR. AVERY EXAMPLE" and "AVERY EXAMPLE" are matched to the same investor.
    assert by_name.loc["AVERY EXAMPLE", "companies"] == 3
    # Same company count, but all of Avery's links are recent, so Avery ranks higher.
    assert by_name.loc["AVERY EXAMPLE", "recent_companies"] == 3
    assert by_name.loc["NORTHBANK SEED FUND LP", "recent_companies"] == 2
    assert ranked.iloc[0]["investor"] == "AVERY EXAMPLE"
    assert "HARBOURLIGHT VENTURES LLP" in by_name.index
    assert "CASEY TEMPLATE" not in by_name.index  # appears at only one company


def test_directorships_do_not_add_to_score(collection):
    ranked = rank_investors(
        collection.appearances, RankingConfig(min_companies=1), date(2026, 1, 1)
    )
    morgan = ranked[ranked["investor"] == "MORGAN PLACEHOLDER"].iloc[0]
    assert morgan["board_seats"] == 2
    assert morgan["companies"] == 2


def test_recency_weighting():
    def appearance(company, when):
        return Appearance(
            "Fund A LP",
            "FUND A LP",
            "organisation",
            company,
            company,
            "shareholder",
            when,
            "",
        )

    recent = [appearance("1", date(2025, 6, 1)), appearance("2", date(2025, 7, 1))]
    old = [appearance("1", date(2015, 6, 1)), appearance("2", date(2015, 7, 1))]
    cfg = RankingConfig(recent_months=24, recent_weight=0.5, min_companies=1)
    assert rank_investors(recent, cfg, date(2026, 1, 1)).iloc[0]["score"] == 3.0
    assert rank_investors(old, cfg, date(2026, 1, 1)).iloc[0]["score"] == 2.0


def test_officers_alone_are_not_ranked():
    a = Appearance(
        "Riley Dummy",
        "RILEY DUMMY",
        "person",
        "00000009",
        "EXAMPLE CO LTD",
        "officer",
        date(2025, 3, 3),
        "Director",
    )
    assert rank_investors([a], RankingConfig(min_companies=1)).empty


def test_empty_inputs():
    assert rank_investors([], RankingConfig()).empty


class _OneFilingSource:
    """A fake source with one company and one confirmation statement of given text."""

    def __init__(self, text: str) -> None:
        from investor_finder.models import Company, Filing

        self.company = Company("00000009", "EXAMPLE CO LTD")
        self.filing = Filing("t-9", "CS01", date(2025, 1, 1))
        self.text = text

    def filing_history(self, number, since):
        return [self.filing]

    def document_text(self, filing):
        return self.text

    def pscs(self, number):
        return []

    def officers(self, number):
        return []


def test_statement_without_list_is_not_counted_as_unparsed(tmp_path):
    source = _OneFilingSource("Confirmation statement\nNo changes to shareholders.")
    result = collect(source, [source.company], FilingsConfig(), text_dir=tmp_path / "txt")
    assert result.stats["documents_no_shareholder_list"] == 1
    assert result.stats["documents_unparsed"] == 0
    saved = list((tmp_path / "txt").glob("*.txt"))
    assert len(saved) == 1 and "CS01" in saved[0].name


def test_list_in_unknown_layout_is_counted_as_unparsed():
    source = _OneFilingSource("Shareholding 1: an unexpected layout")
    result = collect(source, [source.company], FilingsConfig())
    assert result.stats["documents_unparsed"] == 1
