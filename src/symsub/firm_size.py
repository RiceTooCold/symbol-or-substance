"""Total assets in each cohort firm's 2022 baseline report, the size control in H4.

Reads data/cohort/cohort.csv and the SEC Financial Statement Data Sets that symsub.cohort downloads
(data/raw/sec_fsds/2022q*.zip), and writes data/cohort/total_assets.csv: one row per firm with a
consolidated Assets value at the baseline period end, in US dollars.

A report that also gives a US dollar value uses it; otherwise the amount is converted at the 2021
average official exchange rate (World Bank, PA.NUS.FCRF, local currency per US dollar).

Run: uv run python -m symsub.firm_size
"""

import csv
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

COHORT_CSV = Path("data/cohort/cohort.csv")
FSDS_DIR = Path("data/raw/sec_fsds")
OUT_CSV = Path("data/cohort/total_assets.csv")

PER_USD = {
    "USD": 1.0, "ARS": 94.9907, "AUD": 1.33122, "BRL": 5.39440, "CAD": 1.25388, "CHF": 0.913846,
    "CLP": 758.955, "CNY": 6.44898, "COP": 3744.24, "DKK": 6.28711, "EUR": 0.845494, "GBP": 0.727065,
    "JPY": 109.754, "KRW": 1143.95, "MXN": 20.2724, "PEN": 3.88055, "PHP": 49.2546, "RUB": 73.6544,
    "SEK": 8.57657, "TRY": 8.85041, "ZAR": 14.7787,
}


def read_assets(path: Path) -> pd.DataFrame:
    """Consolidated balance-sheet Assets rows of one quarterly zip (no segment, no co-registrant)."""
    chunks = []
    with zipfile.ZipFile(path) as z, z.open("num.txt") as f:
        # a few investment-detail rows contain stray tabs; none of them is an Assets row
        for chunk in pd.read_csv(f, sep="\t", dtype=str, quoting=csv.QUOTE_NONE, chunksize=500_000,
                                 on_bad_lines="skip"):
            keep = (chunk["tag"] == "Assets") & (chunk["qtrs"] == "0")
            keep &= chunk["segments"].isna() & chunk["coreg"].isna()
            chunks.append(chunk.loc[keep, ["adsh", "ddate", "uom", "value"]])
    return pd.concat(chunks, ignore_index=True)


def baseline_assets(assets: pd.DataFrame, cohort: pd.DataFrame) -> pd.DataFrame:
    """One US dollar value per firm, at the baseline report's own period end."""
    rows = assets.merge(cohort[["adsh", "cik", "period"]], on="adsh")
    rows = rows[(rows["ddate"] == rows["period"]) & rows["value"].notna()].copy()
    unknown = set(rows["uom"]) - set(PER_USD)
    with_usd = rows.groupby("cik")["uom"].transform(lambda u: "USD" in set(u))
    rows = rows[(rows["uom"] == "USD") | ~with_usd]
    if left := unknown & set(rows["uom"]):
        raise ValueError(f"no exchange rate for {sorted(left)}")
    rows["total_assets_usd"] = rows["value"].astype(float) / rows["uom"].map(PER_USD)
    rows = rows[rows["total_assets_usd"] > 0].drop_duplicates("cik")
    return rows[["cik", "adsh", "period", "uom", "total_assets_usd"]].sort_values("cik")


def main() -> None:
    cohort = pd.read_csv(COHORT_CSV, dtype=str)
    paths = sorted(FSDS_DIR.glob("2022q*.zip"))
    if len(paths) != 4:
        raise SystemExit(f"expected four 2022 zips in {FSDS_DIR}; run symsub.cohort first")
    with ProcessPoolExecutor(4) as pool:
        assets = pd.concat(pool.map(read_assets, paths), ignore_index=True)
    out = baseline_assets(assets, cohort)
    out.to_csv(OUT_CSV, index=False)
    print(f"total assets for {len(out):,} of {len(cohort):,} firms; "
          f"{(out['uom'] != 'USD').sum()} converted to US dollars; wrote {OUT_CSV}")


if __name__ == "__main__":
    main()
