import pandas as pd
import pytest

from symsub.panel import accession_of, breakdown, choose, firm_year, firms, main_label, majority


def test_main_label_uses_substance_only_for_claims():
    labels = pd.DataFrame(
        {
            "passage_id": ["a", "b", "c", "d"],
            "category": ["ai_claim", "ai_claim", "ai_mention", "not_ai"],
            "substance": ["substantive", "symbolic", "", ""],
        }
    )
    assert main_label(labels).tolist() == ["substantive", "symbolic", "ai_mention", "not_ai"]


def test_main_label_rejects_a_claim_without_substance():
    labels = pd.DataFrame({"passage_id": ["a"], "category": ["ai_claim"], "substance": [""]})
    with pytest.raises(ValueError):
        main_label(labels)


def test_majority_needs_two_of_three():
    models = pd.DataFrame(
        {
            "luna": ["symbolic", "symbolic", "symbolic"],
            "muse": ["symbolic", "substantive", "substantive"],
            "qwen4": ["ai_mention", "symbolic", "ai_mention"],
        }
    )
    out = majority(models)
    assert out.iloc[0] == "symbolic"
    assert out.iloc[1] == "symbolic"
    assert pd.isna(out.iloc[2])


def test_majority_ignores_missing_values():
    models = pd.DataFrame({"a": ["risk", pd.NA, pd.NA], "b": ["risk", "risk", pd.NA], "c": [pd.NA, pd.NA, pd.NA]})
    out = majority(models)
    assert out.iloc[0] == "risk"
    assert pd.isna(out.iloc[1]) and pd.isna(out.iloc[2])


def model_rows():
    return pd.DataFrame(
        {
            "passage_id": ["p1", "p2", "p3", "p4"],
            "section": ["business", "risk_factors", "mdna", "other"],
            "luna": ["substantive", "symbolic", "ai_mention", "symbolic"],
            "muse": ["substantive", "symbolic", "ai_mention", "ai_mention"],
            "qwen4": ["symbolic", "ai_mention", "symbolic", "ai_mention"],
            "ct_luna": ["product", "risk", pd.NA, "risk"],
            "ct_muse": ["product", "governance", pd.NA, pd.NA],
            "ct_qwen4": ["internal_process", pd.NA, "risk", pd.NA],
        }
    )


def test_choose_majority_content_type_only_for_claims():
    out = choose(model_rows(), "majority").set_index("passage_id")
    assert out.loc["p1", "label"] == "substantive" and out.loc["p1", "content_type"] == "product"
    # claim by two models that disagree on the content type
    assert out.loc["p2", "label"] == "symbolic" and out.loc["p2", "content_type"] == "no_majority"
    assert out.loc["p3", "label"] == "ai_mention" and pd.isna(out.loc["p3", "content_type"])
    assert out.loc["p4", "label"] == "ai_mention" and pd.isna(out.loc["p4", "content_type"])


def test_choose_single_model_keeps_its_content_type():
    out = choose(model_rows(), "luna").set_index("passage_id")
    assert out.loc["p2", "content_type"] == "risk"
    assert out.loc["p4", "label"] == "symbolic" and out.loc["p4", "content_type"] == "risk"
    assert (out["label_source"] == "luna").all()


def test_accession_drops_the_paragraph_index():
    ids = pd.Series(["0001564408-25-000019-00408"])
    assert accession_of(ids).tolist() == ["0001564408-25-000019"]


def report(cik, fy, accession, n_ai_units, ai_hit, period="main"):
    return {"cik": cik, "fy": fy, "period": period, "form": "10-K", "accession": accession,
            "n_ai_units": n_ai_units, "ai_hit": ai_hit}


@pytest.fixture
def reports():
    return pd.DataFrame(
        [
            report("1", 2020, "0000000001-21-000001", 1, True, period="history"),
            report("1", 2022, "0000000001-23-000001", 4, True),
            report("1", 2023, "0000000001-24-000001", 0, False),
            report("2", 2022, "0000000002-23-000001", 2, True),
        ]
    )


