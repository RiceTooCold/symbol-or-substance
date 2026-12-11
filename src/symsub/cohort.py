"""Build the firm cohort and map each firm's SIC code to an OECD sector.

Cohort: large accelerated filers by 2022 filing date, from the SEC Financial
Statement Data Sets (sub.txt), one zip per quarter.

Sectors: SIC 1987 is chained through the Census concordances
(SIC -> NAICS 2002 -> 2007 -> 2012 -> 2017 -> ISIC Rev.4) to the 36 sectors of
the OECD digital-intensity taxonomy (Calvino et al., 2018, Table 3). Census has
taken the concordance files offline; they are fetched from the Internet Archive.

Rings: ring 0 is a fixed SIC list; otherwise OECD high and medium-high -> 1,
medium-low and low -> 2.

Writes:
  data/raw/sec_fsds/2022q{1..4}.zip    raw SEC downloads (skipped if present)
  data/raw/concordances/*.xls(x)       raw Census concordances (skipped if present)
  data/cohort/filers_2022.csv          every firm's base annual report filed in 2022
  data/cohort/cohort.csv               large accelerated filers, with OECD sector and ring
  data/cohort/sic_sectors.csv          OECD sector per SIC code in the cohort

Run: uv run python -m symsub.cohort
"""

import re
import zipfile
from pathlib import Path

import httpx
import pandas as pd

from symsub.sec import download, sec_user_agent

DATA_DIR = Path("data")
FSDS_DIR = DATA_DIR / "raw" / "sec_fsds"
CONCORDANCE_DIR = DATA_DIR / "raw" / "concordances"
OUT_DIR = DATA_DIR / "cohort"

FSDS_URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
COHORT_YEAR = 2022
ANNUAL_FORMS = ["10-K", "10-KT", "20-F", "40-F"]
LAF = "1-LAF"
SUB_COLUMNS = ["adsh", "cik", "name", "sic", "countryinc", "afs", "form", "period", "fy", "filed"]

# Census concordances, as archived by the Internet Archive: file -> (snapshot, original URL).
CONCORDANCES = {
    "1987_SIC_to_2002_NAICS.xls": (
        "20210319175950",
        "https://www.census.gov/eos/www/naics/concordances/1987_SIC_to_2002_NAICS.xls",
    ),
    "2002_to_2007_NAICS.xls": (
        "20210320112138",
        "https://www.census.gov/eos/www/naics/concordances/2002_to_2007_NAICS.xls",
    ),
    "2007_to_2012_NAICS.xls": (
        "20250312065419",
        "https://www.census.gov/naics/concordances/2007_to_2012_NAICS.xls",
    ),
    "2012_to_2017_NAICS.xlsx": (
        "20250226133427",
        "https://www.census.gov/naics/concordances/2012_to_2017_NAICS.xlsx",
    ),
    "2017_NAICS_to_ISIC_4.xlsx": (
        "20250225041815",
        "https://www.census.gov/naics/concordances/2017_NAICS_to_ISIC_4.xlsx",
    ),
}
WAYBACK_URL = "https://web.archive.org/web/{snapshot}id_/{url}"

# Ring 0, the AI-producing core (proposal, section 3.2): semiconductors,
# computer hardware, software, cloud and interactive media. Takes precedence
# over the OECD mapping. See DECISIONS.md.
RING0_SIC = {
    "3674",  # semiconductors and related devices
    "3570", "3571", "3572", "3575", "3576", "3577",  # computer hardware
    "7370", "7371", "7372", "7373", "7374",  # software, IT services, data processing, interactive media
}
OUTER_RING = {"High": 1, "Medium-high": 1, "Medium-low": 2, "Low": 2}

