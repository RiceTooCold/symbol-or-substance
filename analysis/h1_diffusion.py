"""H1: both kinds of AI disclosure appear earlier in ring 0 than in rings 1 and 2.

For each ring and FY, the share of the ring's cohort firms whose first symbolic (and, separately,
first substantive) disclosure is in or before that FY. The denominator is every cohort firm in the
ring, including firms that later stop filing. Labels exist only for FY2022-FY2025, so the FY2022
point is baseline prevalence (it includes firms that disclosed earlier) and only FY2023 onward are
new appearances. The keyword curve (FY2019-FY2025) is shown for reference.

Uncertainty: 95% percentile intervals from resampling firms with replacement within each ring.

Variants:
  main            all cohort firms, all sections
  10k_only        firms whose FY2022-FY2025 reports are all 10-K or 10-KT
  no_risk_factors first appearance counted only from passages outside the risk-factor section

Reads data/panel/ (uv run python -m symsub.panel) and writes data/analysis/h1/:
  cumulative.csv       share by variant, measure, ring and FY, with interval and counts
  ring_gaps.csv        ring 0 minus ring 1 and ring 0 minus ring 2, with interval
  new_appearances.csv  firms appearing in each FY2023-FY2025, and as a share of firms filing that FY
                       that had not yet disclosed
  h1_cumulative.png    the main-variant curves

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
KEYWORD_FYS = list(range(2019, 2026))
MEASURES = {"keyword": KEYWORD_FYS, "symbolic": LABELLED_FYS, "substantive": LABELLED_FYS}
SEED = 20261221
NEVER = np.inf


def first_years(firms: pd.DataFrame, firm_year: pd.DataFrame, breakdown: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Per variant, one row per firm: ring and first FY of each measure (inf when never)."""
    base = firms[["cik", "ring"]].copy()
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

    out = {"main": base, "10k_only": ten_k, "no_risk_factors": no_risk}
    for frame in out.values():
        for measure in MEASURES:
            frame[measure] = frame[measure].astype(float).fillna(NEVER)
    return out


def bootstrap_index(n: int, reps: int, rng: np.random.Generator) -> np.ndarray:
    return rng.integers(0, n, size=(reps, n))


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
            lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
            for i, fy in enumerate(fys):
                rows.append({"measure": measure, "ring": ring, "fy": fy, "n_firms": len(firms),
                             "n_disclosed": int((first <= fy).sum()), "share": point[i],
                             "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows), draws


def ring_gaps(table: pd.DataFrame, draws: dict) -> pd.DataFrame:
    rows = []
    for measure, fys in MEASURES.items():
        core = table[(table["measure"] == measure) & (table["ring"] == "0")].set_index("fy")["share"]
        for ring in ["1", "2"]:
            other = table[(table["measure"] == measure) & (table["ring"] == ring)].set_index("fy")["share"]
            diff = draws[(measure, "0")] - draws[(measure, ring)]
            lo, hi = np.percentile(diff, [2.5, 97.5], axis=0)
            for i, fy in enumerate(fys):
                rows.append({"measure": measure, "comparison": f"0 - {ring}", "fy": fy,
                             "gap": core[fy] - other[fy], "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows)


def new_appearances(frame: pd.DataFrame, firm_year: pd.DataFrame) -> pd.DataFrame:
    """Firms whose first symbolic or substantive FY is 2023-2025, over firms at risk that FY.

    At risk: the firm has a report that FY and has not disclosed that kind before it.
    """
    filed = set(zip(firm_year["cik"], firm_year["fy"]))
    rows = []
    for measure in ["symbolic", "substantive"]:
        for ring in RINGS:
            ring_firms = frame[frame["ring"] == ring]
            for fy in LABELLED_FYS[1:]:
                reporting = ring_firms["cik"].map(lambda c: (c, fy) in filed)
                first = ring_firms.loc[reporting, measure]
                at_risk = int((first >= fy).sum())
                new = int((first == fy).sum())
                rows.append({"measure": measure, "ring": ring, "fy": fy, "n_at_risk": at_risk,
                             "n_new": new, "new_share_of_at_risk": new / at_risk if at_risk else np.nan})
    return pd.DataFrame(rows)


def plot(table: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(13, 4), sharey=True)
    titles = {"keyword": "AI keyword (reference)", "symbolic": "Symbolic", "substantive": "Substantive"}
    for ax, measure in zip(axes, MEASURES):
        for ring in RINGS:
            t = table[(table["measure"] == measure) & (table["ring"] == ring)]
            ax.plot(t["fy"], t["share"], marker="o", label=f"Ring {ring}")
            ax.fill_between(t["fy"], t["ci_low"], t["ci_high"], alpha=0.2)
        ax.set_title(titles[measure])
        ax.set_xticks(MEASURES[measure])
        ax.set_xlabel("Fiscal year")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Share of ring's cohort firms disclosed by FY")
    axes[0].set_ylim(0, 1)
    axes[-1].legend()
    fig.suptitle("H1: cumulative first appearance of AI disclosure by ring (FY2022 = baseline)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reps", type=int, default=1000, help="bootstrap replications")
    args = parser.parse_args()

    read = lambda name: pd.read_csv(PANEL_DIR / name, dtype={"cik": str, "ring": str})
    firms, firm_year, breakdown = read("firms.csv"), read("firm_year.csv"), read("firm_year_breakdown.csv")
    sources = firm_year["label_source"].unique()
    if len(sources) != 1:
        raise ValueError(f"panel mixes label sources: {sources}")

    tables, gaps, news = [], [], []
    for variant, frame in first_years(firms, firm_year, breakdown).items():
        rng = np.random.default_rng(SEED)
        table, draws = cumulative(frame, args.reps, rng)
        tables.append(table.assign(variant=variant))
        gaps.append(ring_gaps(table, draws).assign(variant=variant))
        news.append(new_appearances(frame, firm_year).assign(variant=variant))

    def finish(frames):
        out = pd.concat(frames, ignore_index=True)
        out.insert(0, "label_source", sources[0])
        return out[["label_source", "variant", *[c for c in out if c not in ("label_source", "variant")]]]

    table, gap, new = finish(tables), finish(gaps), finish(news)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_DIR / "cumulative.csv", index=False)
    gap.to_csv(OUT_DIR / "ring_gaps.csv", index=False)
    new.to_csv(OUT_DIR / "new_appearances.csv", index=False)
    plot(table[table["variant"] == "main"], OUT_DIR / "h1_cumulative.png")

    main_table = table[table["variant"] == "main"]
    for measure in MEASURES:
        print(f"\n{measure}: share disclosed by FY (main, labels: {sources[0]})")
        print(main_table[main_table["measure"] == measure].pivot(index="ring", columns="fy", values="share").round(3))
    print(f"\nwrote {OUT_DIR}/cumulative.csv, ring_gaps.csv, new_appearances.csv, h1_cumulative.png")


if __name__ == "__main__":
    main()
