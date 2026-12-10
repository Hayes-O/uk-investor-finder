from datetime import date
from pathlib import Path

import pytest

from investor_finder.config import ConfigError, config_from_dict, load_config

ROOT = Path(__file__).resolve().parent.parent


def test_example_config_loads():
    cfg = load_config(ROOT / "config" / "search_template.toml")
    assert cfg.search.sic_codes
    assert cfg.search.max_companies == 20
    assert cfg.filings.since == date(2020, 1, 1)
    assert cfg.search.incorporated_to is None
    assert cfg.ranking.min_companies == 2


def test_requires_sic_codes_or_keywords():
    with pytest.raises(ConfigError):
        config_from_dict({"search": {}})


def test_rejects_bad_dates():
    with pytest.raises(ConfigError):
        config_from_dict({"search": {"keywords": ["x"], "incorporated_from": "31/01/2020"}})


def test_rejects_reversed_date_range():
    with pytest.raises(ConfigError):
        config_from_dict(
            {
                "search": {
                    "keywords": ["x"],
                    "incorporated_from": "2022-01-01",
                    "incorporated_to": "2020-01-01",
                }
            }
        )


def test_defaults_applied():
    cfg = config_from_dict({"search": {"keywords": ["bakery"]}})
    assert cfg.search.statuses == ["active"]
    assert cfg.ranking.min_companies == 2


def test_unknown_section_is_ignored_with_warning(caplog):
    cfg = config_from_dict({"search": {"keywords": ["x"]}, "news": {"feeds": []}})
    assert cfg.search.keywords == ["x"]
    assert "Ignoring unknown config section [news]" in caplog.text
    assert cfg.output.directory == Path("output")


def test_missing_file():
    with pytest.raises(ConfigError):
        load_config("does-not-exist.toml")
