import pandas as pd

from symsub.corpus import fiscal_year, parse_index, select_annual_reports, wanted


def test_fiscal_year_follows_compustat():
    assert fiscal_year("2023-01-31") == 2022  # Walmart: ends January -> previous year
    assert fiscal_year("2022-05-31") == 2021
    assert fiscal_year("2022-06-30") == 2022  # Microsoft: ends June -> same year
    assert fiscal_year("2022-12-31") == 2022


def test_fiscal_year_first_week_counts_as_previous_month():
    # Cal-Maine's 52/53-week years drift across the May/June boundary
    assert [fiscal_year(d) for d in ["2022-05-28", "2023-06-03", "2024-06-01", "2025-05-31"]] == [2021, 2022, 2023, 2024]
    assert fiscal_year("2023-01-01") == 2022  # retailer ending first week of January -> December 2022
    assert fiscal_year("2023-07-01") == 2023  # first week of July -> June, still the same year


def filing(acc, form, filed, report, cik="1"):
    return {
        "cik": cik, "accessionNumber": acc, "form": form, "filingDate": filed,
        "reportDate": report, "primaryDocument": f"{acc}.htm",
    }


def test_select_annual_reports():
    df = pd.DataFrame(
        [
            filing("a", "10-K", "2023-02-20", "2022-12-31"),
            filing("b", "10-K/A", "2023-04-01", "2022-12-31"),  # amendment, ignored
            filing("c", "10-KT", "2023-09-01", "2023-06-30"),  # transition report
            filing("d", "10-K", "2024-02-20", "2023-12-31"),  # same FY2023, filed later -> kept
            filing("e", "10-Q", "2023-05-01", "2023-03-31"),  # not annual
            filing("f", "10-K", "2019-03-01", "2018-12-31"),  # FY2018, before the window
            filing("g", "20-F", "2020-04-30", "2019-12-31", cik="2"),
        ]
    )
    out = select_annual_reports(df).set_index(["cik", "fy"])
    assert out["accession"].to_dict() == {("1", 2022): "a", ("1", 2023): "d", ("2", 2019): "g"}
    assert out.loc[("2", 2019), "period"] == "history"
    assert out.loc[("1", 2022), "period"] == "main"


def test_wanted_documents():
    assert wanted("10-K", "10-K")
    assert wanted("10-K", "EX-13.1")
    assert not wanted("10-K", "EX-21")
    assert not wanted("10-K", "EX-31.1")
    assert wanted("40-F", "EX-99.1")
    assert wanted("40-F", "EX-1") and wanted("40-F", "EX-3")  # Colliers puts AIF, statements, MD&A here
    assert not wanted("40-F", "EX-23") and not wanted("40-F", "EX-31")
    assert not wanted("10-K", "EX-1")
    assert wanted("20-F", "20-F")
    assert not wanted("20-F", "EX-99.1")


def test_parse_index_strips_ixbrl_tag():
    html = b"""<table>
    <tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th></tr>
    <tr><td>1</td><td>10-K</td><td>msft-20250630.htm iXBRL</td><td>10-K</td><td>8585501</td></tr>
    <tr><td>2</td><td>EX-21</td><td>msft-ex21.htm</td><td>EX-21</td><td>16166</td></tr>
    <tr><td></td><td>Complete submission text file</td><td>0001.txt</td><td></td><td>36328553</td></tr>
    </table>"""
    out = parse_index(html)
    assert out["document"].tolist() == ["msft-20250630.htm", "msft-ex21.htm"]
    assert out["type"].tolist() == ["10-K", "EX-21"]
