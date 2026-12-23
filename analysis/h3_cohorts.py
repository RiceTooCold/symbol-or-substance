"""H3: later disclosure cohorts have a lower substantive share than earlier cohorts at a common horizon.

Cohorts (DECISIONS.md, "H3 的梯次與追蹤期操作化"): a firm's entry year e is the first FY whose report
hits the AI keyword dictionary, provided the firm also filed a report for FY e-1 (without a hit).
Early entrants have e = FY2020 or FY2021, late entrants e = FY2023. FY2019 hits are left-censored and
FY2022 entrants belong to neither cohort. The outcome is Q (substantive / (substantive + symbolic)) in
the report for FY e + 2, so early entrants are measured in FY2022-FY2023 and late entrants in FY2025.
Only follow-up reports with at least one AI claim enter the comparison; the others are counted by
reason (no report, no keyword hit, hit but no claim).

Each firm contributes one Q, so cohort means weight firms equally. Uncertainty: 95% percentile
intervals from resampling firms with replacement within each cohort x ring stratum. Gaps are early
minus late (H3 expects them to be positive). Because the late cohort is more ring 2 than the early one,
gaps are also reported within each ring and as a ring-standardized gap that weights the within-ring
gaps by the late cohort's ring shares.

Variants:
  main                  as above
  horizon_1             Q at FY e + 1 (early entrants: FY2021 only, since FY2021 has no labels)
  symbolic_only         firms whose FY e + 1 report has a symbolic claim and no substantive one, the
                        proposal's "no substantive disclosure before or at the first symbolic" as far
                        as labels allow (entry years 2021 and 2023 only)
  already_substantive   firms whose FY e + 1 report has a substantive claim (reported separately)
  mention_as_symbolic   AI mentions counted as symbolic: substantive / (claims + mentions)
  include_unclear_entry also firms without a report for FY e - 1
  drop_top_sic2         each ring without its largest SIC 2-digit industry (by cohort firms)
  10k_only              firms whose FY2022-FY2025 reports are all 10-K or 10-KT
  same_fy2025           both cohorts measured in FY2025 (unequal horizons; separates the period effect)
  year_adjusted         each firm's Q minus the same-FY mean Q of the reference firms (keyword hit
                        already in FY2019, in neither cohort), so that a decline shared by all firms
                        drops out; the reference firms are resampled too
  excluding_risk        Q from claims whose content type is not risk (claims with no content-type
                        majority are kept), since AI risk paragraphs, almost all symbolic, multiplied
                        after ChatGPT
  excluding_risk_year_adjusted
                        both of the above
  labels_luna, labels_muse, labels_qwen4
                        Q from a single model's labels instead of the label in the panel

Supplementary (not hypotheses):
  time to first substantive disclosure for FY2021 and FY2023 entrants, counted from FY e + 1, as a
  Kaplan-Meier cumulative share at 1 and 2 years (a firm leaves the risk set after a missing report);
  Q within each content type at the main horizon.

Reads data/panel/ (uv run python -m symsub.panel) and the corpus report list, and writes
data/analysis/h3/:
  entrants.csv            one row per cohort firm: entry year, cohort, FY e + 1 group, Q at e + 1, e + 2
  follow_up_status.csv    entrants by variant, cohort, entry year and follow-up status
  q_by_cohort.csv         mean Q by variant, cohort and ring (and all rings), with interval and counts;
                          in the year-adjusted variants, mean Q relative to the reference firms
  cohort_gaps.csv         early minus late: overall, within each ring, ring-standardized
  time_to_substantive.csv cumulative share with a substantive claim by year since FY e + 1
  content_type.csv        mean Q by content type and cohort at the main horizon
  h3_q_by_cohort.png      main-variant Q by cohort and ring, and time to first substantive disclosure

Run: uv run python analysis/h3_cohorts.py [--reps 1000]
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PANEL_DIR = Path("data/panel")
REPORTS_CSV = Path("data/classification/full/corpus/passage_filings.csv")
OUT_DIR = Path("data/analysis/h3")
RINGS = ["0", "1", "2"]
FYS = list(range(2022, 2026))
COHORTS = {2020: "early", 2021: "early", 2023: "late"}
HORIZON = 2
MODELS = ["luna", "muse", "qwen4"]
CONTENT_TYPES = ["product", "internal_process", "investment_strategy", "governance", "risk"]
SEED = 20261221


# --- cohorts ----------------------------------------------------------------


def entrants(firms: pd.DataFrame, reports: pd.DataFrame) -> pd.DataFrame:
    """Firms whose first keyword FY puts them in a cohort, with whether FY e - 1 was filed."""
    filed = set(zip(reports["cik"], reports["fy"]))
    out = firms[["cik", "name", "sic", "ring", "first_keyword_fy"]].dropna(subset=["first_keyword_fy"]).copy()
    out["entry_fy"] = out.pop("first_keyword_fy").astype(int)
    out["cohort"] = out["entry_fy"].map(COHORTS)
    out = out.dropna(subset=["cohort"])
    out["clear_entry"] = [(c, e - 1) in filed for c, e in zip(out["cik"], out["entry_fy"])]
    return out.reset_index(drop=True)


def follow_up(ent: pd.DataFrame, rows: pd.DataFrame, target: pd.Series) -> pd.DataFrame:
    """Each entrant's status and Q in its follow-up FY (target), from firm-year rows with ai_hit and q."""
    out = ent.assign(target_fy=target.to_numpy())
    out = out[out["target_fy"].isin(FYS)]
    out = out.merge(rows[["cik", "fy", "ai_hit", "q"]], left_on=["cik", "target_fy"], right_on=["cik", "fy"],
                    how="left").drop(columns="fy")
    status = np.select(
        [out["ai_hit"].isna(), out["ai_hit"].eq(False), out["q"].isna()],
        ["no_report", "no_ai_hit", "no_claim"], "q")
    return out.assign(status=status)


