"""Command-line interface.

Examples::

    investor-finder demo                                  # offline, fictional data
    investor-finder run --keyword brewery --max-companies 20
    investor-finder run --sic 85590 --keyword tutoring
    investor-finder run --config config/example_craft_breweries.toml
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tomllib
from pathlib import Path

from dotenv import load_dotenv

from .collect import Collection, LiveSource, SampleSource, collect
from .companies_house import API_BASE, CompaniesHouseClient
from .config import Config, ConfigError, config_from_dict
from .http_client import ApiClient, DiskCache
from .ranking import rank_investors
from .report import ReportData, write_report

logger = logging.getLogger("investor_finder")

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = PACKAGE_ROOT / "sample_data"


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _live_source(cache_dir: Path) -> LiveSource:
    load_dotenv(Path.cwd() / ".env")  # only the .env in the folder you run from
    api_key = os.getenv("COMPANIES_HOUSE_API_KEY", "").strip()
    if not api_key or api_key == "your-api-key-here":
        raise SystemExit(
            "No Companies House API key found. Copy .env.example to .env and add your key."
        )
    api = ApiClient(API_BASE, api_key=api_key, cache=DiskCache(cache_dir))
    return LiveSource(CompaniesHouseClient(api))


def _build_report(title: str, cfg: Config, collection: Collection, out_dir: Path) -> list[Path]:
    data = ReportData(
        title=title,
        collection=collection,
        ranked=rank_investors(collection.appearances, cfg.ranking),
        ranking=cfg.ranking,
    )
    return write_report(data, out_dir)


def config_from_args(args: argparse.Namespace) -> Config:
    """Build the run's config from an optional TOML file plus command-line options.

    Options given on the command line override the file, so a quick search needs no
    config file at all: ``investor-finder run --keyword brewery``.
    """

    data: dict = {}
    if args.config:
        try:
            with open(args.config, "rb") as handle:
                data = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ConfigError(f"Could not read {args.config}: {exc}") from exc
    search = data.setdefault("search", {})
    if args.keyword:
        search["keywords"] = args.keyword
    if args.sic:
        search["sic_codes"] = args.sic
    if args.max_companies is not None:
        search["max_companies"] = args.max_companies
    if args.since:
        data.setdefault("filings", {})["since"] = args.since
    if args.min_companies is not None:
        data.setdefault("ranking", {})["min_companies"] = args.min_companies
    if not search.get("keywords") and not search.get("sic_codes"):
        raise ConfigError("Give a search, e.g. --keyword brewery or --sic 11050, or --config")
    return config_from_dict(data)


def _run_title(args: argparse.Namespace, cfg: Config) -> str:
    if args.config:
        return f"Investor report: {Path(args.config).stem}"
    terms = [*cfg.search.keywords, *(f"SIC {code}" for code in cfg.search.sic_codes)]
    return f"Investor report: {', '.join(terms)}"


def cmd_run(args: argparse.Namespace) -> int:
    cfg = config_from_args(args)
    source = _live_source(Path(args.cache))
    companies = source.find_comparables(cfg.search)
    if not companies:
        logger.warning("No companies matched the search settings.")
    out_dir = Path(args.output or cfg.output.directory)
    text_dir = out_dir / "document_text" if args.save_text else None
    collection = collect(source, companies, cfg.filings, text_dir)
    for path in _build_report(_run_title(args, cfg), cfg, collection, out_dir):
        logger.info("Wrote %s", path)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Run the whole pipeline offline on the fictional records in sample_data/."""

    cfg = config_from_dict(
        {
            "search": {"keywords": ["learning"], "max_companies": 50},
            "filings": {"since": "2020-01-01"},
            "ranking": {"min_companies": 2},
        }
    )
    source = SampleSource(Path(args.sample_dir))
    companies = source.find_comparables(cfg.search)
    collection = collect(source, companies, cfg.filings)
    title = "Investor report: demo with fictional sample data"
    for path in _build_report(title, cfg, collection, Path(args.output)):
        logger.info("Wrote %s", path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="investor-finder",
        description="Find likely investors for a UK startup from public Companies House data.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="search Companies House and write the report")
    run.add_argument("--keyword", action="append", help="company-name keyword (repeatable)")
    run.add_argument("--sic", action="append", help="SIC code, e.g. 11050 (repeatable)")
    run.add_argument("--max-companies", type=int, help="companies to check (default 100)")
    run.add_argument("--since", help="only read filings from this date, YYYY-MM-DD")
    run.add_argument(
        "--min-companies", type=int, help="rank investors in at least this many (default 2)"
    )
    run.add_argument("--config", help="TOML config file (command-line options override it)")
    run.add_argument("--output", help="output folder (default: output)")
    run.add_argument("--cache", default=".cache", help="folder for cached API responses")
    run.add_argument(
        "--save-text",
        action="store_true",
        help="save the text read from each filing to <output>/document_text/ for checking",
    )
    run.set_defaults(func=cmd_run)

    demo = sub.add_parser("demo", help="run offline on the fictional sample data")
    demo.add_argument("--output", default="output/demo")
    demo.add_argument("--sample-dir", default=str(SAMPLE_DIR))
    demo.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _setup_logging(args.verbose)
    try:
        return args.func(args)
    except ConfigError as exc:
        logger.error("Config problem: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
