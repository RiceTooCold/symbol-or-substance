"""Build the firm cohort: large accelerated filers by 2022 filing date.

Source: SEC Financial Statement Data Sets (sub.txt), one zip per quarter.
Writes:
  data/raw/sec_fsds/2022q{1..4}.zip   raw downloads (skipped if present)
  data/cohort/filers_2022.csv         every firm's base annual report filed in 2022
  data/cohort/cohort.csv              firms whose base report is a large accelerated filer

Run: uv run python -m symsub.cohort
"""

import os
import zipfile
from pathlib import Path

import httpx
import pandas as pd
from dotenv import load_dotenv

DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw" / "sec_fsds"
OUT_DIR = DATA_DIR / "cohort"

FSDS_URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
COHORT_YEAR = 2022
ANNUAL_FORMS = ["10-K", "10-KT", "20-F", "40-F"]
LAF = "1-LAF"
SUB_COLUMNS = ["adsh", "cik", "name", "sic", "countryinc", "afs", "form", "period", "fy", "filed"]


def quarters(year: int) -> list[str]:
    return [f"{year}q{q}" for q in range(1, 5)]


def user_agent() -> str:
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise SystemExit("SEC_USER_AGENT is not set; copy .env.example to .env and fill it in.")
    return ua


def download(quarter: str, client: httpx.Client) -> Path:
    path = RAW_DIR / f"{quarter}.zip"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with client.stream("GET", FSDS_URL.format(quarter=quarter)) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    tmp.rename(path)
    return path


def read_sub(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as z, z.open("sub.txt") as f:
        return pd.read_csv(f, sep="\t", dtype=str, usecols=SUB_COLUMNS)


def base_reports(sub: pd.DataFrame) -> pd.DataFrame:
    """One row per firm: its first original annual report filed in the cohort year."""
    ann = sub[sub["form"].isin(ANNUAL_FORMS)]
    ann = ann[ann["filed"].str[:4] == str(COHORT_YEAR)]
    return (
        ann.sort_values(["cik", "filed", "adsh"])
        .drop_duplicates("cik", keep="first")
        .reset_index(drop=True)
    )


def main() -> None:
    with httpx.Client(headers={"User-Agent": user_agent()}, timeout=120) as client:
        paths = [download(q, client) for q in quarters(COHORT_YEAR)]
    sub = pd.concat([read_sub(p) for p in paths], ignore_index=True)

    filers = base_reports(sub)
    cohort = filers[filers["afs"] == LAF]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    filers.to_csv(OUT_DIR / "filers_2022.csv", index=False)
    cohort.to_csv(OUT_DIR / "cohort.csv", index=False)

    print(f"annual-report filers in {COHORT_YEAR}: {len(filers)}")
    print(pd.crosstab(filers["form"], filers["afs"].fillna("missing"), margins=True).to_string())
    print(f"\ncohort (large accelerated filers): {len(cohort)}")


if __name__ == "__main__":
    main()