def e1_group(ent: pd.DataFrame, firm_year: pd.DataFrame) -> pd.Series:
    """What the FY e + 1 report shows: symbolic_only, already_substantive, or other (incl. unlabelled)."""
    fy1 = ent[["cik"]].assign(fy=ent["entry_fy"] + 1)
    x = fy1.merge(firm_year[["cik", "fy", "has_symbolic", "has_substantive"]], on=["cik", "fy"], how="left")
    sub = x["has_substantive"].fillna(False).astype(bool)
    sym = x["has_symbolic"].fillna(False).astype(bool)
    return pd.Series(np.select([sub, sym], ["already_substantive", "symbolic_only"], "other"), index=ent.index)


def top_sic2(firms: pd.DataFrame) -> dict:
    return {ring: firms.loc[firms["ring"] == ring, "sic"].str[:2].value_counts().index[0] for ring in RINGS}


def model_rows(passages: pd.DataFrame, firm_year: pd.DataFrame, model: str) -> pd.DataFrame:
    """Firm-year Q recomputed from one model's main labels in passage_labels.csv."""
    p = passages[["passage_id", model]].copy()
    p["accession"] = p["passage_id"].str.rsplit("-", n=1).str[0]
    counts = pd.crosstab(p["accession"], p[model]).reindex(columns=["substantive", "symbolic"], fill_value=0)
    out = firm_year[["cik", "fy", "ai_hit", "accession"]].merge(counts, left_on="accession", right_index=True,
                                                               how="left")
    out[["substantive", "symbolic"]] = out[["substantive", "symbolic"]].fillna(0)
    claims = out["substantive"] + out["symbolic"]
    out["q"] = out["substantive"] / claims.where(claims > 0)
    return out


# --- estimation -------------------------------------------------------------


def non_risk_rows(breakdown: pd.DataFrame, firm_year: pd.DataFrame) -> pd.DataFrame:
    """Firm-year Q from claims whose content type is not risk."""
    ct = breakdown[(breakdown["breakdown"] == "content_type") & (breakdown["value"] != "risk")]
    sums = ct.groupby(["cik", "fy"])[["n_substantive", "n_claim"]].sum()
    q = (sums["n_substantive"] / sums["n_claim"].where(sums["n_claim"] > 0)).rename("q").reset_index()
    return firm_year[["cik", "fy", "ai_hit"]].merge(q, on=["cik", "fy"], how="left")


def year_baseline(rows: pd.DataFrame, ref: set, reps: int, rng: np.random.Generator):
    """Mean Q of the reference firms per FY, and bootstrap draws (reps x FY) resampling those firms."""
    wide = rows[rows["cik"].isin(ref)].dropna(subset=["q"]).pivot_table(index="cik", columns="fy", values="q")
    q = wide.reindex(columns=FYS).to_numpy()
    point = np.nanmean(q, axis=0)
    draws = np.nanmean(q[rng.integers(0, len(q), size=(reps, len(q)))], axis=1)
    return point, draws


