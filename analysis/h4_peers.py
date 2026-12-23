"""H4: earlier disclosure by industry peers is more strongly associated with a firm's first symbolic
disclosure than with its first substantive one.

For each kind of disclosure, a discrete-time logit hazard for FY2023-FY2025 on firms that file that FY
and have not yet made that kind of disclosure:

  logit(h_it) = a + b * P_i,t-1 + ring + form + log total assets + other kind already made + year

P is the share of the other cohort firms in the same SIC 2-digit industry that had made that kind of
disclosure by the year before, in units of ten percentage points. Form and total assets come from the
2022 baseline report. Industries with fewer than six cohort firms are left out. Standard errors are
clustered by industry. The two models are stacked with every coefficient free to differ, so the
difference b(symbolic) - b(substantive) has a clustered interval of its own.

H4 is supported only if that difference is positive and the placebo does not account for it. All
estimates are associations: peer influence cannot be told apart from shocks an industry shares.

This script was written from the method section of the report after the results were known, because the
script behind the report's own H4 numbers was never committed. See results/README.md for how close the
two are.

Variants:
  main                as above
  no_size             without total assets
  sic3_peers          peers and clusters by SIC 3-digit industry
  drop_top_sic2       each ring without its largest SIC 2-digit industry (by cohort firms)
  10k_only            firms whose FY2022-FY2025 reports are all 10-K or 10-KT
  no_risk_factors     first disclosures counted only outside the risk-factor section
  placebo_new         adds the share of peers that first disclose in the following FY (FY2023-FY2024)
  placebo_cumulative  adds the share of peers that have disclosed by the following FY (FY2023-FY2024)
  early_interest      adds the share of peers with an AI keyword hit by FY2021
  labels_luna, labels_muse, labels_qwen4
                      first disclosures from a single model's labels

Reads data/panel/ (uv run python -m symsub.panel) and data/cohort/total_assets.csv
(uv run python -m symsub.firm_size), and writes data/analysis/h4/:
  coefficients.csv  peer coefficients (and the added term) by variant and kind, and their difference
  probability.csv   main model: change in predicted probability for ten more points of peer share,
                    with intervals from resampling industries
  h4_peers.png      peer coefficients by variant

Run: uv run python analysis/h4_peers.py [--reps 1000]
"""

import argparse
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

PANEL_DIR = Path("data/panel")
ASSETS_CSV = Path("data/cohort/total_assets.csv")
COHORT_CSV = Path("data/cohort/cohort.csv")
OUT_DIR = Path("data/analysis/h4")
KINDS = ["symbolic", "substantive"]
MODELS = ["luna", "muse", "qwen4"]
FYS = [2023, 2024, 2025]
PLACEBO_FYS = FYS[:-1]  # FY2025 has no following year
MIN_FIRMS = 6
SEED = 20261221
NEVER = 9999


# --- data -------------------------------------------------------------------


def peer_share(industry: pd.Series, event: pd.Series) -> pd.Series:
    """Share of the other firms in the same industry for which event is true."""
    event = event.astype(float)
    total = event.groupby(industry).transform("sum")
    size = event.groupby(industry).transform("size")
    return (total - event) / (size - 1)


def load_firms() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """One row per cohort firm with first years and baseline controls, and the reports."""
    firms = pd.read_csv(PANEL_DIR / "firms.csv", dtype={"cik": str, "sic": str, "ring": str})
    reports = pd.read_csv(PANEL_DIR / "firm_year.csv", dtype={"cik": str})
    assets = pd.read_csv(ASSETS_CSV, dtype={"cik": str}).set_index("cik")["total_assets_usd"]
    form = pd.read_csv(COHORT_CSV, dtype=str).set_index("cik")["form"].replace("10-KT", "10-K")
    firms["log_assets"] = np.log(firms["cik"].map(assets))
    firms["form"] = firms["cik"].map(form)
    firms["keyword"] = firms["first_keyword_fy"].fillna(NEVER)
    for kind in KINDS:
        firms[kind] = firms[f"first_{kind}_fy"].fillna(NEVER)
    return firms[firms["sic"].notna()].copy(), reports, reports["label_source"].iloc[0]


