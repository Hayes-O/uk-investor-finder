"""Read share-allotment (SH01) and confirmation-statement (CS01) documents.

Only electronically filed documents have a text layer. Scanned paper forms
return no text; they are counted and reported as unread rather than guessed.
The parsers extract only what the form states. They make no corrections or
estimates, and anything they cannot match is left out.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Words that mark a shareholder as an organisation rather than a person.
ORGANISATION_MARKERS = (
    "LIMITED",
    "LTD",
    "LLP",
    "PLC",
    "LP",
    "L.P.",
    "INC",
    "LLC",
    "GMBH",
    "B.V.",
    "S.A.",
    "FUND",
    "FUNDS",
    "NOMINEES",
    "NOMINEE",
    "CAPITAL",
    "VENTURES",
    "VENTURE",
    "PARTNERS",
    "INVESTMENTS",
    "INVESTMENT",
    "HOLDINGS",
    "TRUST",
    "TRUSTEES",
    "BANK",
    "UNIVERSITY",
    "COUNCIL",
    "FOUNDATION",
    "SYNDICATE",
    "GROUP",
    "ANGELS",
    "NETWORK",
)

# Legal-form words dropped from matching keys, so "Example Ventures LLP" on one
# filing matches "EXAMPLE VENTURES" on another.
LEGAL_SUFFIXES = ("LIMITED", "LTD", "LLP", "LP", "PLC", "INC", "LLC")

TITLES = ("MR", "MRS", "MS", "MISS", "DR", "PROF", "PROFESSOR", "SIR", "DAME", "LORD", "LADY")


@dataclass(frozen=True)
class Allotment:
    """One share class allotted in an SH01 filing, exactly as stated."""

    share_class: str
    shares: int
    nominal_value: float | None
    amount_paid_per_share: float | None
    currency: str = "GBP"


@dataclass(frozen=True)
class Shareholding:
    """One shareholder line from a confirmation statement, exactly as stated."""

    name: str
    share_class: str
    shares: int


def pdf_to_text(pdf_bytes: bytes | None) -> str:
    """Extract the text layer of a PDF. Returns "" for scanned or unreadable files."""

    if not pdf_bytes:
        return ""
    from pypdf import PdfReader  # imported lazily: only needed when reading documents

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # pypdf raises many exception types on damaged files
        logger.warning("Could not read PDF: %s", exc)
        return ""
    return text.strip()


def _number(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text.replace(",", "").replace("£", ""))
    except ValueError:
        return None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_sh01(text: str) -> list[Allotment]:
    """Parse the "Shares Allotted" section of an electronically filed SH01."""

    if not text:
        return []
    section = re.split(r"Statement of Capital", text, maxsplit=1, flags=re.IGNORECASE)[0]
    blocks = re.split(r"Class of Shares:", section, flags=re.IGNORECASE)[1:]

    allotments: list[Allotment] = []
    for block in blocks:
        class_match = re.match(r"\s*(.+?)\s*(?:Number allotted|Currency|\n)", block, re.I | re.S)
        shares = re.search(r"Number allotted\s*:?\s*([\d,]+)", block, re.I)
        nominal = re.search(r"Nominal value of each share\s*:?\s*([\d.,]+)", block, re.I)
        paid = re.search(r"Amount paid(?: per share)?\s*:?\s*([\d.,]+)", block, re.I)
        currency = re.search(r"Currency\s*:?\s*([A-Z]{3})", block)
        if not (class_match and shares):
            continue
        allotments.append(
            Allotment(
                share_class=_clean(class_match.group(1)).upper(),
                shares=int(shares.group(1).replace(",", "")),
                nominal_value=_number(nominal.group(1) if nominal else None),
                amount_paid_per_share=_number(paid.group(1) if paid else None),
                currency=currency.group(1) if currency else "GBP",
            )
        )
    return allotments


# One "Shareholding N: <count> <class> shares held ... Name: <name>" entry. PDF text
# extraction can break these lines in different places, so whitespace (including line
# breaks) is allowed anywhere between the parts, but an entry may not run into the next
# "Shareholding N:".
SHAREHOLDING_PATTERN = re.compile(
    r"Shareholding\s*\d+\s*:\s*([\d,]+)\s+([A-Z0-9 .&'()-]+?)\s+shares?\b"
    r"(?:(?!Shareholding\s*\d+\s*:).)*?"
    r"Name\s*:\s*([^\n]+)",
    re.IGNORECASE | re.DOTALL,
)
SHAREHOLDING_MARKER = re.compile(r"Shareholding\s*\d+\s*:", re.IGNORECASE)


def has_shareholder_list(text: str) -> bool:
    """True if a confirmation statement contains a shareholder list.

    Most confirmation statements have none: companies only list shareholders in
    some years (for example when holdings changed), so its absence is normal.
    """

    return bool(SHAREHOLDING_MARKER.search(text or ""))


def parse_cs01_shareholders(text: str) -> list[Shareholding]:
    """Parse shareholder lines from a confirmation statement's shareholder list.

    Lines describing transfers or zero holdings are ignored.
    """

    holdings: list[Shareholding] = []
    for shares, share_class, name in SHAREHOLDING_PATTERN.findall(text or ""):
        count = int(shares.replace(",", ""))
        if count <= 0:
            continue
        holdings.append(
            Shareholding(name=_clean(name), share_class=_clean(share_class).upper(), shares=count)
        )
    return holdings


def normalise_name(name: str) -> str:
    """A matching key for a person or organisation name.

    Upper-cases, removes punctuation, personal titles and trailing legal forms
    (LTD, LLP, ...), so "Dr. Jane  Example" and "JANE EXAMPLE" share a key, as do
    "Example Ventures" and "EXAMPLE VENTURES LLP".
    """

    cleaned = re.sub(r"[^\w\s&]", " ", name.upper())
    words = [w for w in cleaned.split() if w not in TITLES]
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def is_organisation(name: str) -> bool:
    """True if a name looks like a company, fund or other organisation."""

    words = set(re.sub(r"[(),]", " ", name.upper()).split())
    return any(marker in words for marker in ORGANISATION_MARKERS)
