import pandas as pd
import pytest

from symsub.cohort import _naics_piece, _sic_piece, base_reports, keep_core, parent_candidates, assign_ring, assign_no_sic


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


def test_parent_candidates_walks_up_to_the_two_digit_group():
    cand = pd.Series(
        {"7371": ["62-63"], "7372": ["58-60"], "5511": ["45-47"], "6141": ["64-66"]}
    )
    assert parent_candidates("7370", cand) == ("737", ["58-60", "62-63"])
    assert parent_candidates("5500", cand) == ("55", ["45-47"])  # 550x missing, falls back to 55xx
    assert parent_candidates("6199", cand) == ("61", ["64-66"])  # SEC code outside SIC 1987
    assert parent_candidates("9995", cand) == (None, None)


def test_assign_ring():
    assert assign_ring("3674", "26") == (0, "ring0_list")  # ring 0 list wins over OECD sector
    assert assign_ring("6021", "64-66") == (1, "oecd_sector")  # finance: high
    assert assign_ring("2834", "21") == (2, "oecd_sector")  # pharma: medium-low
    assert assign_ring("7011", "16-18; 58-60") == (1, "candidates_same_ring")
    assert assign_ring("6798", "64-66; 68") == (2, "primary_sector")  # REITs: real estate
    assert assign_ring("7389", "10-12; 62-63; 77-82") == (1, "primary_sector")
    assert assign_ring("6799", "64-66; 68") == (None, "pending")  # spans rings, no primary sector
    assert assign_ring("9999", None) == (None, "no_sector")
    with pytest.raises(ValueError):
        assign_ring("6798", "64-66; 49-53")  # primary sector must be a candidate


def test_assign_no_sic():
    cohort = pd.DataFrame(
        {
            "cik": ["1476765", "999", "1"],
            "sic": [None, None, "6798"],
            "oecd_sector": [None, None, None],
            "ring": pd.array([None, None, 2], dtype="Int64"),
            "ring_basis": ["no_sic", "no_sic", "primary_sector"],
        }
    )
    out = assign_no_sic(cohort)
    assert out.loc[0, ["oecd_sector", "ring", "ring_basis"]].tolist() == ["64-66", 1, "no_sic_sector"]
    assert pd.isna(out.loc[1, "ring"]) and out.loc[1, "ring_basis"] == "no_sic"  # not listed: stays blank
    assert out.loc[2, "ring_basis"] == "primary_sector"  # firms with a SIC untouched