def compare(sample: pd.DataFrame, reps: int, rng: np.random.Generator,
            baseline=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cohort means of Q (overall and by ring) and early-minus-late gaps, stratified bootstrap.

    With a baseline (from year_baseline), each firm's Q is taken relative to the reference mean in its
    follow-up FY; the same baseline draw is subtracted in both cohorts within a replication.
    """
    means, draws = [], {}
    for cohort in ["early", "late"]:
        c = sample[sample["cohort"] == cohort]
        ring_draws, ring_n, ring_point = {}, {}, {}
        for ring in RINGS:
            q = c.loc[c["ring"] == ring, "q"].to_numpy()
            ring_n[ring] = len(q)
            if len(q) == 0:
                ring_draws[ring] = np.full(reps, np.nan)
                means.append({"cohort": cohort, "ring": ring, "mean_q": np.nan, "ci_low": np.nan,
                              "ci_high": np.nan, "n_firms": 0})
                continue
            idx = rng.integers(0, len(q), size=(reps, len(q)))
            ring_draws[ring] = q[idx].mean(axis=1)
            point = q.mean()
            if baseline is not None:
                fyi = c.loc[c["ring"] == ring, "target_fy"].to_numpy() - FYS[0]
                point -= baseline[0][fyi].mean()
                ring_draws[ring] = ring_draws[ring] - baseline[1][np.arange(reps)[:, None], fyi[idx]].mean(axis=1)
            lo, hi = np.percentile(ring_draws[ring], [2.5, 97.5])
            ring_point[ring] = point
            means.append({"cohort": cohort, "ring": ring, "mean_q": point, "ci_low": lo, "ci_high": hi,
                          "n_firms": len(q)})
        n = sum(ring_n.values())
        overall = sum(np.nan_to_num(ring_draws[r]) * ring_n[r] for r in RINGS) / n if n else np.full(reps, np.nan)
        lo, hi = np.percentile(overall, [2.5, 97.5]) if n else (np.nan, np.nan)
        point = sum(ring_point[r] * ring_n[r] for r in ring_point) / n if n else np.nan
        means.append({"cohort": cohort, "ring": "all", "mean_q": point, "ci_low": lo, "ci_high": hi,
                      "n_firms": n})
        draws[cohort] = {**ring_draws, "all": overall}
    means = pd.DataFrame(means)

    point = means.set_index(["cohort", "ring"])["mean_q"]
    late = sample[sample["cohort"] == "late"]["ring"].value_counts(normalize=True).reindex(RINGS, fill_value=0)
    gaps = []

    def gap(name, est, d):
        lo, hi = np.percentile(d, [2.5, 97.5]) if np.isfinite(d).all() else (np.nan, np.nan)
        gaps.append({"comparison": name, "gap": est, "ci_low": lo, "ci_high": hi})

    gap("all rings", point["early", "all"] - point["late", "all"], draws["early"]["all"] - draws["late"]["all"])
    for ring in RINGS:
        gap(f"ring {ring}", point["early", ring] - point["late", ring], draws["early"][ring] - draws["late"][ring])
    within = [ring for ring in RINGS if late[ring] > 0]
    gap("ring-standardized",
        sum(late[r] * (point["early", r] - point["late", r]) for r in within),
        sum(late[r] * (draws["early"][r] - draws["late"][r]) for r in within))
    return means, pd.DataFrame(gaps)


def km(t: np.ndarray, c: np.ndarray, horizons: list[int]) -> np.ndarray:
    """Kaplan-Meier cumulative incidence at each horizon; t = event year (inf if none), c = last observed."""
    surv, out = 1.0, []
    for k in horizons:
        at_risk = (c >= k) & (t >= k)
        events = (t == k) & (c >= k)
        if at_risk.sum():
            surv *= 1 - events.sum() / at_risk.sum()
        out.append(1 - surv)
    return np.array(out)


def time_to_substantive(ent: pd.DataFrame, firm_year: pd.DataFrame, reps: int,
                        rng: np.random.Generator) -> pd.DataFrame:
    """For FY2021 and FY2023 entrants: share with a substantive claim within k years from FY e + 1."""
    horizons = [1, 2]
    has = firm_year.set_index(["cik", "fy"])["has_substantive"].astype(bool)
    rows = []
    for entry_fy in [2021, 2023]:
        e = ent[(ent["entry_fy"] == entry_fy) & ent["clear_entry"]]
        t = np.full(len(e), np.inf)
        c = np.zeros(len(e))
        for i, cik in enumerate(e["cik"]):
            for k in horizons:
                key = (cik, entry_fy + k)
                if key not in has.index:
                    break
                c[i] = k
                if has[key]:
                    t[i] = k
                    break
        point = km(t, c, horizons)
        idx = rng.integers(0, len(e), size=(reps, len(e)))
        boot = np.array([km(t[j], c[j], horizons) for j in idx])
        lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
        for i, k in enumerate(horizons):
            rows.append({"cohort": COHORTS[entry_fy], "entry_fy": entry_fy, "years_from_e1": k,
                         "fy": entry_fy + k, "cumulative_share": point[i], "ci_low": lo[i], "ci_high": hi[i],
                         "n_at_risk": int(((c >= k) & (t >= k)).sum()), "n_events": int(((t == k) & (c >= k)).sum()),
                         "n_firms": len(e)})
    return pd.DataFrame(rows)


def plot(means: pd.DataFrame, gaps: pd.DataFrame, tts: pd.DataFrame, path: Path) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 4.5), gridspec_kw={"width_ratios": [1.4, 1]})
    groups = ["all", *RINGS]
    x = np.arange(len(groups))
    width = 0.38
    for i, cohort in enumerate(["early", "late"]):
        t = means[means["cohort"] == cohort].set_index("ring").reindex(groups)
        err = np.vstack([t["mean_q"] - t["ci_low"], t["ci_high"] - t["mean_q"]])
        bars = left.bar(x + (i - 0.5) * width, t["mean_q"], width, yerr=err, capsize=3,
                        label={"early": "Early (first AI mention FY2020-21)", "late": "Late (FY2023)"}[cohort])
        for b, n in zip(bars, t["n_firms"]):
            left.annotate(f"n={n}", (b.get_x() + b.get_width() / 2, 0.005), ha="center", fontsize=7, color="white")
    std = gaps.set_index("comparison").loc["ring-standardized"]
    left.set_xticks(x, ["All rings", *[f"Ring {r}" for r in RINGS]])
    left.set_ylabel("Mean substantive share Q, two years after entry")
    left.set_title(f"Q at FY e+2 (ring-standardized gap {std['gap']:.3f}, "
                   f"95% CI {std['ci_low']:.3f} to {std['ci_high']:.3f})", fontsize=9)
    left.grid(alpha=0.3, axis="y")
    left.set_ylim(0, 0.75)
    left.legend(fontsize=8, ncol=2, loc="upper center")

    for entry_fy, t in tts.groupby("entry_fy"):
        err = np.vstack([t["cumulative_share"] - t["ci_low"], t["ci_high"] - t["cumulative_share"]])
        right.errorbar(t["years_from_e1"], t["cumulative_share"], yerr=err, marker="o", capsize=3,
                       label=f"Entered FY{entry_fy} ({t['cohort'].iloc[0]})")
    right.set_xticks([1, 2], ["by FY e+1", "by FY e+2"])
    right.set_xlim(0.5, 2.5)
    right.set_ylabel("Cumulative share with a substantive AI claim")
    right.set_title("Time to first substantive disclosure (supplementary)", fontsize=9)
    right.set_ylim(0, 0.6)
    right.grid(alpha=0.3)
    right.legend(fontsize=8)
    fig.suptitle("H3: substantive share by disclosure cohort")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reps", type=int, default=1000, help="bootstrap replications")
    args = parser.parse_args()

    read = lambda path: pd.read_csv(path, dtype={"cik": str, "ring": str, "sic": str})
    firms, firm_year = read(PANEL_DIR / "firms.csv"), read(PANEL_DIR / "firm_year.csv")
    breakdown = read(PANEL_DIR / "firm_year_breakdown.csv")
    passages = pd.read_csv(PANEL_DIR / "passage_labels.csv", usecols=["passage_id", *MODELS], dtype=str)
    reports = pd.read_csv(REPORTS_CSV, usecols=["cik", "fy"], dtype={"cik": str})
    sources = firm_year["label_source"].unique()
    if len(sources) != 1:
        raise ValueError(f"panel mixes label sources: {sources}")

    ent = entrants(firms, reports)
    ent["e1_group"] = e1_group(ent, firm_year)
    clear = ent[ent["clear_entry"]]
    at = lambda e, k: e["entry_fy"] + k
    base = firm_year[["cik", "fy", "ai_hit", "q"]]
    mention = base.assign(q=firm_year["q_mention_as_symbolic"])
    dropped = top_sic2(firms)
    tenk = firm_year.groupby("cik")["form"].agg(lambda f: set(f) <= {"10-K", "10-KT"})
    no_top = clear[clear["sic"].str[:2] != clear["ring"].map(dropped)]
    e1 = clear[clear["entry_fy"].isin([2021, 2023])]
    non_risk = non_risk_rows(breakdown, firm_year)
    reference = set(firms.loc[firms["first_keyword_fy"] == 2019, "cik"])
    variants = {
        "main": (clear, base, at(clear, HORIZON)),
        "horizon_1": (clear, base, at(clear, 1)),
        "symbolic_only": (e1[e1["e1_group"] == "symbolic_only"], base, None),
        "already_substantive": (e1[e1["e1_group"] == "already_substantive"], base, None),
        "mention_as_symbolic": (clear, mention, None),
        "include_unclear_entry": (ent, base, None),
        "drop_top_sic2": (no_top, base, None),
        "10k_only": (clear[clear["cik"].isin(tenk[tenk].index)], base, None),
        "same_fy2025": (clear, base, pd.Series(2025, index=clear.index)),
        "year_adjusted": (clear, base, None),
        "excluding_risk": (clear, non_risk, None),
        "excluding_risk_year_adjusted": (clear, non_risk, None),
        **{f"labels_{m}": (clear, model_rows(passages, firm_year, m), None) for m in MODELS},
    }
    adjusted = {"year_adjusted", "excluding_risk_year_adjusted"}

    rng = np.random.default_rng(SEED)
    statuses, tables, gaps, samples = [], [], [], {}
    for name, (e, rows, target) in variants.items():
        f = follow_up(e, rows, at(e, HORIZON) if target is None else target)
        statuses.append(f.groupby(["cohort", "entry_fy", "status"]).size().rename("n_firms").reset_index()
                        .assign(variant=name))
        sample = f[f["status"] == "q"]
        samples[name] = sample
        baseline = year_baseline(rows, reference, args.reps, rng) if name in adjusted else None
        table, gap = compare(sample, args.reps, rng, baseline)
        tables.append(table.assign(variant=name))
        gaps.append(gap.assign(variant=name))

    ct = breakdown[breakdown["breakdown"] == "content_type"].rename(columns={"value": "content_type"})
    main_firms = samples["main"][["cik", "cohort", "target_fy"]]
    content = []
    for content_type in CONTENT_TYPES:
        rows = ct[ct["content_type"] == content_type][["cik", "fy", "ring", "q"]]
        x = main_firms.merge(rows, left_on=["cik", "target_fy"], right_on=["cik", "fy"]).dropna(subset=["q"])
        for cohort in ["early", "late"]:
            q = x.loc[x["cohort"] == cohort, "q"].to_numpy()
            if len(q) == 0:
                continue
            lo, hi = np.percentile(q[rng.integers(0, len(q), size=(args.reps, len(q)))].mean(axis=1), [2.5, 97.5])
            content.append({"content_type": content_type, "cohort": cohort, "mean_q": q.mean(), "ci_low": lo,
                            "ci_high": hi, "n_firms": len(q)})

    tts = time_to_substantive(ent, firm_year, args.reps, rng)

    q_at = lambda k: ent[["cik"]].assign(fy=at(ent, k)).merge(base, on=["cik", "fy"], how="left")["q"].to_numpy()
    ent_out = ent.assign(q_e1=q_at(1), q_e2=q_at(2))

    def finish(frames, first):
        out = pd.concat(frames, ignore_index=True) if isinstance(frames, list) else pd.DataFrame(frames)
        out.insert(0, "label_source", sources[0])
        return out[["label_source", first, *[c for c in out if c not in ("label_source", first)]]]

    table, gap = finish(tables, "variant"), finish(gaps, "variant")
    status = finish(statuses, "variant")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    finish(ent_out, "cik").to_csv(OUT_DIR / "entrants.csv", index=False)
    status.to_csv(OUT_DIR / "follow_up_status.csv", index=False)
    table.to_csv(OUT_DIR / "q_by_cohort.csv", index=False)
    gap.to_csv(OUT_DIR / "cohort_gaps.csv", index=False)
    finish(tts, "cohort").to_csv(OUT_DIR / "time_to_substantive.csv", index=False)
    finish(pd.DataFrame(content), "content_type").to_csv(OUT_DIR / "content_type.csv", index=False)
    plot(table[table["variant"] == "main"], gap[gap["variant"] == "main"], tts, OUT_DIR / "h3_q_by_cohort.png")

    print(f"labels: {sources[0]}; largest SIC2 dropped per ring: {dropped}")
    print("\nmain follow-up status")
    print(status[status["variant"] == "main"].pivot_table(index=["cohort", "entry_fy"], columns="status",
                                                         values="n_firms", fill_value=0))
    summary = gap.pivot_table(index="variant", columns="comparison", values="gap").loc[list(variants)]
    print("\nearly minus late gap in mean Q, by variant")
    print(summary.round(3))
    print(f"\nwrote {OUT_DIR}/entrants.csv, follow_up_status.csv, q_by_cohort.csv, cohort_gaps.csv, "
          "time_to_substantive.csv, content_type.csv, h3_q_by_cohort.png")


if __name__ == "__main__":
    main()