def variants(firms: pd.DataFrame, reports: pd.DataFrame) -> dict[str, dict]:
    """Per variant, the firms to use and how the model departs from the main one."""
    def with_first(first: dict[str, pd.Series]) -> pd.DataFrame:
        return firms.assign(**{k: firms["cik"].map(s).fillna(NEVER) for k, s in first.items()})

    sic2 = firms["sic"].str[:2]
    top = {ring: sic2[firms["ring"] == ring].value_counts().index[0] for ring in ["0", "1", "2"]}
    ten_k = reports.groupby("cik")["form"].agg(lambda f: set(f) <= {"10-K", "10-KT"})

    parts = pd.read_csv(PANEL_DIR / "firm_year_breakdown.csv", dtype={"cik": str})
    outside = parts[(parts["breakdown"] == "section") & (parts["value"] != "risk_factors")]
    no_risk = {k: outside[outside[f"n_{k}"] > 0].groupby("cik")["fy"].min() for k in KINDS}

    out = {
        "main": {"firms": firms},
        "no_size": {"firms": firms, "size": False},
        "sic3_peers": {"firms": firms, "digits": 3},
        "drop_top_sic2": {"firms": firms[sic2 != firms["ring"].map(top)]},
        "10k_only": {"firms": firms[firms["cik"].isin(ten_k[ten_k].index)]},
        "no_risk_factors": {"firms": with_first(no_risk)},
        "placebo_new": {"firms": firms, "added": "next_new", "fys": PLACEBO_FYS},
        "placebo_cumulative": {"firms": firms, "added": "next_cumulative", "fys": PLACEBO_FYS},
        "early_interest": {"firms": firms, "added": "keyword_2021"},
    }
    passages = pd.read_csv(PANEL_DIR / "passage_labels.csv", usecols=["passage_id", *MODELS])
    passages["accession"] = passages["passage_id"].str.rsplit("-", n=1).str[0]
    passages = passages.merge(reports[["accession", "cik", "fy"]], on="accession", validate="m:1")
    for model in MODELS:
        out[f"labels_{model}"] = {"firms": with_first(
            {k: passages[passages[model] == k].groupby("cik")["fy"].min() for k in KINDS})}
    return out


def risk_set(firms: pd.DataFrame, reports: pd.DataFrame, kind: str, fys: list[int], digits: int,
             added: str | None) -> pd.DataFrame:
    """Firm-years at risk of a first disclosure of this kind. Shares are in units of ten points."""
    other = KINDS[1 - KINDS.index(kind)]
    f = firms.assign(industry=firms["sic"].str[:digits])
    f = f[f.groupby("industry")["cik"].transform("size") >= MIN_FIRMS]
    rows = []
    for fy in fys:
        y = f.assign(fy=fy, event=(f[kind] == fy).astype(float), other_made=(f[other] < fy).astype(float),
                     peers=10 * peer_share(f["industry"], f[kind] < fy))
        if added == "next_new":
            y["added"] = 10 * peer_share(f["industry"], f[kind] == fy + 1)
        elif added == "next_cumulative":
            y["added"] = 10 * peer_share(f["industry"], f[kind] <= fy + 1)
        elif added == "keyword_2021":
            y["added"] = 10 * peer_share(f["industry"], f["keyword"] <= 2021)
        filed = reports.loc[reports["fy"] == fy, "cik"]
        rows.append(y[(y[kind] >= fy) & y["cik"].isin(filed)])
    return pd.concat(rows, ignore_index=True)


def design(d: pd.DataFrame, size: bool, added: bool) -> pd.DataFrame:
    columns = ["peers", *(["added"] if added else []), "other_made", *(["log_assets"] if size else [])]
    x = d[columns].copy()
    for column in ["ring", "form", "fy"]:
        x = x.join(pd.get_dummies(d[column], prefix=column, drop_first=True, dtype=float))
    x = x.loc[:, x.nunique() > 1]
    x.insert(0, "const", 1.0)
    return x


# --- estimation -------------------------------------------------------------


def fit_stacked(data: dict[str, pd.DataFrame], size: bool, added: bool):
    """Both kinds in one logit with fully separate coefficients, clustered by industry."""
    blocks = {k: design(d, size, added).add_prefix(f"{k}:") for k, d in data.items()}
    x = pd.concat(blocks.values(), ignore_index=True).fillna(0.0)
    y = pd.concat([d["event"] for d in data.values()], ignore_index=True)
    industry = pd.concat([d["industry"] for d in data.values()], ignore_index=True)
    return sm.GLM(y, x, family=sm.families.Binomial()).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(industry)[0]})


def estimates(fit, data: dict[str, pd.DataFrame], added: bool) -> list[dict]:
    rows = []
    for term in ["peers", *(["added"] if added else [])]:
        for kind, d in data.items():
            lo, hi = fit.conf_int().loc[f"{kind}:{term}"]
            rows.append({"term": term, "kind": kind, "coef": fit.params[f"{kind}:{term}"], "ci_low": lo,
                         "ci_high": hi, "n_firm_years": len(d), "n_events": int(d["event"].sum()),
                         "n_industries": d["industry"].nunique()})
    contrast = np.zeros(len(fit.params))
    contrast[fit.params.index.get_loc("symbolic:peers")] = 1
    contrast[fit.params.index.get_loc("substantive:peers")] = -1
    test = fit.t_test(contrast)
    lo, hi = np.ravel(test.conf_int())
    rows.append({"term": "peers", "kind": "symbolic - substantive", "coef": float(np.squeeze(test.effect)),
                 "ci_low": lo, "ci_high": hi})
    return rows