@pytest.fixture
def passages():
    return pd.DataFrame(
        {
            "passage_id": [
                "0000000001-23-000001-00001",
                "0000000001-23-000001-00002",
                "0000000001-23-000001-00003",
                "0000000002-23-000001-00001",
            ],
            "label": pd.array(["substantive", "symbolic", pd.NA, "ai_mention"], dtype="string"),
        }
    )


def test_firm_year_counts_and_share(reports, passages):
    panel = firm_year(passages, reports).set_index(["cik", "fy"])
    assert len(panel) == 3  # history reports are left out
    a = panel.loc[("1", 2022)]
    assert (a["n_substantive"], a["n_symbolic"], a["n_no_majority"]) == (1, 1, 1)
    assert a["n_excluded"] == 1  # 4 AI passages, 3 labelled
    assert a["q"] == 0.5
    assert a["q_mention_as_symbolic"] == 0.5
    empty = panel.loc[("1", 2023)]
    assert empty["n_claim"] == 0 and pd.isna(empty["q"]) and not empty["has_claim"]
    mention_only = panel.loc[("2", 2022)]
    assert pd.isna(mention_only["q"])
    assert mention_only["q_mention_as_symbolic"] == 0
    assert mention_only["n_excluded"] == 1


def test_firm_year_rejects_passages_outside_the_main_period(reports):
    stray = pd.DataFrame({"passage_id": ["0000000001-21-000001-00001"], "label": ["symbolic"]})
    with pytest.raises(ValueError):
        firm_year(stray, reports)


def test_firms_first_years(reports, passages):
    panel = firm_year(passages, reports)
    cohort = pd.DataFrame(
        {"cik": ["1", "2", "3"], "name": ["A", "B", "C"], "sic": ["7372", "6798", "2834"],
         "ring": ["0", "2", "1"], "ring_basis": ["ring0_list", "primary_sector", "oecd_sector"]}
    )
    out = firms(panel, reports, cohort).set_index("cik")
    assert out.loc["1", "first_keyword_fy"] == 2020
    assert out.loc["1", "first_symbolic_fy"] == 2022
    assert out.loc["1", "first_substantive_fy"] == 2022
    assert pd.isna(out.loc["2", "first_claim_fy"])  # only a mention
    assert out.loc["3", "n_reports"] == 0 and pd.isna(out.loc["3", "first_keyword_fy"])
    assert out.loc["1", "n_history_reports"] == 1


def test_breakdown_by_section_and_content_type(reports, passages):
    p = passages.assign(
        section=["business", "business", "risk_factors", "risk_factors"],
        content_type=pd.array(["product", "risk", pd.NA, pd.NA], dtype="string"),
    )
    out = breakdown(p, reports).set_index(["accession", "breakdown", "value"])
    a = "0000000001-23-000001"
    biz = out.loc[(a, "section", "business")]
    assert (biz["n_substantive"], biz["n_symbolic"], biz["q"]) == (1, 1, 0.5)
    assert out.loc[(a, "section", "risk_factors"), "n_no_majority"] == 1
    assert out.loc[(a, "content_type", "product"), "q"] == 1.0
    assert out.loc[(a, "content_type", "risk"), "q"] == 0.0
    # the mention-only report has a section row but no content-type row
    b = "0000000002-23-000001"
    assert out.loc[(b, "section", "risk_factors"), "n_ai_mention"] == 1
    assert not any(k[0] == b and k[1] == "content_type" for k in out.index)
    # every passage is counted once per breakdown
    sections = out.xs("section", level="breakdown")
    assert sections[["n_substantive", "n_symbolic", "n_ai_mention", "n_not_ai", "n_no_majority"]].sum().sum() == 4


def test_breakdown_rejects_a_claim_without_content_type(reports, passages):
    p = passages.assign(section="business", content_type=pd.array([pd.NA] * 4, dtype="string"))
    with pytest.raises(ValueError):
        breakdown(p, reports)
