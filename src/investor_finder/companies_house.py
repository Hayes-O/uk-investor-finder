"""Companies House Public Data API: find comparable companies and read their records.

API reference: https://developer-specs.company-information.service.gov.uk/
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import date
from typing import Any

from .config import SearchConfig
from .http_client import ApiClient
from .models import Company, Filing

logger = logging.getLogger(__name__)

API_BASE = "https://api.company-information.service.gov.uk"
DOCUMENT_API_BASE = "https://document-api.company-information.service.gov.uk"

# Filing-history categories that hold share and shareholder information.
FILING_CATEGORIES = "capital,confirmation-statement,annual-return"
SHARE_FILING_TYPES = {"SH01", "CS01", "AR01"}


def _to_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _company_from_item(item: dict[str, Any]) -> Company:
    return Company(
        number=str(item.get("company_number", "")),
        name=item.get("company_name") or item.get("title") or "",
        status=item.get("company_status", ""),
        incorporated=_to_date(item.get("date_of_creation")),
        sic_codes=tuple(item.get("sic_codes") or ()),
    )


class CompaniesHouseClient:
    """Thin, typed wrapper around the endpoints this tool needs."""

    def __init__(self, api: ApiClient) -> None:
        self.api = api

    # ---- finding comparable companies -------------------------------------------------

    def advanced_search(
        self,
        sic_codes: list[str],
        statuses: list[str],
        incorporated_from: date | None,
        incorporated_to: date | None,
        limit: int,
    ) -> list[Company]:
        """Companies matching SIC codes, status and incorporation dates."""

        params: dict[str, Any] = {"sic_codes": ",".join(sic_codes), "size": min(limit, 5000)}
        if statuses:
            params["company_status"] = ",".join(statuses)
        if incorporated_from:
            params["incorporated_from"] = incorporated_from.isoformat()
        if incorporated_to:
            params["incorporated_to"] = incorporated_to.isoformat()
        data = self.api.get_json("/advanced-search/companies", params) or {}
        return [_company_from_item(item) for item in data.get("items", [])][:limit]

    def keyword_search(self, keyword: str, limit: int) -> list[Company]:
        """Companies whose name matches a keyword (one page per 100 results)."""

        companies: list[Company] = []
        start = 0
        while len(companies) < limit:
            data = (
                self.api.get_json(
                    "/search/companies",
                    {"q": keyword, "items_per_page": 100, "start_index": start},
                )
                or {}
            )
            items = data.get("items", [])
            companies.extend(_company_from_item(item) for item in items)
            start += len(items)
            if not items or start >= int(data.get("total_results", 0)):
                break
        return companies[:limit]

    def find_comparables(self, search: SearchConfig) -> list[Company]:
        """Combine SIC-code and keyword searches, apply the filters, remove duplicates."""

        found: dict[str, Company] = {}
        if search.sic_codes:
            for company in self.advanced_search(
                search.sic_codes,
                search.statuses,
                search.incorporated_from,
                search.incorporated_to,
                search.max_companies,
            ):
                found.setdefault(company.number, company)
        for keyword in search.keywords:
            for company in self.keyword_search(keyword, search.max_companies):
                found.setdefault(company.number, company)

        results = [c for c in found.values() if passes_filters(c, search)]
        results.sort(key=lambda c: c.incorporated or date.min, reverse=True)
        logger.info("Found %d comparable companies", min(len(results), search.max_companies))
        return results[: search.max_companies]

    # ---- reading a company's records --------------------------------------------------

    def filing_history(self, company_number: str, since: date | None = None) -> list[Filing]:
        """Share-related filings (SH01, CS01, AR01), newest first."""

        filings: list[Filing] = []
        for item in self._paged(
            f"/company/{company_number}/filing-history", {"category": FILING_CATEGORIES}
        ):
            if item.get("type") not in SHARE_FILING_TYPES:
                continue
            filed = _to_date(item.get("action_date") or item.get("date"))
            if since and filed and filed < since:
                continue
            filings.append(
                Filing(
                    transaction_id=item.get("transaction_id", ""),
                    type=item.get("type", ""),
                    date=filed,
                    description=item.get("description", ""),
                    document_url=(item.get("links") or {}).get("document_metadata", ""),
                )
            )
        return filings

    def officers(self, company_number: str) -> list[dict[str, Any]]:
        """Current and past officers (directors, secretaries)."""

        return list(self._paged(f"/company/{company_number}/officers", {}))

    def pscs(self, company_number: str) -> list[dict[str, Any]]:
        """Persons with significant control (generally holders of 25% or more)."""

        return list(self._paged(f"/company/{company_number}/persons-with-significant-control", {}))

    def document_pdf(self, document_metadata_url: str) -> bytes | None:
        """Download a filing's PDF through the Document API."""

        if not document_metadata_url:
            return None
        url = document_metadata_url
        if not url.startswith("http"):
            url = DOCUMENT_API_BASE + url
        return self.api.get_bytes(url.rstrip("/") + "/content", accept="application/pdf")

    def _paged(self, path: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
        start = 0
        while True:
            data = self.api.get_json(path, {**params, "items_per_page": 100, "start_index": start})
            if not data:
                return
            items = data.get("items", [])
            yield from items
            start += len(items)
            total = int(data.get("total_count") or data.get("total_results") or 0)
            if not items or start >= total:
                return


def passes_filters(company: Company, search: SearchConfig) -> bool:
    """Apply the status and incorporation-date filters from the config."""

    if search.statuses and company.status and company.status not in search.statuses:
        return False
    if company.incorporated:
        if search.incorporated_from and company.incorporated < search.incorporated_from:
            return False
        if search.incorporated_to and company.incorporated > search.incorporated_to:
            return False
    return True
