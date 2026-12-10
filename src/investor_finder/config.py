"""Load and validate the TOML configuration file.

Everything sector-specific (SIC codes, keywords) lives in the config
file, so the code itself contains no assumptions about any industry.
"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

KNOWN_SECTIONS = {"search", "filings", "ranking", "output"}


class ConfigError(ValueError):
    """Raised when the configuration file is missing or invalid."""


@dataclass(frozen=True)
class SearchConfig:
    """How to find comparable companies on Companies House."""

    sic_codes: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    incorporated_from: date | None = None
    incorporated_to: date | None = None
    statuses: list[str] = field(default_factory=lambda: ["active"])
    max_companies: int = 100


@dataclass(frozen=True)
class FilingsConfig:
    """Which filings to read for each company."""

    since: date | None = None
    read_documents: bool = True


@dataclass(frozen=True)
class RankingConfig:
    """Parameters of the (deliberately simple) ranking formula."""

    recent_months: int = 24
    recent_weight: float = 0.5
    min_companies: int = 2


@dataclass(frozen=True)
class OutputConfig:
    """Where outputs are written."""

    directory: Path = Path("output")


@dataclass(frozen=True)
class Config:
    """The complete configuration."""

    search: SearchConfig
    filings: FilingsConfig
    ranking: RankingConfig
    output: OutputConfig


def _parse_date(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ConfigError(f"{name} must be a date like 2020-01-31, got {value!r}") from exc


def _str_list(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{name} must be a list of strings")
    return [v.strip() for v in value if v.strip()]


def config_from_dict(data: dict[str, Any]) -> Config:
    """Build a validated :class:`Config` from a parsed TOML dictionary."""

    for section in sorted(set(data) - KNOWN_SECTIONS):
        logger.warning("Ignoring unknown config section [%s]", section)

    search = data.get("search", {})
    filings = data.get("filings", {})
    ranking = data.get("ranking", {})
    output = data.get("output", {})

    search_cfg = SearchConfig(
        sic_codes=_str_list(search.get("sic_codes"), "search.sic_codes"),
        keywords=_str_list(search.get("keywords"), "search.keywords"),
        incorporated_from=_parse_date(search.get("incorporated_from"), "search.incorporated_from"),
        incorporated_to=_parse_date(search.get("incorporated_to"), "search.incorporated_to"),
        statuses=_str_list(search.get("statuses", ["active"]), "search.statuses"),
        max_companies=int(search.get("max_companies", 100)),
    )

    if not search_cfg.sic_codes and not search_cfg.keywords:
        raise ConfigError("Set at least one of search.sic_codes or search.keywords")
    if search_cfg.max_companies < 1:
        raise ConfigError("search.max_companies must be at least 1")
    if (
        search_cfg.incorporated_from
        and search_cfg.incorporated_to
        and search_cfg.incorporated_from > search_cfg.incorporated_to
    ):
        raise ConfigError("search.incorporated_from is after search.incorporated_to")

    ranking_cfg = RankingConfig(
        recent_months=int(ranking.get("recent_months", 24)),
        recent_weight=float(ranking.get("recent_weight", 0.5)),
        min_companies=int(ranking.get("min_companies", 2)),
    )
    if ranking_cfg.recent_months < 1 or ranking_cfg.min_companies < 1:
        raise ConfigError("ranking.recent_months and ranking.min_companies must be at least 1")

    return Config(
        search=search_cfg,
        filings=FilingsConfig(
            since=_parse_date(filings.get("since"), "filings.since"),
            read_documents=bool(filings.get("read_documents", True)),
        ),
        ranking=ranking_cfg,
        output=OutputConfig(directory=Path(output.get("directory", "output"))),
    )


def load_config(path: str | Path) -> Config:
    """Read and validate a TOML config file."""

    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    with path.open("rb") as handle:
        try:
            data = tomllib.load(handle)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc
    return config_from_dict(data)
