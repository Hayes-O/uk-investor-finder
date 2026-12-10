"""Collect investor appearances for a set of companies.

A *source* supplies companies, filings, PSCs, officers and document text.
:class:`LiveSource` reads the Companies House API; :class:`SampleSource` reads
the fictional files in ``sample_data/`` so the demo and tests run offline.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from .companies_house import CompaniesHouseClient, _company_from_item, passes_filters
from .config import FilingsConfig, SearchConfig
from .filings import (
    has_shareholder_list,
    is_organisation,
    normalise_name,
    parse_cs01_shareholders,
    parse_sh01,
    pdf_to_text,
)
from .models import Appearance, Company, Filing

logger = logging.getLogger(__name__)

FILING_HISTORY_URL = (
    "https://find-and-update.company-information.service.gov.uk/company/{}/filing-history"
)


class DataSource(Protocol):
    """Anything that can supply company records (live API or sample files)."""

    def find_comparables(self, search: SearchConfig) -> list[Company]: ...
    def filing_history(self, company_number: str, since: date | None) -> list[Filing]: ...
    def pscs(self, company_number: str) -> list[dict[str, Any]]: ...
    def officers(self, company_number: str) -> list[dict[str, Any]]: ...
    def document_text(self, filing: Filing) -> str: ...


class LiveSource:
    """Reads from the Companies House API."""

    def __init__(self, client: CompaniesHouseClient) -> None:
        self.client = client

    def find_comparables(self, search: SearchConfig) -> list[Company]:
        return self.client.find_comparables(search)

    def filing_history(self, company_number: str, since: date | None) -> list[Filing]:
        return self.client.filing_history(company_number, since)

    def pscs(self, company_number: str) -> list[dict[str, Any]]:
        return self.client.pscs(company_number)

    def officers(self, company_number: str) -> list[dict[str, Any]]:
        return self.client.officers(company_number)

    def document_text(self, filing: Filing) -> str:
        return pdf_to_text(self.client.document_pdf(filing.document_url))


class SampleSource:
    """Reads the fictional records in ``sample_data/`` (no network, no API key)."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        data = json.loads((self.directory / "companies.json").read_text(encoding="utf-8"))
        self._records = {c["company_number"]: c for c in data["companies"]}

    def find_comparables(self, search: SearchConfig) -> list[Company]:
        companies = [_company_from_item(record) for record in self._records.values()]
        return [c for c in companies if passes_filters(c, search)][: search.max_companies]

    def filing_history(self, company_number: str, since: date | None) -> list[Filing]:
        filings = []
        for item in self._records[company_number].get("filings", []):
            filed = date.fromisoformat(item["date"])
            if since and filed < since:
                continue
            filings.append(
                Filing(item["transaction_id"], item["type"], filed, "", item["document"])
            )
        return filings

    def pscs(self, company_number: str) -> list[dict[str, Any]]:
        return self._records[company_number].get("pscs", [])

    def officers(self, company_number: str) -> list[dict[str, Any]]:
        return self._records[company_number].get("officers", [])

    def document_text(self, filing: Filing) -> str:
        path = self.directory / filing.document_url
        return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


@dataclass
class Round:
    """A share allotment stated in an SH01 (who bought is not stated on the form)."""

    company_number: str
    company_name: str
    date: date | None
    share_class: str
    shares: int
    amount_paid_per_share: float | None
    currency: str


@dataclass
class Collection:
    """Everything gathered for one run."""

    companies: list[Company] = field(default_factory=list)
    appearances: list[Appearance] = field(default_factory=list)
    rounds: list[Round] = field(default_factory=list)
    stats: Counter = field(default_factory=Counter)


def _officer_display_name(raw: str) -> str:
    """Companies House lists officers as "SURNAME, Forenames"; return "Forenames Surname"."""

    if "," in raw:
        surname, forenames = raw.split(",", 1)
        return f"{forenames.strip()} {surname.strip()}".strip()
    return raw.strip()


