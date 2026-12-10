"""Write the results as CSV files plus a Markdown and an HTML report.

Every number in the report is computed from Companies House filings collected
during the run. The report ends with a short note on the two judgement calls the
tool makes (person or organisation, and name matching).
"""

from __future__ import annotations

import html
import logging
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from .collect import Collection
from .config import RankingConfig
from .ranking import appearances_frame

logger = logging.getLogger(__name__)

RANKED_VIEW = [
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
EVIDENCE_VIEW = ["investor", "company_name", "source", "date", "evidence"]
ROUNDS_VIEW = [
    "company_name",
    "date",
    "share_class",
    "shares",
    "amount_paid_per_share",
    "currency",
]

JUDGEMENT_CALLS = [
    "**Person or organisation.** The *type* column is decided from words in the name "
    "(for example LLP, Fund, Ventures, Limited). An unusually named company may be "
    "labelled as a person.",
    "**Name matching.** Names are compared after removing titles, punctuation and legal "
    'endings (LTD, LLP...), so "Dr Jane Example" and "JANE EXAMPLE" count as one '
    "investor. Two different people with the same name would be merged, and spelling "
    "variants of one investor appear separately.",
]

LIMITATIONS = [
    "Scanned paper filings have no text layer and are counted above, not read.",
    "Holdings held through nominees appear under the nominee's name.",
    "Persons with significant control are generally only holders of 25% or more.",
    "Confirmation statements only list shareholders yearly, and often only on change, "
    "so recent investors may not show yet.",
]


@dataclass
class ReportData:
    """Everything the report needs."""

    title: str
    collection: Collection
    ranked: pd.DataFrame
    ranking: RankingConfig = field(default_factory=RankingConfig)
    generated: date = field(default_factory=date.today)


def _summary_rows(data: ReportData) -> list[tuple[str, str]]:
    stats = data.collection.stats
    return [
        ("Comparable companies searched", f"{stats.get('companies', 0):,}"),
        (
            "Share filings found (SH01 / CS01 / AR01)",
            f"{stats.get('filings_SH01', 0):,} / {stats.get('filings_CS01', 0):,} / "
            f"{stats.get('filings_AR01', 0):,}",
        ),
        ("Documents read successfully", f"{stats.get('documents_read', 0):,}"),
        (
            "Confirmation statements with no shareholder list (normal when holdings "
            "did not change)",
            f"{stats.get('documents_no_shareholder_list', 0):,}",
        ),
        (
            "Documents with no text (likely scanned, not read)",
            f"{stats.get('documents_without_text', 0):,}",
        ),
        ("Documents read but not understood", f"{stats.get('documents_unparsed', 0):,}"),
        (
            f"Investors ranked (in at least {data.ranking.min_companies} companies)",
            f"{len(data.ranked):,}",
        ),
    ]


def _evidence(data: ReportData) -> pd.DataFrame:
    """Evidence rows for the investors in the ranked table."""

    columns = ["investor", "company_name", "company_number", "source", "date", "evidence", "url"]
    frame = appearances_frame(data.collection.appearances)
    if frame.empty or data.ranked.empty:
        return pd.DataFrame(columns=columns)
    keys = set(frame.loc[frame["investor"].isin(data.ranked["investor"]), "investor_key"])
    evidence = frame[frame["investor_key"].isin(keys)].copy()
    evidence["date"] = evidence["date"].dt.date
    return evidence.sort_values(["investor_key", "company_name", "date"])[columns]


def _rounds_frame(data: ReportData) -> pd.DataFrame:
    rows = [asdict(r) for r in data.collection.rounds]
    columns = ["company_name", "company_number", *ROUNDS_VIEW[1:]]
    return pd.DataFrame(rows, columns=columns).sort_values(["date"], ascending=False)


def write_csvs(data: ReportData, directory: Path) -> list[Path]:
    """Write the ranked list, all evidence and the share allotments as CSV."""

    directory.mkdir(parents=True, exist_ok=True)
    outputs = {
        "ranked_investors.csv": data.ranked,
        "evidence.csv": appearances_frame(data.collection.appearances),
        "share_allotments.csv": _rounds_frame(data),
    }
    paths = []
    for name, frame in outputs.items():
        path = directory / name
        frame.to_csv(path, index=False)
        paths.append(path)
    return paths


def _md_table(frame: pd.DataFrame, columns: list[str], max_rows: int | None = None) -> str:
    if frame.empty:
        return "_None found._\n"
    rows = frame[columns].head(max_rows) if max_rows else frame[columns]
    header = "| " + " | ".join(c.replace("_", " ").capitalize() for c in columns) + " |"
    divider = "|" + "---|" * len(columns)
    lines = [header, divider]
    for _, row in rows.iterrows():
        cells = ["" if pd.isna(v) else str(v).replace("|", "\\|") for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def render_markdown(data: ReportData) -> str:
    """The report as Markdown."""

    r = data.ranking
    summary = "\n".join(f"| {k} | {v} |" for k, v in _summary_rows(data))
    judgement = "\n".join(f"- {line}" for line in JUDGEMENT_CALLS)
    limits = "\n".join(f"- {line}" for line in LIMITATIONS)
    return f"""# {data.title}

Generated {data.generated.isoformat()} from public Companies House filings.

## Summary

| Measure | Value |
|---|---|
{summary}

## Ranked investors

Score = companies + {r.recent_weight} × recent companies (first seen in the last
{r.recent_months} months). *Companies* counts comparable companies where the investor is
listed as a shareholder or person with significant control. Directorships (*board seats*)
are shown for context but do not change the score.

{_md_table(data.ranked, RANKED_VIEW)}
## Evidence for each ranked investor

{_md_table(_evidence(data), EVIDENCE_VIEW)}
## Share allotments stated in SH01 filings

SH01 forms state the shares issued and the price paid, but not who bought them.

{_md_table(_rounds_frame(data), ROUNDS_VIEW, max_rows=50)}
## How to read this report

Every row above is taken from a filing. The tool makes two judgement calls:

{judgement}

## Limitations

{limits}
"""


def _md_inline_to_html(text: str) -> str:
    """Escape text, then turn **bold** and *italic* markers into tags."""

    escaped = html.escape(text)
    parts = escaped.split("**")
    escaped = "".join(f"<strong>{p}</strong>" if i % 2 else p for i, p in enumerate(parts))
    parts = escaped.split("*")
    return "".join(f"<em>{p}</em>" if i % 2 else p for i, p in enumerate(parts))


def render_html(data: ReportData) -> str:
    """The report as a single self-contained HTML page."""

    def table(frame: pd.DataFrame, columns: list[str], link_column: str | None = None) -> str:
        if frame.empty:
            return "<p><em>None found.</em></p>"
        view = frame[columns + ([link_column] if link_column else [])].copy()
        if link_column:
            view["source link"] = [
                f'<a href="{html.escape(u)}">open</a>' if u else "" for u in view[link_column]
            ]
            view = view.drop(columns=[link_column])
        for column in view.columns:
            if column != "source link":
                view[column] = view[column].map(lambda v: "" if pd.isna(v) else html.escape(str(v)))
        return view.to_html(index=False, escape=False, border=0, classes="data")

    r = data.ranking
    summary = "".join(
        f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>"
        for k, v in _summary_rows(data)
    )
    judgement = "".join(f"<li>{_md_inline_to_html(line)}</li>" for line in JUDGEMENT_CALLS)
    limits = "".join(f"<li>{html.escape(line)}</li>" for line in LIMITATIONS)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{html.escape(data.title)}</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 1100px; margin: 2rem auto;
       padding: 0 1rem; color: #1f2328; line-height: 1.45; }}
h1 {{ font-size: 1.6rem; }} h2 {{ margin-top: 2rem; font-size: 1.2rem; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; margin: 0.5rem 0 1rem; }}
th, td {{ border-bottom: 1px solid #d0d7de; padding: 0.35rem 0.5rem; text-align: left;
         vertical-align: top; }}
thead th {{ background: #f6f8fa; }}
.note {{ color: #57606a; }}
</style></head><body>
<h1>{html.escape(data.title)}</h1>
<p class="note">Generated {data.generated.isoformat()} from public Companies House filings.</p>
<h2>Summary</h2><table>{summary}</table>
<h2>Ranked investors</h2>
<p class="note">Score = companies + {r.recent_weight} × recent companies (first seen in the
last {r.recent_months} months). Directorships (board seats) are context only.</p>
{table(data.ranked, RANKED_VIEW)}
<h2>Evidence for each ranked investor</h2>
{table(_evidence(data), EVIDENCE_VIEW, "url")}
<h2>Share allotments stated in SH01 filings</h2>
<p class="note">SH01 forms state the shares issued and the price paid, but not who
bought them.</p>
{table(_rounds_frame(data), ROUNDS_VIEW)}
<h2>How to read this report</h2>
<p>Every row above is taken from a filing. The tool makes two judgement calls:</p>
<ul>{judgement}</ul>
<h2>Limitations</h2>
<ul>{limits}</ul>
</body></html>
"""


def write_report(data: ReportData, directory: Path) -> list[Path]:
    """Write CSVs plus report.md and report.html; return the paths written."""

    paths = write_csvs(data, directory)
    for name, content in (
        ("report.md", render_markdown(data)),
        ("report.html", render_html(data)),
    ):
        path = directory / name
        path.write_text(content, encoding="utf-8")
        paths.append(path)
    logger.info("Wrote %d files to %s", len(paths), directory)
    return paths
