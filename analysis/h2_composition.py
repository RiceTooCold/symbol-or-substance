"""H2: among firms with AI disclosure in a year, rings 1 and 2 have a lower substantive share than ring 0.

Q is the substantive share of a report's AI claims (substantive / (substantive + symbolic)), defined
only for reports with at least one AI claim. Ring-year means weight each firm-year equally, as the
proposal specifies, rather than pooling all paragraphs in a ring. Two all-years summaries: "all"
averages every firm-year with a claim; "all_year_balanced" averages the four yearly means, so that a
ring whose claims cluster in later, lower-Q years is not pulled down by that timing alone (added after
the first results; see DECISIONS.md).

Uncertainty: 95% percentile intervals from resampling firms (with all their years) with replacement
within each ring; ring gaps use independent draws per ring.

Variants (DECISIONS.md):
  main                     Q as defined above
  mention_as_symbolic      AI mentions counted as symbolic: substantive / (claims + mentions)
  drop_top_sic2            each ring without its largest SIC 2-digit industry (by cohort firms)
  swap_contested_codes     the SIC codes whose firms differ from their sector's main activity
                           (4700, 3490, 7389, 7380, 3430, 6795) moved to the other of rings 1 and 2
  10k_only                 firms whose FY2022-FY2025 reports are all 10-K or 10-KT
  no_risk_factors          Q from claims outside the risk-factor section, the section adjustment the
                           proposal asks H2 to share with H1
  min_3_claims             only reports with at least three AI claims, where Q is not forced to 0 or 1
  labels_luna, labels_muse, labels_qwen4
                           Q from a single model's labels instead of the label in the panel

Supplementary (not a hypothesis): Q within each content type, so that ring differences are not just
differences in what firms talk about.

Reads data/panel/ (uv run python -m symsub.panel) and writes data/analysis/h2/:
  q_by_ring.csv          mean Q by variant, ring and FY (and all years), with interval and counts
  ring_gaps.csv          ring 0 minus ring 1 and ring 0 minus ring 2, with interval
  paragraph_counts.csv   symbolic, substantive and mention paragraphs by ring and FY
  content_type.csv       mean Q by content type, ring and FY (and all years), with interval
  h2_q_by_ring.png       main-variant Q by ring and FY, and the all-years content-type comparison

Run: uv run python analysis/h2_composition.py [--reps 1000]
"""

import argparse
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PANEL_DIR = Path("data/panel")
OUT_DIR = Path("data/analysis/h2")
RINGS = ["0", "1", "2"]
FYS = list(range(2022, 2026))
PERIODS = [*FYS, "all", "all_year_balanced"]
MODELS = ["luna", "muse", "qwen4"]
CONTESTED_SIC = ["4700", "3490", "7389", "7380", "3430", "6795"]
CONTENT_TYPES = ["product", "internal_process", "investment_strategy", "governance", "risk"]
SEED = 20261221


# --- variants: each returns firm-year rows with cik, fy, ring, q ------------


