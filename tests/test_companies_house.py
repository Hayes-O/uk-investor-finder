from datetime import date

from investor_finder.companies_house import CompaniesHouseClient, passes_filters
from investor_finder.config import SearchConfig
from investor_finder.http_client import ApiClient, RateLimiter
from investor_finder.models import Company
from tests.conftest import FakeResponse, FakeSession


def make_client(routes) -> tuple[CompaniesHouseClient, FakeSession]:
    session = FakeSession(routes)
    api = ApiClient(
        "https://api.example.test",
        api_key="dummy",
        session=session,
        limiter=RateLimiter(max_calls=10_000, period=1, sleep=lambda s: None),
        sleep=lambda s: None,
    )
    return CompaniesHouseClient(api), session


def item(number, name, status="active", created="2020-01-01"):
    return {
        "company_number": number,
        "company_name": name,
        "company_status": status,
        "date_of_creation": created,
        "sic_codes": ["85590"],
    }


def test_find_comparables_merges_searches_and_removes_duplicates():
    client, _ = make_client(
        {
            "/advanced-search/companies": {
                "items": [item("00000001", "ALPHA LTD"), item("00000002", "BETA LTD")]
            },
            "/search/companies": {
                "items": [
                    item("00000002", "BETA LTD"),
                    item("00000003", "GAMMA LTD", status="dissolved"),
                ],
                "total_results": 2,
            },
        }
    )
    search = SearchConfig(sic_codes=["85590"], keywords=["learning"], statuses=["active"])
    numbers = [c.number for c in client.find_comparables(search)]
    assert sorted(numbers) == ["00000001", "00000002"]  # duplicate merged, dissolved filtered


def test_advanced_search_sends_filters():
    client, session = make_client({"/advanced-search/companies": {"items": []}})
    client.advanced_search(["85590", "62012"], ["active"], date(2018, 1, 1), None, 50)
    params = session.calls[0][1]
    assert params["sic_codes"] == "85590,62012"
    assert params["company_status"] == "active"
    assert params["incorporated_from"] == "2018-01-01"
    assert "incorporated_to" not in params


def test_filing_history_pages_and_filters_types_and_dates():
    pages = {
        0: {
            "items": [
                {
                    "type": "SH01",
                    "transaction_id": "t1",
                    "action_date": "2024-05-01",
                    "links": {"document_metadata": "/document/abc"},
                },
                {"type": "AA", "transaction_id": "t2", "date": "2024-04-01"},
            ],
            "total_count": 3,
        },
        2: {
            "items": [{"type": "CS01", "transaction_id": "t3", "date": "2019-01-01"}],
            "total_count": 3,
        },
    }
    client, session = make_client({"/filing-history": lambda params: pages[params["start_index"]]})
    filings = client.filing_history("00000001", since=date(2020, 1, 1))
    assert [f.transaction_id for f in filings] == ["t1"]
    assert filings[0].document_url == "/document/abc"
    assert len(session.calls) == 2


def test_document_pdf_uses_document_api():
    client, session = make_client({"/document/abc/content": FakeResponse(content=b"%PDF")})
    assert client.document_pdf("/document/abc") == b"%PDF"
    assert session.calls[0][0].startswith("https://document-api.")


def test_missing_company_returns_empty():
    client, _ = make_client({})
    assert client.pscs("99999999") == []
    assert client.officers("99999999") == []


def test_passes_filters():
    search = SearchConfig(
        keywords=["x"], incorporated_from=date(2019, 1, 1), incorporated_to=date(2021, 1, 1)
    )
    assert passes_filters(Company("1", "A", "active", date(2020, 1, 1)), search)
    assert not passes_filters(Company("1", "A", "active", date(2018, 1, 1)), search)
    assert not passes_filters(Company("1", "A", "liquidation", date(2020, 1, 1)), search)
