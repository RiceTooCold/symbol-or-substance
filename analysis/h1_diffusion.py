"""H1: both kinds of AI disclosure appear earlier in ring 0 than in rings 1 and 2.

For each ring and FY, the share of the ring's cohort firms whose first symbolic (and, separately,
first substantive) disclosure is in or before that FY. The denominator is every cohort firm in the
ring, including firms that later stop filing. Labels exist only for FY2022-FY2025, so the FY2022
point is baseline prevalence (it includes firms that disclosed earlier) and only FY2023 onward are
new appearances. The keyword curve (FY2019-FY2025) is shown for reference.

New appearances separate speed from the baseline: among firms that file that FY and have not yet
disclosed that kind, the share whose first disclosure is that FY.

Uncertainty: 95% percentile intervals from resampling firms with replacement within each ring.

Variants:
  main                  all cohort firms, all sections
  10k_only              firms whose FY2022-FY2025 reports are all 10-K or 10-KT
  no_risk_factors       first appearance counted only from passages outside the risk-factor section
  drop_top_sic2         each ring without its largest SIC 2-digit industry (by cohort firms), the
                        concentration check in DECISIONS.md
  swap_contested_codes  the SIC codes whose firms differ from their sector's main activity
                        (4700, 3490, 7389, 7380, 3430, 6795) moved to the other of rings 1 and 2
  labels_luna, labels_muse, labels_qwen4
                        first appearances from a single model's labels instead of the label in the panel

Supplementary (proposal 3.7):
  symbolic without substantive: each FY, the share of the ring's firms filing that FY whose report
    has a symbolic claim and no substantive one, and the same share among filers with any AI claim
  order of first appearance: per ring, firms whose first symbolic came before their first substantive,
    after it, in the same FY, only one of them, or neither; both already present in FY2022 cannot be
    ordered and are counted apart

Reads data/panel/ (uv run python -m symsub.panel) and writes data/analysis/h1/:
  cumulative.csv       share by variant, measure, ring and FY, with interval and counts
  ring_gaps.csv        ring 0 minus ring 1 and ring 0 minus ring 2, with interval
  new_appearances.csv  firms appearing in each FY2023-FY2025 over firms at risk, with interval, and
                       ring gaps in that rate
  symbolic_only.csv    share of filers (and of filers with a claim) with symbolic but no substantive
  order.csv            order of first symbolic and first substantive disclosure by ring
  h1_cumulative.png    the main-variant curves and the symbolic-without-substantive share

Run: uv run python analysis/h1_diffusion.py [--reps 1000]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PANEL_DIR = Path("data/panel")
OUT_DIR = Path("data/analysis/h1")
RINGS = ["0", "1", "2"]
LABELLED_FYS = list(range(2022, 2026))
NEW_FYS = LABELLED_FYS[1:]
KEYWORD_FYS = list(range(2019, 2026))
MEASURES = {"keyword": KEYWORD_FYS, "symbolic": LABELLED_FYS, "substantive": LABELLED_FYS}
MODELS = ["luna", "muse", "qwen4"]
CONTESTED_SIC = ["4700", "3490", "7389", "7380", "3430", "6795"]
SEED = 20261221
NEVER = np.inf


# --- variants: each is one row per firm with ring and first FY of each measure ---


def model_first(passages: pd.DataFrame, firm_year: pd.DataFrame, model: str) -> dict[str, pd.Series]:
    """First FY with a symbolic and with a substantive passage, from one model's main labels."""
    p = passages[["passage_id", model]].copy()
    p["accession"] = p["passage_id"].str.rsplit("-", n=1).str[0]
    p = p.merge(firm_year[["accession", "cik", "fy"]], on="accession", how="inner", validate="m:1")
    return {kind: p[p[model] == kind].groupby("cik")["fy"].min() for kind in ["symbolic", "substantive"]}


