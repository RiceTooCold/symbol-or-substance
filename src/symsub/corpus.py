"""Download the cohort's annual reports from SEC EDGAR.

Steps (run in order; each skips work already on disk, so reruns resume):
  pilot      pick 12 firms, 4 per ring           -> data/corpus/pilot_firms.csv
  filings    list one annual report per firm-FY  -> data/corpus/filings.csv
  documents  fetch filing indexes and documents  -> data/corpus/filing_documents.csv,
                                                    data/raw/edgar/filings/{cik}/{accession}/

Fiscal year follows the Compustat convention: a year ending January-May is
labelled the previous calendar year. FY2022-FY2025 are the main period;
FY2019-FY2021 are history, used only to tell whether a disclosure is the first.

Run: uv run python -m symsub.corpus <step> [--pilot]
"""

import argparse
import gzip
import io
import json
import re
import time
from pathlib import Path

import httpx
import pandas as pd

from symsub.cohort import ANNUAL_FORMS
from symsub.sec import SecClient, write_atomic

DATA_DIR = Path("data")
COHORT_CSV = DATA_DIR / "cohort" / "cohort.csv"
EDGAR_DIR = DATA_DIR / "raw" / "edgar"
SUBMISSIONS_DIR = EDGAR_DIR / "submissions"
FILINGS_DIR = EDGAR_DIR / "filings"
OUT_DIR = DATA_DIR / "corpus"
PILOT_CSV = OUT_DIR / "pilot_firms.csv"
FILINGS_CSV = OUT_DIR / "filings.csv"
DOCUMENTS_CSV = OUT_DIR / "filing_documents.csv"

FIRST_FY, MAIN_FY, LAST_FY = 2019, 2022, 2025
PILOT_PER_RING = 4
PILOT_SEED = 20261202

SUBMISSIONS_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"


# --- pure rules (tested) ---------------------------------------------------


def fiscal_year(report_date: str) -> int:
    """Compustat convention: fiscal years ending January-May belong to the previous year.

    A year ending in the first 7 days of a month counts as ending the month
    before, so 52/53-week years that drift between late May and early June
    (Cal-Maine: 2022-05-28, 2023-06-03) keep consecutive fiscal years.
    """
    year, month, day = int(report_date[:4]), int(report_date[5:7]), int(report_date[8:10])
    if day <= 7:
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return year - 1 if month <= 5 else year


def select_annual_reports(filings: pd.DataFrame) -> pd.DataFrame:
    """One original annual report per cik and fiscal year, the latest filed."""
    df = filings[filings["form"].isin(ANNUAL_FORMS) & filings["reportDate"].fillna("").ne("")].copy()
    df["fy"] = df["reportDate"].map(fiscal_year)
    df = df[df["fy"].between(FIRST_FY, LAST_FY)]
    df = df.sort_values(["cik", "fy", "filingDate", "accessionNumber"]).drop_duplicates(["cik", "fy"], keep="last")
    df["period"] = df["fy"].map(lambda y: "main" if y >= MAIN_FY else "history")
    return df.rename(
        columns={
            "accessionNumber": "accession",
            "filingDate": "filing_date",
            "reportDate": "report_date",
            "primaryDocument": "primary_document",
        }
    )[["cik", "fy", "period", "form", "accession", "filing_date", "report_date", "primary_document"]].reset_index(drop=True)


def wanted(form: str, doc_type: str) -> bool:
    """Which documents of an annual report to keep: the report itself plus exhibits that carry its content."""
    if doc_type == form:
        return True
    if form in ("10-K", "10-KT"):
        return doc_type.startswith("EX-13")  # annual report to shareholders, incorporated by reference
    if form == "40-F":
        # annual information form, MD&A, financial statements: EX-99.*, or EX-1 to EX-3 (Colliers)
        return doc_type.startswith("EX-99") or re.fullmatch(r"EX-[123](\.\d+)?", doc_type) is not None
    return False  # 20-F: exhibits are certifications, charters and consents (pilot, #5)


def parse_index(html: bytes) -> pd.DataFrame:
    """Document table of an EDGAR filing index page: seq, description, document, type, size."""
    table = pd.read_html(io.BytesIO(html))[0]
    table.columns = [c.lower() for c in table.columns]
    table = table.dropna(subset=["type"])
    table["document"] = table["document"].astype(str).str.replace(r"\s+iXBRL$", "", regex=True).str.strip()
    return table[["seq", "description", "document", "type", "size"]]


# --- steps -----------------------------------------------------------------


def load_cohort() -> pd.DataFrame:
    return pd.read_csv(COHORT_CSV, dtype={"cik": str, "sic": str})


def target_ciks(pilot: bool) -> list[str]:
    if pilot:
        return pd.read_csv(PILOT_CSV, dtype={"cik": str})["cik"].tolist()
    return load_cohort()["cik"].tolist()


def step_pilot() -> None:
    """4 firms per ring; include a 40-F filer and one 20-F filer per ring where the ring has them."""
    cohort = load_cohort().dropna(subset=["ring"])
    cohort["ring"] = cohort["ring"].astype(int)
    picks = []
    forty_f = cohort[cohort["form"] == "40-F"].sample(1, random_state=PILOT_SEED)
    for ring, group in cohort.groupby("ring"):
        chosen = forty_f[forty_f["ring"] == ring]
        rest = group.drop(chosen.index)
        twenty_f = rest[rest["form"] == "20-F"]
        if len(twenty_f):
            chosen = pd.concat([chosen, twenty_f.sample(1, random_state=PILOT_SEED)])
        others = rest[rest["form"] == "10-K"].sample(PILOT_PER_RING - len(chosen), random_state=PILOT_SEED)
        picks.append(pd.concat([chosen, others]))
    pilot = pd.concat(picks)[["cik", "name", "form", "sic", "ring"]]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pilot.to_csv(PILOT_CSV, index=False)
    print(pilot.to_string(index=False))


