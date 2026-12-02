import pandas as pd

from symsub.cohort import _naics_piece, _sic_piece, base_reports, keep_core


def row(adsh, cik, form, filed, afs="1-LAF"):
    return {"adsh": adsh, "cik": cik, "form": form, "filed": filed, "afs": afs}


def test_base_report_is_first_original_annual_report_filed_in_2022():
    sub = pd.DataFrame(
        [
            row("a1", "1", "10-K", "20211115"),  # filed before the cohort year
            row("a2", "1", "10-K", "20221114"),
            row("a3", "1", "10-K/A", "20220301"),  # amendment, ignored
            row("b1", "2", "10-Q", "20220510"),  # not an annual report
            row("c1", "3", "20-F", "20220420", afs="2-ACC"),
            row("c2", "3", "20-F", "20221201", afs="1-LAF"),  # second report, ignored
        ]
    )
    out = base_reports(sub).set_index("cik")
    assert list(out.index) == ["1", "3"]
    assert out.loc["1", "adsh"] == "a2"
    assert out.loc["3", "afs"] == "2-ACC"


def test_piece_parsers():
    assert _sic_piece("Eating Places (caterers)") == "caterers"
    assert _sic_piece("Steel Works (Including Coke Ovens), and Rolling Mills (coke ovens)") == "coke ovens"
    assert _sic_piece("Real Estate Investment Trusts") is None
    assert _naics_piece("REITs - hybrid or mortgage REITs") == "hybrid or mortgage REITs"
    assert _naics_piece("Soybean Farming") is None


def test_keep_core_drops_named_exceptions_only_when_one_core_exists():
    edges = pd.DataFrame(
        [
            # 3841: one core piece ("except ...") plus named exceptions -> keep core
            ("3841", "332994", "tranquilizer guns"),
            ("3841", "339111", "operating room tables"),
            ("3841", "339112", "except tranquilizer guns and operating room tables"),
            # 5812: every piece is named, no core -> keep all
            ("5812", "711110", "dinner theaters"),
            ("5812", "722110", "full-service restaurants"),
            # unsplit code -> unchanged
            ("2834", "325412", None),
        ],
        columns=["src", "dst", "piece"],
    )
    out = keep_core(edges).groupby("src")["dst"].apply(sorted).to_dict()
    assert out == {"3841": ["339112"], "5812": ["711110", "722110"], "2834": ["325412"]}