def drop_top_sic2(rows: pd.DataFrame, firms: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    sic2 = firms.set_index("cik")["sic"].str[:2]
    dropped = {}
    keep = []
    for ring in RINGS:
        ring_firms = firms[firms["ring"] == ring]
        top = ring_firms["sic"].str[:2].value_counts().index[0]
        dropped[ring] = top
        r = rows[rows["ring"] == ring]
        keep.append(r[r["cik"].map(sic2) != top])
    return pd.concat(keep, ignore_index=True), dropped


def swap_contested(rows: pd.DataFrame, firms: pd.DataFrame) -> pd.DataFrame:
    sic = rows["cik"].map(firms.set_index("cik")["sic"])
    out = rows.copy()
    moved = sic.isin(CONTESTED_SIC)
    if not out.loc[moved, "ring"].isin(["1", "2"]).all():
        raise ValueError("a contested code sits outside rings 1 and 2")
    out.loc[moved, "ring"] = out.loc[moved, "ring"].map({"1": "2", "2": "1"})
    return out


def model_rows(passages: pd.DataFrame, firm_year: pd.DataFrame, model: str) -> pd.DataFrame:
    """Firm-year Q recomputed from one model's main labels in passage_labels.csv."""
    p = passages[["passage_id", model]].copy()
    p["accession"] = p["passage_id"].str.rsplit("-", n=1).str[0]
    counts = pd.crosstab(p["accession"], p[model]).reindex(columns=["substantive", "symbolic"], fill_value=0)
    out = firm_year[["cik", "fy", "ring", "accession"]].merge(counts, left_on="accession", right_index=True, how="left")
    out[["substantive", "symbolic"]] = out[["substantive", "symbolic"]].fillna(0)
    claims = out["substantive"] + out["symbolic"]
    out["q"] = out["substantive"] / claims.where(claims > 0)
    return out


# --- estimation -------------------------------------------------------------


def q_matrix(rows: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Firms x FY matrix of Q (nan where the firm has no report with a claim that FY)."""
    wide = rows.dropna(subset=["q"]).pivot_table(index="cik", columns="fy", values="q")
    wide = wide.reindex(columns=FYS)
    return wide.to_numpy(), list(wide.index)


def ring_means(rows: pd.DataFrame, reps: int, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    """Equal-weighted mean Q per ring and FY, and over all firm-years, with bootstrap draws."""
    out, draws = [], {}
    for ring in RINGS:
        q, _ = q_matrix(rows[rows["ring"] == ring])
        idx = rng.integers(0, len(q), size=(reps, len(q)))
        sample = q[idx]  # reps x firms x years
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a draw can have no firm with a claim that FY
            by_year = np.nanmean(sample, axis=1)
            overall = np.nansum(sample, axis=(1, 2)) / np.sum(~np.isnan(sample), axis=(1, 2))
            balanced = np.nanmean(by_year, axis=1)
        boot = np.column_stack([by_year, overall, balanced])  # reps x periods
        draws[ring] = boot
        with np.errstate(invalid="ignore"):
            yearly = np.nanmean(q, axis=0)
            point = [*yearly, np.nanmean(q), np.nanmean(yearly)]
        n_firm_years = [*np.sum(~np.isnan(q), axis=0), *[np.sum(~np.isnan(q))] * 2]
        n_firms = [*np.sum(~np.isnan(q), axis=0), len(q), len(q)]
        lo, hi = np.nanpercentile(boot, [2.5, 97.5], axis=0)
        for i, period in enumerate(PERIODS):
            out.append({"ring": ring, "fy": period, "mean_q": point[i], "ci_low": lo[i], "ci_high": hi[i],
                        "n_firm_years": int(n_firm_years[i]), "n_firms": int(n_firms[i])})
    return pd.DataFrame(out), draws


def ring_gaps(table: pd.DataFrame, draws: dict) -> pd.DataFrame:
    rows = []
    core = table[table["ring"] == "0"].set_index("fy")["mean_q"]
    for ring in ["1", "2"]:
        other = table[table["ring"] == ring].set_index("fy")["mean_q"]
        diff = draws["0"] - draws[ring]
        lo, hi = np.nanpercentile(diff, [2.5, 97.5], axis=0)
        for i, period in enumerate(PERIODS):
            rows.append({"comparison": f"0 - {ring}", "fy": period, "gap": core[period] - other[period],
                         "ci_low": lo[i], "ci_high": hi[i]})
    return pd.DataFrame(rows)


def estimate(rows: pd.DataFrame, reps: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    table, draws = ring_means(rows, reps, rng)
    return table, ring_gaps(table, draws)


def plot(main: pd.DataFrame, content: pd.DataFrame, path: Path) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 4.5), gridspec_kw={"width_ratios": [1, 1.4]})
    for ring in RINGS:
        t = main[(main["ring"] == ring) & main["fy"].isin(FYS)]
        fy = t["fy"].astype(int)
        left.plot(fy, t["mean_q"], marker="o", label=f"Ring {ring}")
        left.fill_between(fy, t["ci_low"], t["ci_high"], alpha=0.2)
    left.set_xticks(FYS)
    left.set_xlabel("Fiscal year")
    left.set_ylabel("Mean substantive share Q (firm-years with an AI claim)")
    left.set_title("Q by ring and year")
    left.set_ylim(0, 0.6)
    left.grid(alpha=0.3)
    left.legend()

    allyears = content[content["fy"] == "all"]
    width = 0.27
    x = np.arange(len(CONTENT_TYPES))
    for i, ring in enumerate(RINGS):
        t = allyears[allyears["ring"] == ring].set_index("content_type").reindex(CONTENT_TYPES)
        err = np.vstack([t["mean_q"] - t["ci_low"], t["ci_high"] - t["mean_q"]])
        right.bar(x + (i - 1) * width, t["mean_q"], width, yerr=err, capsize=2, label=f"Ring {ring}")
    right.set_xticks(x, [c.replace("_", "\n") for c in CONTENT_TYPES])
    right.set_title("Q within content type, all years (supplementary)")
    right.grid(alpha=0.3, axis="y")
    right.legend()
    fig.suptitle("H2: substantive share of AI claims by ring")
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

    base = firm_year[["cik", "fy", "ring", "q"]]
    mention = firm_year[["cik", "fy", "ring"]].assign(q=firm_year["q_mention_as_symbolic"])
    dropped_rows, dropped = drop_top_sic2(base, firms)
    forms = firm_year.groupby("cik")["form"].agg(lambda f: set(f) <= {"10-K", "10-KT"})
    sections = breakdown[(breakdown["breakdown"] == "section") & (breakdown["value"] != "risk_factors")]
    sums = sections.groupby(["cik", "fy", "ring"])[["n_substantive", "n_claim"]].sum().reset_index()
    no_risk = sums.assign(q=sums["n_substantive"] / sums["n_claim"].where(sums["n_claim"] > 0))
    variants = {
        "main": base,
        "mention_as_symbolic": mention,
        "drop_top_sic2": dropped_rows,
        "swap_contested_codes": swap_contested(base, firms),
        "10k_only": base[base["cik"].isin(forms[forms].index)],
        "no_risk_factors": no_risk[["cik", "fy", "ring", "q"]],
        "min_3_claims": base[firm_year["n_claim"] >= 3],
        **{f"labels_{m}": model_rows(passages, firm_year, m) for m in MODELS},
    }

    tables, gaps = [], []
    for name, rows in variants.items():
        table, gap = estimate(rows, args.reps)
        tables.append(table.assign(variant=name))
        gaps.append(gap.assign(variant=name))

    content_tables = []
    ct = breakdown[breakdown["breakdown"] == "content_type"].rename(columns={"value": "content_type"})
    for content_type in CONTENT_TYPES:
        rows = ct[ct["content_type"] == content_type][["cik", "fy", "ring", "q"]]
        table, _ = estimate(rows, args.reps)
        content_tables.append(table.assign(content_type=content_type))

    counts = firm_year.groupby(["ring", "fy"])[["n_symbolic", "n_substantive", "n_ai_mention"]].sum().reset_index()
    counts["n_reports"] = firm_year.groupby(["ring", "fy"]).size().to_numpy()
    counts["n_reports_with_claim"] = firm_year.groupby(["ring", "fy"])["has_claim"].sum().to_numpy()

    def finish(frames, first):
        out = pd.concat(frames, ignore_index=True) if isinstance(frames, list) else frames
        out.insert(0, "label_source", sources[0])
        return out[["label_source", first, *[c for c in out if c not in ("label_source", first)]]]

    table = finish(tables, "variant")
    gap = finish(gaps, "variant")
    content = finish(content_tables, "content_type")
    counts = finish(counts, "ring")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT_DIR / "q_by_ring.csv", index=False)
    gap.to_csv(OUT_DIR / "ring_gaps.csv", index=False)
    counts.to_csv(OUT_DIR / "paragraph_counts.csv", index=False)
    content.to_csv(OUT_DIR / "content_type.csv", index=False)
    plot(table[table["variant"] == "main"], content, OUT_DIR / "h2_q_by_ring.png")

    print(f"labels: {sources[0]}; largest SIC2 dropped per ring: {dropped}")
    for period in ["all", "all_year_balanced"]:
        allyears = gap[gap["fy"] == period].pivot(index="variant", columns="comparison", values="gap")
        lows = gap[gap["fy"] == period].pivot(index="variant", columns="comparison", values="ci_low")
        print(f"\nring gap in mean Q ({period}), by variant: gap and lower 95% bound")
        print(allyears.join(lows.add_suffix(" ci_low")).loc[list(variants)].round(3))
    print(f"\nwrote {OUT_DIR}/q_by_ring.csv, ring_gaps.csv, paragraph_counts.csv, content_type.csv, h2_q_by_ring.png")


if __name__ == "__main__":
    main()