def first_years(firms: pd.DataFrame, firm_year: pd.DataFrame, breakdown: pd.DataFrame,
                passages: pd.DataFrame) -> tuple[dict[str, pd.DataFrame], dict]:
    """Per variant, one row per firm: ring and first FY of each measure (inf when never)."""
    base = firms[["cik", "ring", "sic"]].copy()
    base["keyword"] = firms["first_keyword_fy"]
    base["symbolic"] = firms["first_symbolic_fy"]
    base["substantive"] = firms["first_substantive_fy"]

    forms = firm_year.groupby("cik")["form"].agg(lambda f: set(f) <= {"10-K", "10-KT"})
    ten_k = base[base["cik"].isin(forms[forms].index)].copy()

    outside = breakdown[(breakdown["breakdown"] == "section") & (breakdown["value"] != "risk_factors")]
    no_risk = base.copy()
    for kind in ["symbolic", "substantive"]:
        first = outside[outside[f"n_{kind}"] > 0].groupby("cik")["fy"].min()
        no_risk[kind] = no_risk["cik"].map(first)

    top = {ring: base.loc[base["ring"] == ring, "sic"].str[:2].value_counts().index[0] for ring in RINGS}
    no_top = base[base["sic"].str[:2] != base["ring"].map(top)].copy()

    swapped = base.copy()
    moved = swapped["sic"].isin(CONTESTED_SIC)
    if not swapped.loc[moved, "ring"].isin(["1", "2"]).all():
        raise ValueError("a contested code sits outside rings 1 and 2")
    swapped.loc[moved, "ring"] = swapped.loc[moved, "ring"].map({"1": "2", "2": "1"})

    out = {"main": base, "10k_only": ten_k, "no_risk_factors": no_risk, "drop_top_sic2": no_top,
           "swap_contested_codes": swapped}
    for model in MODELS:
        frame = base.copy()
        for kind, first in model_first(passages, firm_year, model).items():
            frame[kind] = frame["cik"].map(first)
        out[f"labels_{model}"] = frame
    for frame in out.values():
        for measure in MEASURES:
            frame[measure] = frame[measure].astype(float).fillna(NEVER)
    return out, top


# --- estimation -------------------------------------------------------------


def bootstrap_index(n: int, reps: int, rng: np.random.Generator) -> np.ndarray:
    return rng.integers(0, n, size=(reps, n))