def probability_change(d: pd.DataFrame, x: pd.DataFrame, weights: np.ndarray | None = None) -> float:
    """Mean change in the predicted probability for ten more points of peer share, in points."""
    fit = sm.GLM(d["event"], x, family=sm.families.Binomial(), freq_weights=weights).fit()
    change = fit.predict(x.assign(peers=x["peers"] + 1)) - fit.predict(x)
    return 100 * float(np.average(change, weights=weights))


def probabilities(data: dict[str, pd.DataFrame], reps: int) -> pd.DataFrame:
    """Point estimates, with percentile intervals from resampling whole industries."""
    rng = np.random.default_rng(SEED)
    industries = sorted(set().union(*(d["industry"] for d in data.values())))
    xs = {k: design(d, size=True, added=False) for k, d in data.items()}
    codes = {k: pd.Categorical(d["industry"], categories=industries).codes for k, d in data.items()}
    point = {k: probability_change(d, xs[k]) for k, d in data.items()}
    draws = {k: [] for k in data}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # a draw can lack a small form or ring cell
        for _ in range(reps):
            times = np.bincount(rng.integers(0, len(industries), len(industries)), minlength=len(industries))
            for k, d in data.items():
                w = times[codes[k]].astype(float)
                keep = w > 0
                x = xs[k][keep]
                x = x.loc[:, (x.nunique() > 1) | (x.columns == "const")]
                draws[k].append(probability_change(d[keep], x, w[keep]))
    draws = {k: np.array(v) for k, v in draws.items()}
    point["symbolic - substantive"] = point["symbolic"] - point["substantive"]
    draws["symbolic - substantive"] = draws["symbolic"] - draws["substantive"]
    return pd.DataFrame([{"variant": "main", "kind": k, "points": point[k],
                          "ci_low": np.percentile(draws[k], 2.5), "ci_high": np.percentile(draws[k], 97.5)}
                         for k in point])


def plot(table: pd.DataFrame, path: Path) -> None:
    peers = table[(table["term"] == "peers") & table["kind"].isin(KINDS)]
    names = list(dict.fromkeys(peers["variant"]))
    fig, ax = plt.subplots(figsize=(7, 5))
    for kind, color, shift in [("symbolic", "#2a78d6", -0.15), ("substantive", "#eb6834", 0.15)]:
        d = peers[peers["kind"] == kind].set_index("variant").loc[names]
        ax.errorbar(d["coef"], np.arange(len(names)) + shift, fmt="o", color=color, label=f"First {kind}",
                    xerr=[d["coef"] - d["ci_low"], d["ci_high"] - d["coef"]])
    ax.axvline(0, color="gray", linestyle="--", linewidth=1)
    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.set_xlabel("Log-odds per ten more points of earlier peer share (95% CI)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reps", type=int, default=1000, help="industry resamples for the probabilities")
    args = parser.parse_args()

    firms, reports, source = load_firms()
    tables, main_data = [], None
    for name, spec in variants(firms, reports).items():
        size, added = spec.get("size", True), spec.get("added")
        data = {k: risk_set(spec["firms"], reports, k, spec.get("fys", FYS), spec.get("digits", 2), added)
                for k in KINDS}
        if size:
            data = {k: d[d["log_assets"].notna()].reset_index(drop=True) for k, d in data.items()}
        fit = fit_stacked(data, size, added is not None)
        tables.append(pd.DataFrame(estimates(fit, data, added is not None)).assign(variant=name))
        if name == "main":
            main_data = data
    table = pd.concat(tables, ignore_index=True)
    table["odds_ratio"] = np.exp(table["coef"]).where(table["kind"].isin(KINDS))
    probability = probabilities(main_data, args.reps)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for frame, file in [(table, "coefficients.csv"), (probability, "probability.csv")]:
        frame.insert(0, "label_source", source)
        frame = frame[["label_source", "variant", *[c for c in frame if c not in ("label_source", "variant")]]]
        frame.to_csv(OUT_DIR / file, index=False)
    plot(table, OUT_DIR / "h4_peers.png")

    print(f"labels: {source}")
    print(table[["variant", "term", "kind", "coef", "ci_low", "ci_high", "n_firm_years", "n_events"]]
          .round(3).to_string(index=False))
    print(probability.round(2).to_string(index=False))
    print(f"\nwrote {OUT_DIR}/coefficients.csv, probability.csv, h4_peers.png")


if __name__ == "__main__":
    main()
