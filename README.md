# UK Investor Finder

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![secret scan](../../actions/workflows/gitleaks.yml/badge.svg)](../../actions/workflows/gitleaks.yml)

A command-line tool that finds **likely investors for a UK startup in any sector**, using
only free public Companies House data.

![Sample report made from fictional data](docs/sample_report.png)

## The problem

A founder raising a round usually starts with a blank spreadsheet. Paid databases are
expensive. Yet much of the useful evidence is public: when a UK company issues shares,
it files a form with Companies House. Its yearly confirmation statement lists who holds
the shares. Investors who have backed several similar companies are good people to
contact first.

Gathering that by hand means opening hundreds of filings. This tool does it in one run:

1. **Finds comparable companies.** It searches Companies House by SIC code and/or
   keyword, with filters set in a config file.
2. **Reads their filings.** It reads share allotments (SH01), confirmation statements
   (CS01/AR01), persons with significant control (PSC) and officers.
3. **Ranks investors** who appear across several of those companies, by how many
   companies they appear in and how recently.
4. **Writes a report** (CSV, Markdown and HTML). Every row links back to the filing it
   came from.

## How it works

```mermaid
flowchart LR
    CFG[config.toml<br/>sector, filters] --> SEARCH
    subgraph Companies House API
        SEARCH[Search companies<br/>SIC codes / keywords] --> FILINGS[Filing history<br/>SH01, CS01, AR01]
        SEARCH --> PEOPLE[PSCs and officers]
        FILINGS --> DOCS[Document API<br/>PDF text]
    end
    DOCS --> PARSE[Parse shareholders<br/>and allotments]
    PEOPLE --> PARSE
    PARSE --> RANK[Rank investors<br/>pandas]
    RANK --> OUT[output/<br/>CSV + report.md + report.html]
```

Plain-text version:

```
config.toml ─► search companies ─► filing history ─► PDF text ─► parse ─┐
                                └► PSCs / officers ──────────────────────┤
                                                                         ▼
                                                 rank (pandas) ─► CSV + Markdown + HTML
```

### Code layout

| Module | What it does |
|---|---|
| `config.py` | Loads and validates the TOML config (the sector lives only here) |
| `http_client.py` | Rate limiter (600 requests / 5 min), retries with backoff, disk cache |
| `companies_house.py` | Companies House API calls: search, filing history, PSCs, officers, documents |
| `filings.py` | Extracts PDF text; parses SH01 and confirmation-statement shareholdings |
| `collect.py` | Turns filings into "appearances" (investor X appears in company Y because of Z) |
| `ranking.py` | Scores and ranks investors with pandas |
| `report.py` | Writes CSV, Markdown and HTML |
| `cli.py` | The `investor-finder` command |

## Facts and judgement calls

Every row in the report comes from a Companies House filing and links back to it: a
shareholder on a confirmation statement, a person with significant control, or a
director. The tool never estimates amounts invested. SH01 forms state the shares issued
and the price, but not who bought them, so they are shown as allotments, not linked to
investors.

The tool makes two judgement calls, and the report explains both:

- **Person or organisation.** The `type` column is decided from words in the name
  (LLP, Fund, Ventures, Limited...).
- **Name matching.** Names are compared after removing titles, punctuation and legal
  endings, so "Dr Jane Example" and "JANE EXAMPLE" count as one investor.

### Ranking formula

```
score = companies + recent_weight × recent_companies
```

- `companies`: distinct comparable companies where the investor is a shareholder or PSC.
- `recent_companies`: those where the investor first appears within `recent_months`.
- Directorships (`board_seats`) are shown for context only: being a director is not
  proof of investment.
- Investors below `min_companies` are left out.

All three settings live in the config file.

## Setup

Requires Python 3.11 or newer.

