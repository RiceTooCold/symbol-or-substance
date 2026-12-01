import pandas as pd

from symsub.cohort import base_reports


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
