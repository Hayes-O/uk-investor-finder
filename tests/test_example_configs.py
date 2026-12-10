"""The configs shipped in config/ must load and validate."""

from pathlib import Path

import pytest

from investor_finder.config import load_config

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
# Only the files shipped with the project; your own configs in config/ are not tested.
EXAMPLES = [CONFIG_DIR / "search_template.toml", CONFIG_DIR / "example_craft_breweries.toml"]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_example_config_is_valid(path):
    cfg = load_config(path)
    assert cfg.search.sic_codes or cfg.search.keywords
    assert cfg.output.directory.parts[0] == "output"  # results always go to the ignored folder