```bash
git clone <this repository>
cd uk-investor-finder
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

For live runs, get a free API key from the
[Companies House developer hub](https://developer.company-information.service.gov.uk/).
Then:

```bash
cp .env.example .env               # then put your key in .env
```

`.env` is gitignored. The key is read with python-dotenv and never appears in code.
Each user gets their own free key and makes their own `.env`.

**Windows (PowerShell) notes**

- Activate the virtual environment with `.venv\Scripts\Activate.ps1`.
- If you see "running scripts is disabled on this system", run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.
- Use `copy .env.example .env` in place of `cp`.
- Keep the project outside OneDrive or other synced folders, because `.venv` holds
  thousands of small files.
- Run `.venv\Scripts\Activate.ps1` again each time you open a new PowerShell window.

## Example run with the fictional data

The demo needs no API key and no network. It runs the whole pipeline on made-up records
in `sample_data/`:

```bash
investor-finder demo
```

```
INFO investor_finder.report: Wrote 5 files to output/demo
INFO investor_finder: Wrote output/demo/ranked_investors.csv
INFO investor_finder: Wrote output/demo/evidence.csv
INFO investor_finder: Wrote output/demo/share_allotments.csv
INFO investor_finder: Wrote output/demo/report.md
INFO investor_finder: Wrote output/demo/report.html
```

The full report from that run: [docs/sample_report.md](docs/sample_report.md)
([HTML version](docs/sample_report.html)). An excerpt:

| Rank | Investor | Type | Score | Companies | Recent companies | Board seats |
|---|---|---|---|---|---|---|
| 1 | AVERY EXAMPLE | person | 4.5 | 3 | 3 | 0 |
| 2 | HARBOURLIGHT VENTURES LLP | organisation | 4.5 | 3 | 3 | 0 |
| 3 | NORTHBANK SEED FUND LP | organisation | 3.5 | 3 | 1 | 0 |
| 4 | MORGAN PLACEHOLDER | person | 2.5 | 2 | 1 | 2 |

All names, companies and numbers in `sample_data/` are invented.

## Try it on real data

Add your API key to `.env` (see Setup), then run the ready-made example:

```bash
investor-finder run --config config/example_craft_breweries.toml
```

It asks a real question, "who invests in more than one UK craft brewery?". To answer
it, it checks 150 breweries and every share filing they have made since 2018, which is
several hundred documents. Expect about 10 to 20 minutes, because the tool stays within
the Companies House rate limit. Re-runs are faster because responses are cached. Open
`output/craft_breweries/report.html` to see the result.

## Set up your own search

Copy the template and edit the lines marked `CHANGE` (keywords, optional SIC codes and
how many companies to check):

```bash
cp config/search_template.toml config/my_search.toml        # Windows: copy
investor-finder run --config config/my_search.toml
```

The report goes to `output/my_search/`. Start with 20 companies for a quick test. If few
investors appear, set `min_companies = 1` to see every shareholder found, or raise
`max_companies`.

Other useful options:

```bash
investor-finder -v run --config config/my_search.toml            # debug logging
investor-finder run --config config/my_search.toml --save-text   # keep each filing's text
investor-finder run --keyword bakery --max-companies 20          # quick search, no file
```

Command-line options override the file. `--save-text` writes the text read from every
filing to `document_text/` inside the output folder, so you can check what the parser saw.

Results go to `output/` and API responses are cached in `.cache/`. Both are gitignored.

## Being a good API citizen

- **Rate limit.** Companies House allows 600 requests per 5 minutes. A sliding-window
  limiter keeps under that.
- **Retries.** HTTP 429 and 5xx responses are retried with exponential backoff, and
  `Retry-After` is honoured.
- **Cache.** Responses are cached on disk for 7 days, so a re-run does not repeat calls.

## Tests

```bash
pytest          # 54 tests, all offline: HTTP is mocked, data is fictional
ruff check src tests
```

GitHub Actions runs lint and tests on Python 3.11 to 3.13, and runs
[gitleaks](https://github.com/gitleaks/gitleaks) on every push.

To run gitleaks before each local commit:

```bash
pip install pre-commit
pre-commit install
```

## Limitations

- **Scanned filings are not read.** Older and paper forms have no text layer. They are
  counted in the report ("documents with no text") but skipped, as there is no OCR.
- **Private companies only show shareholders yearly**, on confirmation statements. Many
  only list holders when they change, so a recent investor may not show yet.
- **Nominees and platforms hide the real investor.** Crowdfunding and nominee holdings
  appear under the nominee's name.
- **PSC data only covers large holders**, generally 25% or more.
- **Name matching is simple.** Names are compared after removing titles, punctuation and
  legal suffixes (LTD, LLP...). Different spellings of one investor can appear twice, and
  two different people with the same name would be merged.
- **Most confirmation statements have no shareholder list.** Companies only list
  shareholders in some years (for example when holdings change), so these are counted
  separately and are not an error.
- **The parsers expect the electronic Companies House form layout.** An unusual layout is
  counted as "read but not understood" rather than guessed at.

## Data and terms

This tool uses only public data: the
[Companies House Public Data API](https://developer.company-information.service.gov.uk/)
(Crown copyright, used under the Open Government Licence). It respects the API's rate
limits and terms of use. Shareholder records can name private individuals, so treat
outputs with care under UK GDPR and don't republish them.

No real investor data is included in this repository. `sample_data/` is entirely made
up, and real outputs are written to the gitignored `output/` folder.

## How this was built

I designed the tool, set its requirements and data-safety rules, and directed the build.
The code was written with an AI assistant (Claude); I reviewed, tested and understand all
of it, and the design decisions are mine.

## Licence

MIT. See [LICENSE](LICENSE).