def submissions(cik: str, client: SecClient) -> pd.DataFrame:
    """All filings since FIRST_FY's reports could appear, from the cached or fetched submissions JSON."""
    pages = []
    names = [f"CIK{int(cik):010d}.json"]
    while names:
        name = names.pop(0)
        path = SUBMISSIONS_DIR / name
        if not path.exists():
            body = client.get(SUBMISSIONS_URL.format(name=name))
            if body is None:
                continue
            write_atomic(path, body)
        data = json.loads(path.read_text())
        recent = data["filings"]["recent"] if "filings" in data else data
        pages.append(pd.DataFrame(recent))
        if "filings" in data:  # main file: queue the older pages that reach into our window
            names += [f["name"] for f in data["filings"]["files"] if f["filingTo"] >= f"{FIRST_FY}-01-01"]
    df = pd.concat(pages, ignore_index=True) if pages else pd.DataFrame()
    df["cik"] = cik
    return df


def step_filings(pilot: bool) -> None:
    ciks = target_ciks(pilot)
    start = time.monotonic()
    with SecClient() as client:
        frames = []
        for i, cik in enumerate(ciks, 1):
            frames.append(submissions(cik, client))
            if i % 100 == 0:
                print(f"  {i}/{len(ciks)} firms, {client.requests} requests")
        requests = client.requests
    reports = select_annual_reports(pd.concat(frames, ignore_index=True))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    reports.to_csv(FILINGS_CSV, index=False)

    print(f"firms: {len(ciks)}, requests: {requests}, {time.monotonic() - start:.0f}s")
    print(f"annual reports: {len(reports)}")
    print(pd.crosstab(reports["fy"], reports["form"], margins=True).to_string())
    have = reports.groupby("fy")["cik"].nunique().reindex(range(FIRST_FY, LAST_FY + 1), fill_value=0)
    print("\nfirms without a report, by FY:")
    print((len(ciks) - have).to_string())


SERVER_ERROR = object()


def get_or_server_error(client: SecClient, url: str) -> bytes | None | object:
    """client.get, but a 5xx that outlasts the retries returns SERVER_ERROR instead of stopping the run.

    Some EDGAR index pages answer 504 every time (0001681459-22-000005, a 25 MB
    filing). 429 and network errors still raise: those mean stop, not skip.
    """
    try:
        return client.get(url)
    except httpx.HTTPStatusError as e:
        if not e.response.is_server_error:
            raise
        print(f"  server error {e.response.status_code}, skipped: {url}", flush=True)
        return SERVER_ERROR


def step_documents() -> None:
    filings = pd.read_csv(FILINGS_CSV, dtype=str)
    start = time.monotonic()
    rows = []
    with SecClient() as client:
        for i, f in enumerate(filings.itertuples(index=False), 1):
            folder = f.accession.replace("-", "")
            base = FILINGS_DIR / f.cik / f.accession
            index_path = base / "index.htm.gz"
            if not index_path.exists():
                url = ARCHIVE_URL.format(cik=int(f.cik), folder=folder, name=f"{f.accession}-index.htm")
                body = get_or_server_error(client, url)
                if body is None or body is SERVER_ERROR:
                    status = "no_index" if body is None else "index_error"
                    rows.append({"cik": f.cik, "fy": f.fy, "accession": f.accession, "status": status})
                    continue
                write_atomic(index_path, body, compress=True)
            docs = parse_index(gzip.decompress(index_path.read_bytes()))
            for d in docs.itertuples(index=False):
                keep = wanted(f.form, d.type) or d.document == f.primary_document
                row = {
                    "cik": f.cik, "fy": f.fy, "form": f.form, "accession": f.accession,
                    "seq": d.seq, "type": d.type, "description": d.description,
                    "document": d.document, "size": d.size, "selected": keep,
                    "status": "skipped", "stored_bytes": None,
                }
                if keep:
                    path = base / f"{d.document}.gz"
                    if not path.exists():
                        body = get_or_server_error(client, ARCHIVE_URL.format(cik=int(f.cik), folder=folder, name=d.document))
                        if body is None or body is SERVER_ERROR:
                            row["status"] = "missing" if body is None else "document_error"
                            rows.append(row)
                            continue
                        write_atomic(path, body, compress=True)
                    row["status"], row["stored_bytes"] = "stored", path.stat().st_size
                rows.append(row)
            if i % 200 == 0:
                print(f"  {i}/{len(filings)} filings, {client.requests} requests, {client.bytes / 1e6:.0f} MB", flush=True)
        requests, fetched = client.requests, client.bytes

    docs = pd.DataFrame(rows)
    docs.to_csv(DOCUMENTS_CSV, index=False)
    stored = docs[docs["status"] == "stored"]
    print(f"filings: {len(filings)}, requests: {requests}, fetched {fetched / 1e6:.1f} MB, {time.monotonic() - start:.0f}s")
    print(f"documents stored: {len(stored)}, {stored['stored_bytes'].sum() / 1e6:.1f} MB compressed")
    print(docs["status"].value_counts().to_string())
    print("\nselected documents by form and type:")
    print(stored.groupby(["form", "type"]).size().to_string())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["pilot", "filings", "documents"])
    parser.add_argument("--pilot", action="store_true", help="only the firms in pilot_firms.csv (filings step)")
    args = parser.parse_args()
    if args.step == "pilot":
        step_pilot()
    elif args.step == "filings":
        step_filings(args.pilot)
    else:
        step_documents()


if __name__ == "__main__":
    main()
