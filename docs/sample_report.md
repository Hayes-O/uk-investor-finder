# Investor report: demo with fictional sample data

Generated 2026-12-10 from public Companies House filings.

## Summary

| Measure | Value |
|---|---|
| Comparable companies searched | 5 |
| Share filings found (SH01 / CS01 / AR01) | 2 / 6 / 0 |
| Documents read successfully | 7 |
| Confirmation statements with no shareholder list (normal when holdings did not change) | 0 |
| Documents with no text (likely scanned, not read) | 1 |
| Documents read but not understood | 0 |
| Investors ranked (in at least 2 companies) | 4 |

## Ranked investors

Score = companies + 0.5 × recent companies (first seen in the last
24 months). *Companies* counts comparable companies where the investor is
listed as a shareholder or person with significant control. Directorships (*board seats*)
are shown for context but do not change the score.

| Rank | Investor | Type | Score | Companies | Recent companies | First seen | Last seen | Board seats | Linked companies |
|---|---|---|---|---|---|---|---|---|---|
| 1 | AVERY EXAMPLE | person | 4.5 | 3 | 3 | 2025-02-15 | 2025-07-01 | 0 | BRIGHTPATH LEARNING LTD; QUILLWORKS EDUCATION LTD; TUTORLY LABS LTD |
| 2 | HARBOURLIGHT VENTURES LLP | organisation | 4.5 | 3 | 3 | 2025-02-15 | 2025-05-09 | 0 | BRIGHTPATH LEARNING LTD; LANTERN CLASSROOM LTD; TUTORLY LABS LTD |
| 3 | NORTHBANK SEED FUND LP | organisation | 3.5 | 3 | 1 | 2023-09-14 | 2025-07-01 | 0 | BRIGHTPATH LEARNING LTD; CHALKLINE ANALYTICS LTD; QUILLWORKS EDUCATION LTD |
| 4 | MORGAN PLACEHOLDER | person | 2.5 | 2 | 1 | 2021-02-15 | 2025-03-12 | 2 | BRIGHTPATH LEARNING LTD; TUTORLY LABS LTD |

## Evidence for each ranked investor

| Investor | Company name | Source | Date | Evidence |
|---|---|---|---|---|
| AVERY EXAMPLE | BRIGHTPATH LEARNING LTD | shareholder | 2025-03-12 | CS01 2025-03-12: 40,000 ORDINARY shares |
| AVERY EXAMPLE | QUILLWORKS EDUCATION LTD | shareholder | 2025-07-01 | CS01 2025-07-01: 30,000 A ORDINARY shares |
| DR. AVERY EXAMPLE | TUTORLY LABS LTD | shareholder | 2025-02-15 | CS01 2025-02-15: 20,000 PREFERRED shares |
| HARBOURLIGHT VENTURES LLP | BRIGHTPATH LEARNING LTD | shareholder | 2025-03-12 | CS01 2025-03-12: 15,000 ORDINARY shares |
| HARBOURLIGHT VENTURES LLP | LANTERN CLASSROOM LTD | shareholder | 2025-05-09 | CS01 2025-05-09: 50,000 ORDINARY shares |
| HARBOURLIGHT VENTURES LLP | TUTORLY LABS LTD | shareholder | 2025-02-15 | CS01 2025-02-15: 120,000 PREFERRED shares |
| Morgan PLACEHOLDER | BRIGHTPATH LEARNING LTD | officer | 2019-03-12 | Director |
| MORGAN PLACEHOLDER | BRIGHTPATH LEARNING LTD | shareholder | 2025-03-12 | CS01 2025-03-12: 600,000 ORDINARY shares |
| Ms Morgan Placeholder | TUTORLY LABS LTD | psc | 2021-02-15 | Person with significant control (25%+) |
| Morgan PLACEHOLDER | TUTORLY LABS LTD | officer | 2021-02-15 | Director |
| MORGAN PLACEHOLDER | TUTORLY LABS LTD | shareholder | 2025-02-15 | CS01 2025-02-15: 900,000 ORDINARY shares |
| NORTHBANK SEED FUND LP | BRIGHTPATH LEARNING LTD | shareholder | 2025-03-12 | CS01 2025-03-12: 80,000 ORDINARY shares |
| NORTHBANK SEED FUND LP | CHALKLINE ANALYTICS LTD | shareholder | 2024-11-20 | CS01 2024-11-20: 60,000 ORDINARY shares |
| NORTHBANK SEED FUND LP | QUILLWORKS EDUCATION LTD | psc | 2023-09-14 | Person with significant control (25%+) |
| NORTHBANK SEED FUND LP | QUILLWORKS EDUCATION LTD | shareholder | 2025-07-01 | CS01 2025-07-01: 250,000 A ORDINARY shares |

## Share allotments stated in SH01 filings

SH01 forms state the shares issued and the price paid, but not who bought them.

| Company name | Date | Share class | Shares | Amount paid per share | Currency |
|---|---|---|---|---|---|
| BRIGHTPATH LEARNING LTD | 2024-06-01 | ORDINARY | 135000 | 2.5 | GBP |
| QUILLWORKS EDUCATION LTD | 2023-09-14 | A ORDINARY | 280000 | 1.2 | GBP |

## How to read this report

Every row above is taken from a filing. The tool makes two judgement calls:

- **Person or organisation.** The *type* column is decided from words in the name (for example LLP, Fund, Ventures, Limited). An unusually named company may be labelled as a person.
- **Name matching.** Names are compared after removing titles, punctuation and legal endings (LTD, LLP...), so "Dr Jane Example" and "JANE EXAMPLE" count as one investor. Two different people with the same name would be merged, and spelling variants of one investor appear separately.

## Limitations

- Scanned paper filings have no text layer and are counted above, not read.
- Holdings held through nominees appear under the nominee's name.
- Persons with significant control are generally only holders of 25% or more.
- Confirmation statements only list shareholders yearly, and often only on change, so recent investors may not show yet.