# SIC codes whose candidate sectors span rings 1 and 2: the candidate that the
# SIC title's primary activity maps to. Decided per code, never per firm, before
# any results by ring were seen. See DECISIONS.md.
PRIMARY_SECTOR = {
    "0700": "01-03",  # agricultural services
    "1700": "41-43",  # construction, special trade contractors
    "2300": "13-15",  # apparel
    "2400": "16-18",  # lumber and wood products
    "2611": "16-18",  # pulp mills
    "2621": "16-18",  # paper mills
    "3310": "24-25",  # steel works, blast furnaces, rolling mills
    "3350": "24-25",  # rolling, drawing, extruding of nonferrous metals
    "3357": "27",     # drawing and insulating of nonferrous wire
    "3390": "24-25",  # miscellaneous primary metal products
    "3430": "28",     # heating equipment and plumbing fixtures
    "3440": "24-25",  # fabricated structural metal products
    "3443": "24-25",  # fabricated plate work (boiler shops)
    "3490": "24-25",  # miscellaneous fabricated metal products
    "3540": "28",     # metalworking machinery
    "3590": "28",     # miscellaneous industrial and commercial machinery
    "3990": "31-33",  # miscellaneous manufacturing industries
    "4400": "49-53",  # water transportation
    "4581": "49-53",  # airports, flying fields, terminal services
    "4700": "49-53",  # transportation services
    "4900": "35",     # electric, gas and sanitary services
    "4955": "36-39",  # hazardous waste management
    "4991": "35",     # cogeneration services
    "5140": "45-47",  # wholesale, groceries
    "5600": "45-47",  # apparel and accessory stores
    "5700": "45-47",  # home furniture and furnishings stores
    "5810": "55-56",  # eating and drinking places
    "5812": "55-56",  # eating places
    "6500": "68",     # real estate
    "6770": "64-66",  # blank checks
    "6795": "77-82",  # mineral royalty traders (lessors of nonfinancial intangibles)
    "6798": "68",     # real estate investment trusts
    "7350": "77-82",  # miscellaneous equipment rental and leasing
    "7380": "77-82",  # miscellaneous business services
    "7389": "77-82",  # business services, n.e.c.
    "7500": "45-47",  # automotive repair, services and parking
    "7900": "90-93",  # amusement and recreation services
    "7990": "90-93",  # miscellaneous amusement and recreation
    "7997": "90-93",  # membership sports and recreation clubs
    "8000": "86",     # health services
    "8200": "85",     # educational services
}

# Firms filed without a SIC code: CIK -> OECD sector, from the business the
# annual report describes. See DECISIONS.md.
NO_SIC_SECTOR = {
    "1476765": "64-66",  # Golub Capital BDC: business development company
}

# Calvino et al. (2018), Table 3, "global" indicator, quartile for 2013-15.
# ISIC Rev.4 division range -> (sector, digital intensity).
OECD_SECTORS = {
    "01-03": ("Agriculture, forestry, fishing", "Low"),
    "05-09": ("Mining and quarrying", "Low"),
    "10-12": ("Food products, beverages and tobacco", "Low"),
    "13-15": ("Textiles, wearing apparel, leather", "Medium-low"),
    "16-18": ("Wood and paper products, and printing", "Medium-high"),
    "19": ("Coke and refined petroleum products", "Medium-low"),
    "20": ("Chemicals and chemical products", "Medium-low"),
    "21": ("Pharmaceutical products", "Medium-low"),
    "22-23": ("Rubber and plastics products", "Medium-low"),
    "24-25": ("Basic metals and fabricated metal products", "Medium-low"),
    "26": ("Computer, electronic and optical products", "Medium-high"),
    "27": ("Electrical equipment", "Medium-high"),
    "28": ("Machinery and equipment n.e.c.", "Medium-high"),
    "29-30": ("Transport equipment", "High"),
    "31-33": ("Furniture; other manufacturing; repairs of computers", "Medium-high"),
    "35": ("Electricity, gas, steam and air cond.", "Low"),
    "36-39": ("Water supply; sewerage, waste management", "Low"),
    "41-43": ("Construction", "Low"),
    "45-47": ("Wholesale and retail trade, repair", "Medium-high"),
    "49-53": ("Transportation and storage", "Low"),
    "55-56": ("Accommodation and food service activities", "Low"),
    "58-60": ("Publishing, audiovisual and broadcasting", "Medium-high"),
    "61": ("Telecommunications", "High"),
    "62-63": ("IT and other information services", "High"),
    "64-66": ("Finance and insurance", "High"),
    "68": ("Real estate", "Low"),
    "69-71": ("Legal and accounting activities, etc.", "High"),
    "72": ("Scientific research and development", "High"),
    "73-75": ("Advertising and market research; other business services", "High"),
    "77-82": ("Administrative and support service activities", "High"),
    "84": ("Public administration and defence", "Medium-high"),
    "85": ("Education", "Medium-low"),
    "86": ("Human health activities", "Medium-low"),
    "87-88": ("Residential care and social work activities", "Medium-low"),
    "90-93": ("Arts, entertainment and recreation", "Medium-high"),
    "94-96": ("Other service activities", "High"),
}


