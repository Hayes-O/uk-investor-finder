from investor_finder.filings import (
    has_shareholder_list,
    is_organisation,
    normalise_name,
    parse_cs01_shareholders,
    parse_sh01,
    pdf_to_text,
)


def read(sample_dir, name):
    return (sample_dir / "documents" / name).read_text(encoding="utf-8")


def test_parse_sh01_reads_class_shares_and_price(sample_dir):
    allotments = parse_sh01(read(sample_dir, "t-0001-b.txt"))
    assert len(allotments) == 1  # the statement-of-capital block is ignored
    a = allotments[0]
    assert (a.share_class, a.shares, a.nominal_value, a.amount_paid_per_share, a.currency) == (
        "ORDINARY",
        135000,
        0.001,
        2.5,
        "GBP",
    )


def test_parse_sh01_multiple_classes():
    text = (
        "Shares Allotted\n"
        "Class of Shares: SEED PREFERRED Number allotted 1,000\n"
        "Currency: GBP Nominal value of each share 0.01\nAmount paid: 3.00\n"
        "Class of Shares: ORDINARY Number allotted 50\n"
        "Currency: GBP Nominal value of each share 0.01\nAmount paid: 0.01\n"
        "Statement of Capital\n"
    )
    result = parse_sh01(text)
    assert [(a.share_class, a.shares) for a in result] == [
        ("SEED PREFERRED", 1000),
        ("ORDINARY", 50),
    ]


def test_parse_cs01_shareholders_skips_zero_holdings(sample_dir):
    holdings = parse_cs01_shareholders(read(sample_dir, "t-0002-a.txt"))
    assert [(h.name, h.shares) for h in holdings] == [
        ("CASEY TEMPLATE", 500000),
        ("NORTHBANK SEED FUND LP", 250000),
        ("AVERY EXAMPLE", 30000),
    ]
    assert holdings[1].share_class == "A ORDINARY"


def test_empty_text_returns_nothing(sample_dir):
    assert parse_sh01("") == []
    assert parse_cs01_shareholders(read(sample_dir, "t-0004-b.txt")) == []


def test_pdf_to_text_handles_missing_and_invalid_input():
    assert pdf_to_text(None) == ""
    assert pdf_to_text(b"not a pdf") == ""


def test_normalise_name_removes_titles_and_punctuation():
    assert normalise_name("Dr. Avery  Example") == "AVERY EXAMPLE"
    assert normalise_name("AVERY EXAMPLE") == "AVERY EXAMPLE"


def test_normalise_name_drops_legal_suffixes():
    assert normalise_name("Example Ventures LLP") == normalise_name("Example Ventures")
    assert normalise_name("LTD") == "LTD"  # never reduced to an empty key


def test_is_organisation():
    assert is_organisation("NORTHBANK SEED FUND LP")
    assert is_organisation("Harbourlight Ventures LLP")
    assert is_organisation("Kestrel Angels")
    assert not is_organisation("Avery Example")


def test_cs01_name_on_same_line_or_broken_lines():
    same_line = (
        "Shareholding 1: 100 ORDINARY shares held as at the date of this confirmation "
        "statement Name: JANE EXAMPLE\n"
    )
    broken = (
        "Shareholding 1: 1,000 A ORDINARY shares held as at the date of\n"
        "this confirmation statement\nName: EXAMPLE CAPITAL LLP\n"
    )
    spaced = "Shareholding 2 :\n250\nORDINARY\nshares held as at the date\nName: SAM SAMPLE\n"
    assert parse_cs01_shareholders(same_line)[0].name == "JANE EXAMPLE"
    assert parse_cs01_shareholders(broken)[0].shares == 1000
    assert parse_cs01_shareholders(broken)[0].share_class == "A ORDINARY"
    assert parse_cs01_shareholders(spaced)[0].name == "SAM SAMPLE"


def test_cs01_entry_without_name_does_not_borrow_the_next_name():
    text = (
        "Shareholding 1: 10 ORDINARY shares transferred on 2024-01-01\n"
        "Shareholding 2: 50 ORDINARY shares held as at the date of this statement\n"
        "Name: RILEY DUMMY\n"
    )
    holdings = parse_cs01_shareholders(text)
    assert [(h.shares, h.name) for h in holdings] == [(50, "RILEY DUMMY")]


def test_has_shareholder_list():
    assert has_shareholder_list("Shareholding 1: 5 ORDINARY shares held")
    assert not has_shareholder_list("Confirmation statement. No updates to shareholders.")
