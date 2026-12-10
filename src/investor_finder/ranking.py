"""Combine appearances into a ranked list of investors.

The score is intentionally simple and transparent::

    score = companies + recent_weight * recent_companies

* ``companies``: distinct comparable companies where the investor is a
  shareholder or a person with significant control, according to filings.
* ``recent_companies``: those where the investor first appears within the
  last ``recent_months``.

Directorships are reported alongside the score but do not change it: being a
director is not proof of investment.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from .config import RankingConfig
from .models import Appearance

COUNTED_SOURCES = {"shareholder", "psc"}

RANKED_COLUMNS = [
    "rank",
    "investor",
    "type",
    "score",
    "companies",
    "recent_companies",
    "first_seen",
    "last_seen",
    "board_seats",
    "linked_companies",
]


def _months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, 28))


def appearances_frame(appearances: list[Appearance]) -> pd.DataFrame:
    """All evidence rows as a DataFrame (one row per link between investor and company)."""

    columns = list(Appearance.__dataclass_fields__)
    columns.remove("extra")
    if not appearances:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame([a.to_dict() for a in appearances], columns=columns)
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    return frame


def rank_investors(
    appearances: list[Appearance], cfg: RankingConfig, as_of: date | None = None
) -> pd.DataFrame:
    """Rank investors by filing evidence across comparable companies."""

    as_of = as_of or date.today()
    frame = appearances_frame(appearances)
    if frame.empty:
        return pd.DataFrame(columns=RANKED_COLUMNS)

    counted = frame[frame["source"].isin(COUNTED_SOURCES)]
    if counted.empty:
        return pd.DataFrame(columns=RANKED_COLUMNS)

    cutoff = pd.Timestamp(_months_before(as_of, cfg.recent_months))
    first_seen = counted.groupby(["investor_key", "company_number"])["date"].min().reset_index()
    first_seen["recent"] = first_seen["date"] >= cutoff

    per_investor = first_seen.groupby("investor_key").agg(
        companies=("company_number", "nunique"),
        recent_companies=("recent", "sum"),
        first_seen=("date", "min"),
    )
    per_investor["last_seen"] = counted.groupby("investor_key")["date"].max()
    per_investor["investor"] = counted.groupby("investor_key")["investor"].agg(
        lambda names: names.value_counts().index[0]
    )
    per_investor["type"] = counted.groupby("investor_key")["investor_type"].first()
    per_investor["linked_companies"] = counted.groupby("investor_key")["company_name"].agg(
        lambda names: "; ".join(sorted(set(names)))
    )

    officers = frame[frame["source"] == "officer"]
    per_investor["board_seats"] = (
        officers.groupby("investor_key")["company_number"]
        .nunique()
        .reindex(per_investor.index)
        .fillna(0)
        .astype(int)
    )

    per_investor["recent_companies"] = per_investor["recent_companies"].astype(int)
    per_investor["score"] = (
        per_investor["companies"] + cfg.recent_weight * per_investor["recent_companies"]
    ).round(2)

    ranked = per_investor[per_investor["companies"] >= cfg.min_companies].copy()
    ranked = ranked.sort_values(
        ["score", "last_seen", "investor"], ascending=[False, False, True]
    ).reset_index(drop=True)
    ranked["rank"] = range(1, len(ranked) + 1)
    for column in ("first_seen", "last_seen"):
        ranked[column] = ranked[column].dt.date
    return ranked[RANKED_COLUMNS]