def _division_to_sector() -> dict[str, str]:
    out = {}
    for key in OECD_SECTORS:
        lo, hi = (key.split("-") + [key])[:2]
        for d in range(int(lo), int(hi) + 1):
            out[f"{d:02d}"] = key
    return out


DIVISION_TO_SECTOR = _division_to_sector()


# --- downloads -------------------------------------------------------------


def quarters(year: int) -> list[str]:
    return [f"{year}q{q}" for q in range(1, 5)]


# --- cohort ----------------------------------------------------------------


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


# --- SIC -> OECD sector ----------------------------------------------------
#
# Concordances list every piece of a source industry that moves to another
# code. A split source code has one "core" row (no piece described, or the
# piece reads "except ...") and rows for named exceptions. When exactly one
# destination is core, we keep it and drop the exceptions; otherwise we keep
# every destination and the SIC stays ambiguous.


def _sic_piece(title: str) -> str | None:
    """'Eating Places (caterers)' -> 'caterers'; None if no trailing note."""
    m = re.search(r"\(([^()]*)\)\s*$", title or "")
    return m.group(1) if m else None


def _naics_piece(title: str) -> str | None:
    """'REITs - hybrid or mortgage REITs' -> 'hybrid or mortgage REITs'."""
    parts = (title or "").rsplit(" - ", 1)
    return parts[1] if len(parts) == 2 else None


def _is_core(piece) -> bool:
    if not isinstance(piece, str) or not piece.strip():
        return True
    return piece.strip().lower().startswith("except")


def keep_core(edges: pd.DataFrame) -> pd.DataFrame:
    """edges: src, dst, piece. Drop named exceptions where a single core destination exists."""
    edges = edges.assign(core=edges["piece"].map(_is_core))
    out = []
    for _, g in edges.groupby("src", sort=False):
        core_dst = g.loc[g["core"], "dst"].unique()
        if g["dst"].nunique() > 1 and len(core_dst) == 1:
            g = g[g["dst"] == core_dst[0]]
        out.append(g)
    return pd.concat(out)[["src", "dst"]].drop_duplicates()


def _codes(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)


def read_concordances() -> list[pd.DataFrame]:
    """Each step as edges (src, dst, piece), in chain order."""

    def load(name, skiprows, src, dst, piece, parse):
        x = pd.read_excel(CONCORDANCE_DIR / name, dtype=str, skiprows=skiprows, engine="calamine")
        x = x.iloc[:, [src, dst, piece]]
        x.columns = ["src", "dst", "piece"]
        x["src"], x["dst"] = _codes(x["src"]), _codes(x["dst"])
        x = x[x["src"].str.fullmatch(r"\d+") & x["dst"].str.fullmatch(r"\d+")]
        x["piece"] = x["piece"].map(lambda v: parse(v) if isinstance(v, str) else None)
        return x

    sic = load("1987_SIC_to_2002_NAICS.xls", 0, 0, 2, 1, _sic_piece)
    sic["src"] = sic["src"].str.zfill(4)
    isic = load("2017_NAICS_to_ISIC_4.xlsx", 0, 1, 4, 6, lambda v: v)
    isic["dst"] = isic["dst"].str.zfill(4)
    return [
        sic,
        load("2002_to_2007_NAICS.xls", 2, 0, 2, 1, _naics_piece),
        load("2007_to_2012_NAICS.xls", 2, 0, 2, 1, _naics_piece),
        load("2012_to_2017_NAICS.xlsx", 2, 0, 2, 1, _naics_piece),
        isic,
    ]


