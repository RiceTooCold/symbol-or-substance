import pandas as pd

from symsub.corpus import (
    ai_terms,
    assign_sections,
    fiscal_year,
    html_blocks,
    merge_units,
    parse_index,
    select_annual_reports,
    wanted,
)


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


# --- passages ---


def units_of(html: str, form: str = "10-K") -> list:
    blocks = html_blocks(html.encode())
    assign_sections(blocks, form, is_main=True)
    return merge_units(blocks, form)


TEN_K = """<html><body>
<div><span style="font-weight:700">Item 1. Business</span></div>
<div>We sell software.</div>
<div><span style="font-weight:700">Item 1A. Risk Factors</span></div>
<div><span style="font-weight:700;font-style:italic">We may fail to keep pace with AI.</span></div>
<div>Our competitors use machine learning. Our products include the following:</div>
<div style="display:flex"><span>&#8226;</span><div style="display:inline"><span>an AI assistant; and</span></div></div>
<div style="display:flex"><span>&#8226;</span><div style="display:inline"><span>a reporting tool.</span></div></div>
<div>We describe these risks</div>
<div>1</div><div>Table of Contents</div>
<div>in more detail below.</div>
<div>ITEM 1C. CYBERSECURITYWe have a security program.</div>
<div>See Item 7 of this report for our results, which mention AI.</div>
<div><span style="font-weight:700">Item 7. Management's Discussion and Analysis</span></div>
<table><tr><td>&#8226;</td><td>Revenue grew.</td></tr><tr><td>&#8226;</td><td>Costs fell.</td></tr></table>
</body></html>"""


def test_sections_follow_item_headings():
    by_text = {u.text.split("\n")[0][:20]: u.section for u in units_of(TEN_K)}
    assert by_text["We sell software."] == "business"
    assert by_text["We may fail to keep "] == "risk_factors"
    # a heading run into its first paragraph still opens the item; a cross-reference does not
    assert by_text["ITEM 1C. CYBERSECURI"] == "cybersecurity"
    assert by_text["See Item 7 of this r"] == "cybersecurity"
    assert by_text["• Revenue grew."] == "mdna"


def test_heading_joins_paragraph_and_list_joins_lead_in():
    units = units_of(TEN_K)
    risk = next(u for u in units if u.text.startswith("We may fail"))
    assert risk.text == (
        "We may fail to keep pace with AI.\n"
        "Our competitors use machine learning. Our products include the following:\n"
        "•an AI assistant; and\n"  # glyphs and text kept as written
        "•a reporting tool."
    )
    assert risk.kind == "list" and risk.n_items == 2


def test_page_break_rejoins_paragraph_and_drops_page_furniture():
    texts = [u.text for u in units_of(TEN_K)]
    assert "We describe these risks in more detail below." in texts
    assert not any(t in ("1", "Table of Contents") for t in texts)


def test_long_list_keeps_items_apart_with_list_id():
    items = "".join(f"<li>{'x' * 900} item {i};</li>" for i in range(6))
    units = units_of(f"<html><body><p>Item 1. Business</p><p>We offer:</p><ul>{items}</ul></body></html>")
    bullets = [u for u in units if u.kind == "bullet"]
    assert len(bullets) == 6 and len({u.list_id for u in bullets}) == 1
    assert next(u for u in units if u.text == "We offer:").list_id == bullets[0].list_id


def test_20f_risk_factors_and_16k():
    html = """<html><body><p>ITEM 3. KEY INFORMATION</p><p>A. [Reserved]</p><p>D. RISK FACTORS</p><p>Risk text.</p>
    <p>ITEM 4. INFORMATION ON THE COMPANY</p><p>Business text.</p><p>ITEM 4A. UNRESOLVED STAFF COMMENTS</p><p>None.</p>
    <p>ITEM 5. OPERATING AND FINANCIAL REVIEW</p><p>Results text.</p><p>Item 16.K Cybersecurity</p><p>Cyber text.</p></body></html>"""
    sections = {u.text: u.section for u in units_of(html, "20-F")}
    assert sections["Risk text."] == "risk_factors"
    assert sections["Business text."] == "business"
    assert sections["None."] == "other"
    assert sections["Results text."] == "mdna"
    assert sections["Cyber text."] == "cybersecurity"


def test_named_sections_for_40f_exhibits():
    aif = """<html><body><p><b>Annual Information Form</b></p><p><b>CORPORATE STRUCTURE</b></p><p>Structure text.</p>
    <p><b>NARRATIVE DESCRIPTION OF SUNCOR’S BUSINESSES</b></p><p>Business text.</p><p><b>Cybersecurity</b></p>
    <p>Still business.</p><p><b>RISK FACTORS</b></p><p>Risk text.</p><p><b>DIVIDENDS</b></p><p>Dividend text.</p></body></html>"""
    blocks = html_blocks(aif.encode())
    assert assign_sections(blocks, "40-F", is_main=False) == "named"
    sections = {b.text: b.section for b in blocks}
    assert sections["Structure text."] == "other"
    assert sections["Business text."] == "business"
    assert sections["Still business."] == "business"  # sub-headings do not switch the section
    assert sections["Risk text."] == "risk_factors"
    assert sections["Dividend text."] == "other"

    mdna = html_blocks(b"<html><body><p>MANAGEMENT'S DISCUSSION</p><p>AND ANALYSIS</p><p>Results text.</p></body></html>")
    assign_sections(mdna, "40-F", is_main=False)
    assert mdna[-1].section == "mdna"


def test_decode_html():
    raw = b"<DOCUMENT>\n<TYPE>EX-99.3\n<TEXT>\n<html><body><p>One.</p><p>Two.</p></body></html>\n</TEXT>\n</DOCUMENT>"
    assert [b.text for b in html_blocks(raw)] == ["One.", "Two."]
    xml = '<?xml version="1.0" encoding="utf-8"?><html><body><p>Suncor’s AI</p></body></html>'.encode()
    assert html_blocks(xml)[0].text == "Suncor’s AI"
    assert html_blocks("<p>Suncor’s AI</p>".encode("cp1252"))[0].text == "Suncor’s AI"


def test_ai_dictionary():
    assert ai_terms("We use artificial intelligence (“AI”) and A.I. tools.") == ["artificial intelligence", "AI"]
    assert ai_terms("AI-powered chatbots and GenAI") == ["AI", "GenAI", "chatbot"]
    assert ai_terms("Our LLM-based assistant uses large language models.") == ["large language model", "LLM"]
    assert ai_terms("AI/ML platforms") == ["AI", "ML"]
    # abbreviations: case, word boundaries and dots keep out common false hits
    assert ai_terms("He SAID the AIG policy was reviewed; she holds an LL.M. degree.") == []
    assert ai_terms("A 500 ml bottle; said ai; Mail") == []
    assert ai_terms("robotic process automation and autonomous haulage algorithms") == []