def interval(draws: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    with np.errstate(invalid="ignore"):
        return np.nanpercentile(draws, [2.5, 97.5], axis=0)


def cumulative(frame: pd.DataFrame, reps: int, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    """Cumulative share by measure, ring and FY, plus the bootstrap draws for the ring gaps."""
    rows, draws = [], {}
    for ring in RINGS:
        firms = frame[frame["ring"] == ring]
        idx = bootstrap_index(len(firms), reps, rng)
        for measure, fys in MEASURES.items():
            first = firms[measure].to_numpy()
            years = np.array(fys)
            point = (first[:, None] <= years).mean(axis=0)
            boot = (first[idx][:, :, None] <= years).mean(axis=1)  # reps x years
            draws[(measure, ring)] = boot
            lo, hi = interval(boot)
            for i, fy in enumerate(fys):
                rows.append({"measure": measure, "ring": ring, "fy": fy, "n_firms": len(firms),
                             "n_disclosed": int((first <= fy).sum()), "share": point[i],
                             "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows), draws


def ring_gaps(table: pd.DataFrame, draws: dict, measures: dict, value: str) -> pd.DataFrame:
    """Ring 0 minus ring 1 and ring 0 minus ring 2 in `value`, with bootstrap intervals."""
    rows = []
    for measure, fys in measures.items():
        core = table[(table["measure"] == measure) & (table["ring"] == "0")].set_index("fy")[value]
        for ring in ["1", "2"]:
            other = table[(table["measure"] == measure) & (table["ring"] == ring)].set_index("fy")[value]
            lo, hi = interval(draws[(measure, "0")] - draws[(measure, ring)])
            for i, fy in enumerate(fys):
                rows.append({"measure": measure, "comparison": f"0 - {ring}", "fy": fy,
                             "gap": core[fy] - other[fy], "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows)


def filed_matrix(ciks: pd.Series, firm_year: pd.DataFrame, fys: list[int]) -> np.ndarray:
    """Firms x FY booleans: the firm has a report for that FY."""
    filed = firm_year.assign(v=True).pivot_table(index="cik", columns="fy", values="v", aggfunc="any")
    return filed.reindex(index=ciks, columns=fys).fillna(False).astype(bool).to_numpy()


def new_appearances(frame: pd.DataFrame, firm_year: pd.DataFrame, reps: int,
                    rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    """Firms whose first symbolic or substantive FY is 2023-2025, over firms at risk that FY.

    At risk: the firm has a report that FY and has not disclosed that kind before it.
    """
    rows, draws = [], {}
    years = np.array(NEW_FYS)
    for ring in RINGS:
        firms = frame[frame["ring"] == ring]
        filed = filed_matrix(firms["cik"], firm_year, NEW_FYS)
        idx = bootstrap_index(len(firms), reps, rng)
        for measure in ["symbolic", "substantive"]:
            first = firms[measure].to_numpy()[:, None]
            at_risk = filed & (first >= years)
            new = filed & (first == years)
            with np.errstate(invalid="ignore", divide="ignore"):
                point = new.sum(axis=0) / at_risk.sum(axis=0)
                boot = new[idx].sum(axis=1) / at_risk[idx].sum(axis=1)  # reps x years
            draws[(measure, ring)] = boot
            lo, hi = interval(boot)
            for i, fy in enumerate(NEW_FYS):
                rows.append({"measure": measure, "ring": ring, "fy": fy, "n_at_risk": int(at_risk[:, i].sum()),
                             "n_new": int(new[:, i].sum()), "new_share_of_at_risk": point[i],
                             "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows), draws


def symbolic_only(firm_year: pd.DataFrame, reps: int, rng: np.random.Generator) -> pd.DataFrame:
    """Each FY, share of filers (and of filers with a claim) with symbolic but no substantive claims."""
    rows = []
    fy = firm_year.assign(gap=firm_year["has_symbolic"] & ~firm_year["has_substantive"])
    for ring in RINGS:
        r = fy[fy["ring"] == ring]
        for base, sub in [("filers", r), ("filers_with_claim", r[r["has_claim"]])]:
            gap = sub.pivot_table(index="cik", columns="fy", values="gap", aggfunc="any")
            gap = gap.reindex(columns=LABELLED_FYS).astype(float).to_numpy()  # nan: not in base that FY
            idx = bootstrap_index(len(gap), reps, rng)
            with np.errstate(invalid="ignore"):
                boot = np.nanmean(gap[idx], axis=1) if len(gap) else np.full((reps, len(LABELLED_FYS)), np.nan)
            lo, hi = interval(boot)
            for i, year in enumerate(LABELLED_FYS):
                col = gap[:, i]
                n = int((~np.isnan(col)).sum())
                rows.append({"ring": ring, "denominator": base, "fy": year, "n_firms": n,
                             "n_symbolic_only": int(np.nansum(col)), "share": np.nansum(col) / n if n else np.nan,
                             "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows)


def order(frame: pd.DataFrame) -> pd.DataFrame:
    """Order of first symbolic and first substantive disclosure, by ring."""
    s, b = frame["symbolic"], frame["substantive"]
    first = LABELLED_FYS[0]
    kind = np.select(
        [(s == NEVER) & (b == NEVER), b == NEVER, s == NEVER, (s == first) & (b == first),
         s < b, s > b],
        ["neither", "symbolic_only", "substantive_only", "both_in_fy2022", "symbolic_first", "substantive_first"],
        "same_fy")
    counts = pd.crosstab(frame["ring"], kind).reindex(index=RINGS, fill_value=0)
    cols = ["symbolic_first", "substantive_first", "same_fy", "both_in_fy2022", "symbolic_only",
            "substantive_only", "neither"]
    counts = counts.reindex(columns=cols, fill_value=0)
    long = counts.stack().reset_index()
    long.columns = ["ring", "order", "n_firms"]
    long["share_of_ring"] = long["n_firms"] / long.groupby("ring")["n_firms"].transform("sum")
    return long


def plot(table: pd.DataFrame, gap_only: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 4, figsize=(17, 4))
    titles = {"keyword": "AI keyword (reference)", "symbolic": "Symbolic", "substantive": "Substantive"}
    for ax, measure in zip(axes, MEASURES):
        for ring in RINGS:
            t = table[(table["measure"] == measure) & (table["ring"] == ring)]
            ax.plot(t["fy"], t["share"], marker="o", label=f"Ring {ring}")
            ax.fill_between(t["fy"], t["ci_low"], t["ci_high"], alpha=0.2)
        ax.set_title(titles[measure])
        ax.set_xticks(MEASURES[measure])
        ax.set_xlabel("Fiscal year")
        ax.set_ylim(0, 1)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Share of ring's cohort firms disclosed by FY")
    axes[2].legend()

    ax = axes[3]
    for ring in RINGS:
        t = gap_only[(gap_only["ring"] == ring) & (gap_only["denominator"] == "filers")]
        ax.plot(t["fy"], t["share"], marker="o", label=f"Ring {ring}")
        ax.fill_between(t["fy"], t["ci_low"], t["ci_high"], alpha=0.2)
    ax.set_title("Symbolic without substantive\n(supplementary, share of filers that FY)", fontsize=10)
    ax.set_xticks(LABELLED_FYS)
    ax.set_xlabel("Fiscal year")
    ax.set_ylim(0, 1)
    ax.grid(alpha=0.3)
    fig.suptitle("H1: cumulative first appearance of AI disclosure by ring (FY2022 = baseline)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reps", type=int, default=1000, help="bootstrap replications")
    args = parser.parse_args()

    read = lambda name: pd.read_csv(PANEL_DIR / name, dtype={"cik": str, "ring": str, "sic": str})
    firms, firm_year, breakdown = read("firms.csv"), read("firm_year.csv"), read("firm_year_breakdown.csv")
    passages = pd.read_csv(PANEL_DIR / "passage_labels.csv", usecols=["passage_id", *MODELS], dtype=str)
    sources = firm_year["label_source"].unique()
    if len(sources) != 1:
        raise ValueError(f"panel mixes label sources: {sources}")

    variants, top = first_years(firms, firm_year, breakdown, passages)
    tables, gaps, news, new_gaps = [], [], [], []
    for variant, frame in variants.items():
        rng = np.random.default_rng(SEED)
        table, draws = cumulative(frame, args.reps, rng)
        tables.append(table.assign(variant=variant))
        gaps.append(ring_gaps(table, draws, MEASURES, "share").assign(variant=variant))
        new, new_draws = new_appearances(frame, firm_year, args.reps, rng)
        news.append(new.assign(variant=variant))
        new_gaps.append(ring_gaps(new, new_draws, {"symbolic": NEW_FYS, "substantive": NEW_FYS},
                                  "new_share_of_at_risk").assign(variant=variant))

    rng = np.random.default_rng(SEED)
    gap_only = symbolic_only(firm_year, args.reps, rng)
    order_table = order(variants["main"])

    def finish(frames, first="variant"):
        out = pd.concat(frames, ignore_index=True) if isinstance(frames, list) else frames
        out.insert(0, "label_source", sources[0])
        return out[["label_source", first, *[c for c in out if c not in ("label_source", first)]]]

    table, gap = finish(tables), finish(gaps)
    new = finish(news)
    new_gap = finish(new_gaps).assign(kind="gap")
    new_all = pd.concat([new.assign(kind="rate"), new_gap], ignore_index=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_DIR / "cumulative.csv", index=False)
    gap.to_csv(OUT_DIR / "ring_gaps.csv", index=False)
    new_all.to_csv(OUT_DIR / "new_appearances.csv", index=False)
    finish(gap_only, "ring").to_csv(OUT_DIR / "symbolic_only.csv", index=False)
    finish(order_table, "ring").to_csv(OUT_DIR / "order.csv", index=False)
    plot(table[table["variant"] == "main"], gap_only, OUT_DIR / "h1_cumulative.png")

    print(f"labels: {sources[0]}; largest SIC2 dropped per ring: {top}")
    last = table[table["fy"] == LABELLED_FYS[-1]]
    for measure in ["symbolic", "substantive"]:
        print(f"\n{measure}: share disclosed by FY{LABELLED_FYS[-1]}, by variant")
        print(last[last["measure"] == measure].pivot(index="variant", columns="ring", values="share")
              .loc[list(variants)].round(3))
    print(f"\nwrote {OUT_DIR}/cumulative.csv, ring_gaps.csv, new_appearances.csv, symbolic_only.csv, order.csv, "
          "h1_cumulative.png")


if __name__ == "__main__":
    main()