def sic_to_sectors(steps: list[pd.DataFrame], core_only: bool = True) -> pd.DataFrame:
    """Chain the steps; return every (sic, oecd sector) pair reachable."""
    chain = None
    for step in steps:
        edges = keep_core(step) if core_only else step[["src", "dst"]].drop_duplicates()
        if chain is None:
            chain = edges.rename(columns={"src": "sic", "dst": "code"})
        else:
            chain = chain.merge(edges, left_on="code", right_on="src")[["sic", "dst"]]
            chain = chain.rename(columns={"dst": "code"}).drop_duplicates()
    chain["sector"] = chain["code"].str[:2].map(DIVISION_TO_SECTOR)
    return chain.dropna(subset=["sector"])[["sic", "sector"]].drop_duplicates()


def parent_candidates(sic: str, cand: pd.Series) -> tuple[str | None, list[str] | None]:
    """For a SIC missing from the 1987 concordance, pool the sectors of its parent group.

    SEC assigns group codes (7370, 5500) and some codes outside SIC 1987 (3576,
    6199). Drop trailing digits until some SIC 1987 codes share the prefix; stop
    at the two-digit major group.
    """
    for k in (3, 2):
        prefix = sic[:k]
        hits = cand[cand.index.str.startswith(prefix)]
        if len(hits):
            return prefix, sorted({s for sectors in hits for s in sectors})
    return None, None


def sector_table(sics: pd.Series, pairs: pd.DataFrame) -> pd.DataFrame:
    """One row per SIC: resolved sector, or the candidates if still ambiguous."""
    cand = pairs.groupby("sic")["sector"].agg(lambda s: sorted(set(s)))
    df = pd.DataFrame({"sic": sorted(set(sics.dropna()))})
    df["candidates"] = df["sic"].map(cand)
    df["via_parent"] = None
    for i in df.index[df["candidates"].isna()]:
        prefix, sectors = parent_candidates(df.at[i, "sic"], cand)
        df.at[i, "via_parent"], df.at[i, "candidates"] = prefix, sectors
    n = df["candidates"].map(lambda c: len(c) if isinstance(c, list) else 0)
    df["status"] = n.map(lambda k: "unmatched" if k == 0 else "resolved" if k == 1 else "ambiguous")
    df["oecd_sector"] = df["candidates"].where(n == 1).str[0]
    df["sector_name"] = df["oecd_sector"].map(lambda k: OECD_SECTORS[k][0] if pd.notna(k) else None)
    df["digital_intensity"] = df["oecd_sector"].map(lambda k: OECD_SECTORS[k][1] if pd.notna(k) else None)
    df["candidates"] = df["candidates"].map(lambda c: "; ".join(c) if isinstance(c, list) else None)
    return df


def assign_ring(sic: str, candidates: str | None) -> tuple[int | None, str]:
    """Ring and the basis for it; None while the candidate sectors span rings 1 and 2
    and the SIC has no primary sector."""
    if sic in RING0_SIC:
        return 0, "ring0_list"
    if not isinstance(candidates, str):
        return None, "no_sector"
    sectors = candidates.split("; ")
    rings = {OUTER_RING[OECD_SECTORS[k][1]] for k in sectors}
    if len(rings) == 1:
        basis = "oecd_sector" if len(sectors) == 1 else "candidates_same_ring"
        return rings.pop(), basis
    primary = PRIMARY_SECTOR.get(sic)
    if primary is None:
        return None, "pending"
    if primary not in sectors:
        raise ValueError(f"primary sector {primary} for SIC {sic} is not among its candidates {candidates}")
    return OUTER_RING[OECD_SECTORS[primary][1]], "primary_sector"


