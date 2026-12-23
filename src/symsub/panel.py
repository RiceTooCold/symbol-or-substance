"""Build the firm-year panel from the full LLM labels.

Inputs (same layout as the Drive):
  data/classification/full/luna-v7/labels-forced.csv
  data/classification/full/muse-v7/labels.csv
  data/classification/full/qwen4-think-v7/labels.csv
  data/classification/full/corpus/passage_filings.csv   every report FY2019-FY2025, with the keyword hit
  data/cohort/cohort.csv                                firms and rings

Outputs (data/panel/):
  passage_labels.csv       one row per labelled passage: section, each model's main label and
                           content type, and the label and content type used
  firm_year.csv            one row per FY2022-FY2025 report: passage counts by label and the substantive share Q
  firm_year_breakdown.csv  the same counts split by section and by content type, one row per report and
                           value that has at least one passage (a missing row means zero)
  firms.csv                one row per cohort firm: ring and the first FY of each kind of disclosure

The main label is the substance of an ai_claim (substantive or symbolic), otherwise the category
(ai_mention or not_ai). By default the label used is the majority of the three models: a label at
least two of them give. A passage where all three differ gets no label and is counted in
n_no_majority. The content type of a passage whose label is substantive or symbolic is likewise the
one at least two models give; otherwise it is no_majority. Passages longer than the full-run limit
were never sent to the models; they are counted in n_excluded.

Run: uv run python -m symsub.panel [--labels majority|luna|muse|qwen4]
"""

import argparse
from pathlib import Path

import pandas as pd

DATA_DIR = Path("data")
FULL_DIR = DATA_DIR / "classification" / "full"
MODEL_LABELS = {
    "luna": FULL_DIR / "luna-v7" / "labels-forced.csv",
    "muse": FULL_DIR / "muse-v7" / "labels.csv",
    "qwen4": FULL_DIR / "qwen4-think-v7" / "labels.csv",
}
PASSAGE_FILINGS_CSV = FULL_DIR / "corpus" / "passage_filings.csv"
COHORT_CSV = DATA_DIR / "cohort" / "cohort.csv"
OUT_DIR = DATA_DIR / "panel"

MAIN_LABELS = ["substantive", "symbolic", "ai_mention", "not_ai"]
CLAIM_LABELS = ["substantive", "symbolic"]
CONTENT_TYPES = ["product", "internal_process", "governance", "risk", "investment_strategy"]
SECTIONS = ["business", "risk_factors", "cybersecurity", "mdna", "other"]
NO_MAJORITY = "no_majority"
LABEL_SOURCES = ["majority", *MODEL_LABELS]


# --- pure rules (tested) ---------------------------------------------------


def main_label(labels: pd.DataFrame) -> pd.Series:
    """substance for an ai_claim, otherwise the category."""
    claim = labels["category"] == "ai_claim"
    out = labels["category"].where(~claim, labels["substance"])
    bad = ~out.isin(MAIN_LABELS)
    if bad.any():
        raise ValueError(f"unexpected labels for {labels.loc[bad, 'passage_id'].head().tolist()}")
    return out


def majority(models: pd.DataFrame) -> pd.Series:
    """Per row, the value given by at least two of the model columns; missing when none is.

    Missing values are not votes, so a content type needs two models that both made a claim.
    """

    def pick(row: pd.Series):
        counts = row.value_counts()
        return counts.index[0] if len(counts) and counts.iloc[0] >= 2 else pd.NA

    return models.apply(pick, axis=1).astype("string")


def choose(passages: pd.DataFrame, source: str) -> pd.DataFrame:
    """Add the label and content type used. passages has, per model, <model> and ct_<model> columns."""
    out = passages.copy()
    models = list(MODEL_LABELS)
    if source == "majority":
        out["label"] = majority(out[models])
        content_type = majority(out[[f"ct_{m}" for m in models]])
    else:
        out["label"] = out[source].astype("string")
        content_type = out[f"ct_{source}"].astype("string")
    is_claim = out["label"].isin(CLAIM_LABELS)
    out["content_type"] = content_type.where(is_claim).where(~is_claim | content_type.notna(), NO_MAJORITY)
    out["label_source"] = source
    return out


