"""Plain data classes shared across modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Literal

Source = Literal["shareholder", "allotment", "psc", "officer"]


@dataclass(frozen=True)
class Company:
    """A comparable company found on Companies House."""

    number: str
    name: str
    status: str = ""
    incorporated: date | None = None
    sic_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Filing:
    """One entry in a company's filing history."""

    transaction_id: str
    type: str
    date: date | None
    description: str = ""
    document_url: str = ""


@dataclass(frozen=True)
class Appearance:
    """One piece of evidence linking an investor to a company, taken from a filing.

    ``source`` says which part of the record it comes from; ``evidence`` is a short
    human-readable summary and ``url`` points to the filing history it came from.
    """

    investor: str
    investor_key: str
    investor_type: Literal["person", "organisation"]
    company_number: str
    company_name: str
    source: Source
    date: date | None
    evidence: str
    url: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["date"] = self.date.isoformat() if self.date else ""
        row.pop("extra")
        return row