def _appearance(
    name: str,
    company: Company,
    source: str,
    when: date | None,
    evidence: str,
    kind: str | None = None,
) -> Appearance:
    investor_type = kind or ("organisation" if is_organisation(name) else "person")
    return Appearance(
        investor=name.strip(),
        investor_key=normalise_name(name),
        investor_type=investor_type,  # type: ignore[arg-type]
        company_number=company.number,
        company_name=company.name,
        source=source,  # type: ignore[arg-type]
        date=when,
        evidence=evidence,
        url=FILING_HISTORY_URL.format(company.number),
    )


def _save_text(text_dir: Path | None, company: Company, filing: Filing, text: str) -> None:
    """Keep a copy of a document's extracted text, for checking what the parser saw."""

    if text_dir is None:
        return
    text_dir.mkdir(parents=True, exist_ok=True)
    name = f"{company.number}_{filing.date or 'nodate'}_{filing.type}_{filing.transaction_id}.txt"
    (text_dir / re.sub(r"[^\w.-]", "_", name)).write_text(text, encoding="utf-8")


def collect(
    source: DataSource,
    companies: list[Company],
    filings_cfg: FilingsConfig,
    text_dir: Path | None = None,
) -> Collection:
    """Read each company's shareholder lists, share allotments, PSCs and officers.

    If ``text_dir`` is given, the text extracted from every document is saved there.
    """

    result = Collection(companies=list(companies))
    stats = result.stats
    stats["companies"] = len(companies)

    for index, company in enumerate(companies, start=1):
        logger.info("[%d/%d] %s (%s)", index, len(companies), company.name, company.number)

        for filing in source.filing_history(company.number, filings_cfg.since):
            stats[f"filings_{filing.type}"] += 1
            if not filings_cfg.read_documents:
                continue
            text = source.document_text(filing)
            if not text:
                stats["documents_without_text"] += 1  # usually a scanned paper form
                continue
            _save_text(text_dir, company, filing, text)

            if filing.type == "SH01":
                allotments = parse_sh01(text)
                stats["documents_read" if allotments else "documents_unparsed"] += 1
                for a in allotments:
                    result.rounds.append(
                        Round(
                            company.number,
                            company.name,
                            filing.date,
                            a.share_class,
                            a.shares,
                            a.amount_paid_per_share,
                            a.currency,
                        )
                    )
            else:  # CS01 / AR01 shareholder lists
                holdings = parse_cs01_shareholders(text)
                if holdings:
                    stats["documents_read"] += 1
                elif has_shareholder_list(text):
                    stats["documents_unparsed"] += 1
                    logger.warning(
                        "%s %s %s: shareholder list found but not understood",
                        company.number,
                        filing.type,
                        filing.date,
                    )
                else:
                    stats["documents_no_shareholder_list"] += 1
                for h in holdings:
                    result.appearances.append(
                        _appearance(
                            h.name,
                            company,
                            "shareholder",
                            filing.date,
                            f"{filing.type} {filing.date}: {h.shares:,} {h.share_class} shares",
                        )
                    )

        for psc in source.pscs(company.number):
            if psc.get("ceased_on"):
                continue
            kind = "organisation" if "corporate" in psc.get("kind", "") else "person"
            notified = psc.get("notified_on")
            result.appearances.append(
                _appearance(
                    psc.get("name", ""),
                    company,
                    "psc",
                    date.fromisoformat(notified) if notified else None,
                    "Person with significant control (25%+)",
                    kind,
                )
            )

        for officer in source.officers(company.number):
            if officer.get("resigned_on") or officer.get("officer_role") != "director":
                continue
            appointed = officer.get("appointed_on")
            result.appearances.append(
                _appearance(
                    _officer_display_name(officer.get("name", "")),
                    company,
                    "officer",
                    date.fromisoformat(appointed) if appointed else None,
                    "Director",
                )
            )

    logger.info("Collected %d appearances; stats: %s", len(result.appearances), dict(stats))
    return result