def accession_of(passage_id: pd.Series) -> pd.Series:
    """Passage ids are the accession number plus a 5-digit paragraph index."""
    return passage_id.str.rsplit("-", n=1).str[0]


def label_counts(p: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Passage counts by label for each group of keys, one n_<label> column per label."""
    counts = pd.crosstab([p[k] for k in keys], p["label"].fillna(NO_MAJORITY))
    counts = counts.reindex(columns=[*MAIN_LABELS, NO_MAJORITY], fill_value=0)
    counts.columns = [f"n_{c}" for c in counts.columns]
    return counts


def add_shares(out: pd.DataFrame) -> pd.DataFrame:
    """n_claim and the substantive share Q, missing when there is no AI claim."""
    out["n_claim"] = out["n_substantive"] + out["n_symbolic"]
    out["q"] = out["n_substantive"] / out["n_claim"].where(out["n_claim"] > 0)
    return out


def main_reports(passages: pd.DataFrame, reports: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The main-period reports, and the passages with their accession; every passage must belong to one."""
    main = reports[reports["period"] == "main"].copy()
    p = passages.assign(accession=accession_of(passages["passage_id"]))
    unknown = ~p["accession"].isin(main["accession"])
    if unknown.any():
        raise ValueError(f"passages from reports outside the main period: {p.loc[unknown, 'passage_id'].head().tolist()}")
    return main, p


def firm_year(passages: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """One row per main-period report, with passage counts by label and the substantive share.

    passages: passage_id, label (missing when the models have no majority).
    reports: passage_filings rows (cik, fy, period, form, accession, n_ai_units, ai_hit).
    """
    main, p = main_reports(passages, reports)
    counts = label_counts(p, ["accession"])
    labelled = p.groupby("accession").size().rename("n_labelled")

    out = main[["cik", "fy", "form", "accession", "n_ai_units", "ai_hit"]].merge(
        counts, left_on="accession", right_index=True, how="left"
    ).merge(labelled, left_on="accession", right_index=True, how="left")
    count_cols = [*counts.columns, "n_labelled"]
    out[count_cols] = out[count_cols].fillna(0).astype(int)
    out["n_excluded"] = out["n_ai_units"] - out["n_labelled"]
    if (out["n_excluded"] < 0).any():
        raise ValueError("more labelled passages than AI passages in a report")
    out = add_shares(out.drop(columns="n_labelled"))
    broad = out["n_claim"] + out["n_ai_mention"]
    out["q_mention_as_symbolic"] = out["n_substantive"] / broad.where(broad > 0)
    for kind in ["claim", "symbolic", "substantive"]:
        out[f"has_{kind}"] = out[f"n_{kind}"] > 0
    return out.sort_values(["cik", "fy"], ignore_index=True)


def breakdown(passages: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """Label counts per report split by section (all passages) and by content type (claims only).

    passages: passage_id, label, section, content_type. Long format: breakdown is section or
    content_type, value is the section or content type; only combinations with a passage appear.
    """
    main, p = main_reports(passages, reports)
    bad = ~p["section"].isin(SECTIONS)
    if bad.any():
        raise ValueError(f"unexpected sections for {p.loc[bad, 'passage_id'].head().tolist()}")
    claims = p[p["label"].isin(CLAIM_LABELS)]
    bad = ~claims["content_type"].isin([*CONTENT_TYPES, NO_MAJORITY])
    if bad.any():
        raise ValueError(f"unexpected content types for {claims.loc[bad, 'passage_id'].head().tolist()}")

    parts = []
    for name, rows in [("section", p), ("content_type", claims)]:
        counts = label_counts(rows, ["accession", name]).reset_index().rename(columns={name: "value"})
        parts.append(counts.assign(breakdown=name))
    out = pd.concat(parts, ignore_index=True)
    out = main[["cik", "fy", "accession"]].merge(out, on="accession", validate="1:m")
    out = add_shares(out)
    first = ["cik", "fy", "accession", "breakdown", "value"]
    return out[first + [c for c in out if c not in first]].sort_values(first, ignore_index=True)


def firms(panel: pd.DataFrame, reports: pd.DataFrame, cohort: pd.DataFrame) -> pd.DataFrame:
    """One row per cohort firm: ring, report coverage and the first FY of each kind of disclosure.

    first_keyword_fy uses the keyword hit over FY2019-FY2025; the others use labels, FY2022-FY2025 only,
    so a firm that already disclosed before FY2022 shows FY2022.
    """
    out = cohort[["cik", "name", "sic", "ring", "ring_basis"]].set_index("cik")
    out["n_reports"] = panel.groupby("cik").size()
    out["n_history_reports"] = reports[reports["period"] == "history"].groupby("cik").size()
    out["first_keyword_fy"] = reports[reports["ai_hit"]].groupby("cik")["fy"].min()
    for kind in ["claim", "symbolic", "substantive"]:
        out[f"first_{kind}_fy"] = panel[panel[f"has_{kind}"]].groupby("cik")["fy"].min()
    for col in ["n_reports", "n_history_reports"]:
        out[col] = out[col].fillna(0).astype(int)
    for col in [c for c in out if c.startswith("first_")]:
        out[col] = out[col].astype("Int64")
    return out.reset_index()


# --- I/O ---------------------------------------------------------------------


def read_labels() -> pd.DataFrame:
    """Section plus each model's main label and content type, one row per passage."""
    merged = None
    for name, path in MODEL_LABELS.items():
        d = pd.read_csv(path, usecols=["passage_id", "section", "category", "substance", "content_type"],
                        dtype=str, keep_default_na=False)
        d = pd.DataFrame({
            "passage_id": d["passage_id"],
            "section": d["section"],
            name: main_label(d),
            f"ct_{name}": d["content_type"].replace("", pd.NA),
        })
        if merged is None:
            merged = d
            continue
        merged = merged.merge(d, on="passage_id", how="outer", validate="1:1", suffixes=("", "_other"))
        if not merged["section"].equals(merged["section_other"]):
            raise ValueError(f"{name} gives a different section for some passages")
        merged = merged.drop(columns="section_other")
    missing = merged[list(MODEL_LABELS)].isna().any(axis=1)
    if missing.any():
        raise ValueError(f"{missing.sum()} passages lack a label from some model")
    return merged


def read_reports() -> pd.DataFrame:
    reports = pd.read_csv(PASSAGE_FILINGS_CSV, dtype=str)
    reports["fy"] = reports["fy"].astype(int)
    reports["n_ai_units"] = reports["n_ai_units"].astype(int)
    reports["ai_hit"] = reports["ai_hit"].map({"True": True, "False": False})
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels", choices=LABEL_SOURCES, default="majority", help="label used in the panel")
    args = parser.parse_args()

    passages = choose(read_labels(), args.labels)
    reports = read_reports()
    cohort = pd.read_csv(COHORT_CSV, dtype=str)
    rings = cohort[["cik", "ring"]]

    panel = firm_year(passages[["passage_id", "label"]], reports)
    panel = panel.merge(rings, on="cik", how="left", validate="m:1")
    if panel["ring"].isna().any():
        raise ValueError("reports from firms outside the cohort")
    panel.insert(0, "label_source", args.labels)
    parts = breakdown(passages[["passage_id", "label", "section", "content_type"]], reports)
    parts = parts.merge(rings, on="cik", how="left", validate="m:1")
    parts.insert(0, "label_source", args.labels)
    firm_table = firms(panel, reports, cohort)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    passages.to_csv(OUT_DIR / "passage_labels.csv", index=False)
    panel.to_csv(OUT_DIR / "firm_year.csv", index=False)
    parts.to_csv(OUT_DIR / "firm_year_breakdown.csv", index=False)
    firm_table.to_csv(OUT_DIR / "firms.csv", index=False)

    claims = passages["label"].isin(CLAIM_LABELS)
    print(f"labels: {args.labels}; passages {len(passages):,}, no majority label {passages['label'].isna().sum():,}, "
          f"claims without a majority content type {(passages.loc[claims, 'content_type'] == NO_MAJORITY).sum():,}")
    print(f"firm-years {len(panel):,} ({(panel['n_claim'] > 0).sum():,} with an AI claim); firms {len(firm_table):,}")
    print(f"wrote {OUT_DIR}/passage_labels.csv, firm_year.csv, firm_year_breakdown.csv, firms.csv")


if __name__ == "__main__":
    main()