def assign_no_sic(cohort: pd.DataFrame) -> pd.DataFrame:
    """Give firms without a SIC the sector listed in NO_SIC_SECTOR, and its ring."""
    cohort = cohort.copy()
    hit = cohort["sic"].isna() & cohort["cik"].isin(NO_SIC_SECTOR)
    sector = cohort.loc[hit, "cik"].map(NO_SIC_SECTOR)
    cohort.loc[hit, "oecd_sector"] = sector
    cohort.loc[hit, "ring"] = sector.map(lambda k: OUTER_RING[OECD_SECTORS[k][1]])
    cohort.loc[hit, "ring_basis"] = "no_sic_sector"
    return cohort


def _status_counts(table: pd.DataFrame, cohort: pd.DataFrame) -> pd.DataFrame:
    firms = cohort["sic"].map(table.set_index("sic")["status"]).fillna("no_sic").value_counts()
    codes = table["status"].value_counts()
    return pd.DataFrame({"sic_codes": codes, "firms": firms}).fillna(0).astype(int)


def main() -> None:
    with httpx.Client(headers={"User-Agent": sec_user_agent()}, timeout=120) as sec:
        paths = [download(FSDS_URL.format(quarter=q), FSDS_DIR / f"{q}.zip", sec) for q in quarters(COHORT_YEAR)]
    with httpx.Client(timeout=120, follow_redirects=True) as archive:
        for name, (snapshot, url) in CONCORDANCES.items():
            download(WAYBACK_URL.format(snapshot=snapshot, url=url), CONCORDANCE_DIR / name, archive)

    sub = pd.concat([read_sub(p) for p in paths], ignore_index=True)
    filers = base_reports(sub)
    cohort = filers[filers["afs"] == LAF]

    steps = read_concordances()
    table = sector_table(cohort["sic"], sic_to_sectors(steps))
    table["firms"] = table["sic"].map(cohort["sic"].value_counts())
    rings = [assign_ring(s, c) for s, c in zip(table["sic"], table["candidates"])]
    table["ring"] = pd.array([r for r, _ in rings], dtype="Int64")
    table["ring_basis"] = [b for _, b in rings]
    cohort = cohort.merge(table[["sic", "oecd_sector", "ring", "ring_basis"]], on="sic", how="left")
    cohort["ring_basis"] = cohort["ring_basis"].fillna("no_sic")
    cohort = assign_no_sic(cohort)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    filers.to_csv(OUT_DIR / "filers_2022.csv", index=False)
    cohort.to_csv(OUT_DIR / "cohort.csv", index=False)
    table.to_csv(OUT_DIR / "sic_sectors.csv", index=False)

    print(f"annual-report filers in {COHORT_YEAR}: {len(filers)}")
    print(pd.crosstab(filers["form"], filers["afs"].fillna("missing"), margins=True).to_string())
    print(f"\ncohort (large accelerated filers): {len(cohort)}")
    before = sector_table(cohort["sic"], sic_to_sectors(steps, core_only=False))
    print("\nSIC -> OECD sector, all concordance rows:")
    print(_status_counts(before, cohort).to_string())
    print("\nSIC -> OECD sector, core pieces only:")
    print(_status_counts(table, cohort).to_string())
    print("\nring by basis (firms):")
    ring = cohort["ring"].astype("string").fillna("undecided")
    print(pd.crosstab(cohort["ring_basis"], ring, margins=True).to_string())


if __name__ == "__main__":
    main()
