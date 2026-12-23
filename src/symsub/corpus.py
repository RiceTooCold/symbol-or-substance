"""Download the cohort's annual reports from SEC EDGAR and cut them into AI passages.

Steps (run in order; each skips work already on disk, so reruns resume):
  pilot      pick 12 firms, 4 per ring           -> data/corpus/pilot_firms.csv
  filings    list one annual report per firm-FY  -> data/corpus/filings.csv
  documents  fetch filing indexes and documents  -> data/corpus/filing_documents.csv,
                                                    data/raw/edgar/filings/{cik}/{accession}/
  passages   map sections, cut paragraphs, keep   -> data/corpus/passages.csv (FY2022-FY2025),
             those hitting the AI dictionary         data/corpus/passage_filings.csv (every report)

Fiscal year follows the Compustat convention: a year ending January-May is
labelled the previous calendar year. FY2022-FY2025 are the main period;
FY2019-FY2021 are history, used only to tell whether a disclosure is the first.

Section mapping, paragraph rules and the AI dictionary are documented in docs/corpus.md.

Run: uv run python -m symsub.corpus <step> [--pilot] [--workers N]
"""

import argparse
import gzip
import io
import json
import re
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import httpx
import lxml.html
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
PASSAGES_CSV = OUT_DIR / "passages.csv"
PASSAGE_FILINGS_CSV = OUT_DIR / "passage_filings.csv"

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


# --- passages: HTML -> blocks -> sections -> AI passages (pure, tested) ----
#
# A block is one paragraph, list item or table as laid out in the HTML. Blocks
# are then merged into units, the passages the codebook codes: a paragraph split
# by a page break is rejoined, a standalone heading joins the paragraph under
# it, and a bulleted list joins its lead-in. See docs/corpus.md.

BLOCK_TAGS = {
    "address", "article", "blockquote", "body", "center", "dd", "div", "dl", "dt", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "html", "li", "ol", "p", "pre", "section", "table", "tr", "ul",
}
SKIP_TAGS = {"head", "script", "style", "title"}
BULLETS = "•●▪◦·■□➢►✓❖◆○⁃"
BULLET_RE = re.compile(rf"^[{BULLETS}]|^[–—-]\s")
EMPHASIS = 0.9  # share of a block's characters in bold or italics for it to count as a heading
MAX_HEADING_CHARS = 500  # risk-factor headings can be two sentences long
MAX_LIST_CHARS = 4000  # longer lists keep their items apart, tied by list_id
SECTIONS = ["business", "risk_factors", "cybersecurity", "mdna", "other"]


@dataclass
class Block:
    text: str
    emph: float = 0.0  # share of characters in bold or italics
    kind: str = "para"  # para, bullet, table
    section: str = "other"
    heading: str = ""  # the item or named heading that set the section
    n_items: int = 0  # list items merged into this block
    list_id: str = ""  # shared by items of a list too long to merge


def _tag(el) -> str:
    return el.tag.rsplit("}", 1)[-1].lower() if isinstance(el.tag, str) else ""


def _hidden(el) -> bool:
    return "display:none" in (el.get("style") or "").replace(" ", "").lower()


def _inline(el) -> bool:
    """A block tag styled to flow inline, e.g. <div style="display:inline"> holding a list item's text."""
    return re.search(r"display:\s*inline", (el.get("style") or "").lower()) is not None


def _emphasis(el, bold: bool, italic: bool) -> tuple[bool, bool]:
    tag = _tag(el)
    bold = bold or tag in ("b", "strong")
    italic = italic or tag in ("i", "em")
    style = (el.get("style") or "").lower()
    if m := re.search(r"font-weight\s*:\s*(\w+)", style):
        bold = m.group(1) in ("bold", "bolder") or (m.group(1).isdigit() and int(m.group(1)) >= 600)
    if m := re.search(r"font-style\s*:\s*(\w+)", style):
        italic = m.group(1) in ("italic", "oblique")
    return bold, italic


def _runs(el, bold: bool, italic: bool, out: list) -> None:
    """All text under el as (text, emphasized) runs, flattening any structure."""
    if _hidden(el):
        return
    b, i = _emphasis(el, bold, italic)
    if _tag(el) == "br":
        out.append((" ", False))
    elif el.text:
        out.append((el.text, b or i))
    for child in el:
        if isinstance(child.tag, str) and _tag(child) not in SKIP_TAGS:
            _runs(child, b, i, out)
        if child.tail:
            out.append((child.tail, b or i))


def _block(runs: list, kind: str = "para") -> Block | None:
    text = "".join(t for t, _ in runs).replace("\xa0", " ").replace("​", "")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    total = sum(len(t.strip()) for t, _ in runs) or 1
    emph = sum(len(t.strip()) for t, e in runs if e) / total
    if kind == "para" and BULLET_RE.match(text):
        kind = "bullet"
    return Block(text, emph, kind)


def _table(table, bold: bool, italic: bool, out: list) -> None:
    """Single-cell rows are paragraphs, rows led by a bullet glyph are list items, the rest is one table block."""
    rows: list[str] = []

    def flush():
        if rows:
            out.append(Block("\n".join(rows), 0.0, "table"))
            rows.clear()

    for tr in table.iter():
        if _tag(tr) != "tr" or _hidden(tr):
            continue
        cells = []
        for td in tr:
            if _tag(td) in ("td", "th"):
                runs: list = []
                _runs(td, bold, italic, runs)
                if (b := _block(runs)) is not None:
                    cells.append((b, runs))
        if not cells:
            continue
        first = cells[0][0].text
        if len(cells) == 1:
            flush()
            out.append(cells[0][0])
        elif len(first) <= 2 and first[0] in BULLETS + "–—-o":
            flush()
            if (b := _block([r for _, runs in cells[1:] for r in runs + [(" ", False)]])) is not None:
                out.append(Block("• " + b.text, b.emph, "bullet"))
        else:
            rows.append(" | ".join(c.text for c, _ in cells))
    flush()


def _walk(el, bold: bool, italic: bool, out: list) -> None:
    if _hidden(el):
        return
    b, i = _emphasis(el, bold, italic)
    if _tag(el) == "table":
        _table(el, b, i, out)
        return
    if _tag(el) == "li":  # a list item even when the glyph comes from CSS
        start = len(out)
        _walk_children(el, b, i, out)
        if len(out) > start and out[start].kind == "para":
            out[start] = replace(out[start], text=f"• {out[start].text}", kind="bullet")
        return
    _walk_children(el, b, i, out)


def _walk_children(el, b: bool, i: bool, out: list) -> None:
    buf: list = []

    def flush():
        if buf and (blk := _block(buf)) is not None:
            out.append(blk)
        buf.clear()

    if el.text:
        buf.append((el.text, b or i))
    for child in el:
        tag = _tag(child)
        if isinstance(child.tag, str) and tag not in SKIP_TAGS:
            if tag in BLOCK_TAGS and not _inline(child):
                flush()
                _walk(child, b, i, out)
            else:
                _runs(child, b, i, buf)
        if child.tail:
            buf.append((child.tail, b or i))
    flush()


def decode_html(raw: bytes) -> str:
    """Text of a filing document, without EDGAR's SGML wrapper or an XML declaration.

    Decoded here rather than by lxml, which reads bytes without a declared charset as
    Latin-1. Some exhibits keep the <DOCUMENT><TYPE>...<TEXT> wrapper, which lxml cannot read past.
    """
    if raw.lstrip()[:9].upper() == b"<DOCUMENT" and (m := re.search(rb"<TEXT>(.*?)(?:</TEXT>|$)", raw, re.S | re.I)):
        raw = m.group(1)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", text)


NOISE_RE = re.compile(r"^(table of contents|index|page|\(?continued\)?|[ivxlc]{1,6}|[a-z]?-?\s*\d+\s*-?|[_=*–—-]+)$", re.I)


def html_blocks(raw: bytes) -> list[Block]:
    """Paragraphs, list items and tables in reading order, without page numbers and running headers or footers."""
    raw_blocks: list[Block] = []
    _walk(lxml.html.fromstring(decode_html(raw)), False, False, raw_blocks)
    out: list[Block] = []
    marker = False
    for b in raw_blocks:  # a bullet glyph laid out as its own block marks the next block as a list item
        if b.kind == "bullet" and len(b.text) <= 2:
            marker = True
            continue
        if marker and b.kind == "para":
            b = replace(b, text=f"• {b.text}", kind="bullet")
        marker = False
        out.append(b)
    out = [b for b in out if len(b.text) > 1 and not NOISE_RE.match(b.text)]
    # running headers and footers: short lines with a page number, repeated across pages
    key = [re.sub(r"\d+", "#", b.text.lower()) if len(b.text) < 150 and re.search(r"\d", b.text) else None for b in out]
    repeated = {k for k, n in Counter(k for k in key if k).items() if n >= 5}
    return [b for b, k in zip(out, key) if k not in repeated]


# --- sections ---

ITEM_RE = re.compile(r"^items?\s*(\d{1,2})\s?([a-z])?(?![a-z0-9])", re.I)
ITEM_16K_RE = re.compile(r"^item\s*16\.\s*k\b", re.I)  # "Item 16.K" as well as "Item 16K"
RISK_20F_RE = re.compile(r"^(?:item\s*)?(?:3\s*\.?\s*)?d\s*[.:—–-]?\s*risk\s+factors\b", re.I)
RUN_IN_ITEM_RE = re.compile(r"^items?\s*\d{1,2}\s?(?:[a-z]|\.\s*k)?\s*[.:—–-]\s*[A-Z]", re.I)
MAX_ITEM_HEADING_CHARS = 200
ITEMS_10K = {"1": "business", "1A": "risk_factors", "1C": "cybersecurity", "7": "mdna"}
ITEMS_20F = {"3D": "risk_factors", "4": "business", "5": "mdna", "16K": "cybersecurity"}

# Documents without item numbers (40-F exhibits, EX-13): top-level headings switch the section,
# other headings leave it as it is. Cybersecurity is not mapped here: in an annual information
# form or MD&A it is a sub-heading of the risk discussion, not a section of its own.
NAMED_HEADINGS = [
    ("business", r"general development of the business|(narrative )?description of (the |our |[\w.&-]+['’]s? )?business(es)?"
                 r"|narrative description\b|(our |the )?business( overview)?"),
    ("risk_factors", r"risk factors"),
    ("mdna", r"management['’]?s discussion and analysis\b.*"),
    ("other", r"corporate structure|dividends( and distributions)?|description of (the )?(share |capital )?(structure|capital)\b.*"
              r"|market for (the )?securities|escrowed securities|directors and (executive )?officers|legal proceedings.*"
              r"|interests? of (management|experts)\b.*|transfer agents?\b.*|material contracts|audit committee\b.*"
              r"|additional information|advisories|forward[- ]looking (statements|information)\b.*|abbreviations|glossary\b.*"
              r"|statement of reserves data.*|(audited )?consolidated financial statements\b.*|report of independent\b.*"
              r"|management['’]?s (report|statement) (on|of)\b.*|notes to (the )?consolidated financial statements.*"),
]
NAMED_RE = [(s, re.compile(rf"^(?:\d+\.?\s*)?(?:{p})\.?$", re.I)) for s, p in NAMED_HEADINGS]


def item_key(text: str, form: str) -> str | None:
    """The item a heading opens, e.g. '1A' or '16K'; '3D' for a 20-F's risk-factor sub-item.

    A long block counts only if punctuation follows the item number: some filings run the
    heading into the first paragraph ("ITEM 1C. CYBERSECURITYOur information..."), while a
    cross-reference reads "Item 7 of this report" or "Item 1A, Risk Factors".
    """
    if len(text) > MAX_ITEM_HEADING_CHARS and not RUN_IN_ITEM_RE.match(text):
        return None
    if form == "20-F" and ITEM_16K_RE.match(text):
        return "16K"
    if form == "20-F" and RISK_20F_RE.match(text):
        return "3D"
    if m := ITEM_RE.match(text):
        return m.group(1) + (m.group(2) or "").upper()
    return None


def named_section(block: Block) -> str | None:
    if block.kind != "para" or len(block.text) > 120 or not (block.emph >= 0.5 or block.text.isupper()):
        return None
    text = block.text.replace("|", " ").strip()
    return next((s for s, pat in NAMED_RE if pat.match(text)), None)


def assign_items(blocks: list[Block], form: str) -> int:
    """Set each block's section from the item headings above it. Returns how many item headings were found."""
    items = ITEMS_20F if form == "20-F" else ITEMS_10K
    item, heading, found = None, "", 0
    for b in blocks:
        heading_like = b.kind == "para" or (b.kind == "table" and "\n" not in b.text)  # not a table of contents
        key = item_key(b.text, form) if heading_like else None
        if key is None and form == "20-F" and item == "3" and b.emph >= EMPHASIS and b.text.lower().strip(" .") == "risk factors":
            key = "3D"  # Wipro: a plain "Risk Factors" heading under Item 3
        if key is not None:
            item, heading, found = key, b.text, found + 1
        b.section, b.heading = items.get(item, "other"), heading
    return found


def assign_named(blocks: list[Block], default: str = "other") -> None:
    section, heading = default, ""
    for b in blocks:
        if (s := named_section(b)) is not None:
            section, heading = s, b.text
        b.section, b.heading = section, heading


def document_default(blocks: list[Block]) -> str:
    """An exhibit that is an MD&A is MD&A throughout until a heading says otherwise."""
    # the title: short lines at the top, joined because some titles break over two lines
    title = " ".join(b.text for b in blocks[:15] if len(b.text) <= 120).lower()
    aif = title.find("annual information form")
    mdna = m.start() if (m := re.search(r"management['’]?s discussion\s+and\s+analysis", title)) else -1
    return "mdna" if mdna >= 0 and (aif < 0 or mdna < aif) else "other"


def assign_sections(blocks: list[Block], form: str, is_main: bool) -> str:
    """Section of every block; returns how it was done: items, named or named_fallback."""
    if is_main and form in ("10-K", "10-KT", "20-F"):
        if assign_items(blocks, form) >= 3:
            return "items"
        assign_named(blocks)
        return "named_fallback"
    assign_named(blocks, document_default(blocks))
    return "named"


# --- merging blocks into units ---


def _ends_open(text: str) -> bool:
    return not re.search(r"[.:;?!)\]”\"’]$", text)


def merge_units(blocks: list[Block], form: str, doc_tag: str = "") -> list[Block]:
    """Rejoin page-split paragraphs, put standalone headings on the paragraph below, keep lists together."""
    out: list[Block] = []
    for b in blocks:  # 1. a paragraph continued after a page break starts in lower case
        p = out[-1] if out else None
        if (p and b.kind == "para" and p.kind in ("para", "bullet") and p.section == b.section and _ends_open(p.text)
                and b.text[:1].islower() and p.emph < EMPHASIS):
            out[-1] = replace(p, text=f"{p.text} {b.text}", emph=min(p.emph, b.emph))
        else:
            out.append(replace(b))

    merged: list[Block] = []
    for b in out:  # 2. a heading on its own joins the paragraph or list under it
        p = merged[-1] if merged else None
        if (p and p.kind == "para" and p.emph >= EMPHASIS and len(p.text) <= MAX_HEADING_CHARS and p.section == b.section
                and b.kind in ("para", "bullet") and b.emph < EMPHASIS and item_key(p.text, form) is None
                and named_section(p) is None):
            merged[-1] = replace(b, text=f"{p.text}\n{b.text}", kind="para" if b.kind == "para" else "heading_bullet")
        else:
            merged.append(b)

    units: list[Block] = []
    i = 0
    while i < len(merged):  # 3. a run of list items joins its lead-in ("...the following:")
        b = merged[i]
        if b.kind not in ("bullet", "heading_bullet"):
            units.append(b)
            i += 1
            continue
        j = i
        while j < len(merged) and merged[j].kind in ("bullet", "heading_bullet") and merged[j].section == b.section:
            j += 1
        items = merged[i:j]
        lead = units[-1] if units and units[-1].kind == "para" and units[-1].text.endswith(":") and units[-1].section == b.section else None
        parts = ([lead] if lead else []) + items
        if sum(len(x.text) for x in parts) <= MAX_LIST_CHARS:
            if lead:
                units.pop()
            first = parts[0]
            units.append(replace(first, text="\n".join(x.text for x in parts), kind="list", n_items=len(items),
                                 emph=min(x.emph for x in parts)))
        else:
            list_id = f"{doc_tag}L{i:05d}"
            if lead:
                lead.list_id = list_id
            units.extend(replace(x, kind="bullet", list_id=list_id) for x in items)
        i = j
    return units


# --- AI dictionary (docs/corpus.md) ---

AI_TERMS: dict[str, tuple[str, bool]] = {  # term: (regex, case sensitive)
    "artificial intelligence": (r"artificial[\s-]+intelligen", False),
    "AI": (r"(?<![\w.])A\.?I(?:\.(?!\w)|(?![\w.]))", True),  # AI, A.I., AI-powered; not "SAID" or "AIG"
    "GenAI": (r"\bGen[\s-]?AI\b", False),
    "machine learning": (r"machine[\s-]+learn", False),
    "ML": (r"\bML\b", True),
    "deep learning": (r"deep[\s-]+learn", False),
    "neural network": (r"neural[\s-]+net", False),
    "natural language processing": (r"natural[\s-]+language[\s-]+(processing|understanding|generation)", False),
    "NLP": (r"\bNLP\b", True),
    "large language model": (r"large[\s-]+language[\s-]+models?", False),
    "LLM": (r"\bLLMs?\b", True),  # case and no dots keep out "LL.M." (law degree)
    "foundation model": (r"\bfoundation(al)?[\s-]+models?\b", False),
    "computer vision": (r"computer[\s-]+vision", False),
    "chatbot": (r"\bchat[\s-]?bots?\b", False),
    "ChatGPT": (r"\bChat\s?GPT\b|\bOpenAI\b", False),
    "agentic": (r"\bagentic\b", False),
}
AI_RE = [(term, re.compile(p, 0 if cs else re.I)) for term, (p, cs) in AI_TERMS.items()]


def ai_terms(text: str) -> list[str]:
    """Dictionary terms found in the text, in dictionary order."""
    return [term for term, pat in AI_RE if pat.search(text)]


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


def filing_passages(filing: dict, docs: list[dict]) -> tuple[dict, list[dict]]:
    """Units of every stored document of one annual report: a summary row, and the units that hit the AI dictionary.

    Main-period reports return their AI passages with the paragraph before and after;
    history reports return only the summary, which records whether anything hit.
    """
    summary = {k: filing[k] for k in ("cik", "fy", "period", "form", "accession")}
    summary.update({"status": "ok" if docs else "no_documents", "n_documents": len(docs), "section_method": ""})
    chars = Counter()
    terms = Counter()
    rows: list[dict] = []
    methods, n_units, n_ai = [], 0, 0
    for doc in docs:
        blocks = html_blocks(gzip.decompress(Path(doc["path"]).read_bytes()))
        methods.append(f"{doc['type']}:{assign_sections(blocks, filing['form'], doc['type'] == filing['form'])}")
        units = merge_units(blocks, filing["form"], doc_tag=f"{int(float(doc['seq'])):03d}")
        for i, u in enumerate(units):
            n_units += 1
            chars[u.section] += len(u.text)
            found = ai_terms(u.text)
            if not found:
                continue
            n_ai += 1
            terms.update(found)
            if filing["period"] != "main":
                continue
            rows.append({
                "passage_id": f"{filing['accession']}-{n_units:05d}",
                "cik": filing["cik"], "fy": filing["fy"], "form": filing["form"], "accession": filing["accession"],
                "document": doc["document"], "document_type": doc["type"],
                "section": u.section, "heading": u.heading,
                "text": u.text,
                "prev_text": units[i - 1].text if i > 0 else "",
                "next_text": units[i + 1].text if i + 1 < len(units) else "",
                "ai_terms": ";".join(found), "kind": u.kind, "n_items": u.n_items, "list_id": u.list_id,
            })
    summary.update({
        "section_method": " ".join(methods), "n_units": n_units, "n_ai_units": n_ai, "ai_hit": n_ai > 0,
        **{f"chars_{s}": chars[s] for s in SECTIONS},
        "ai_terms": ";".join(f"{t}:{n}" for t, n in terms.most_common()),
    })
    return summary, rows


def _filing_passages(args):
    return filing_passages(*args)


def step_passages(pilot: bool, workers: int, out_dir: Path = OUT_DIR) -> None:
    filings = pd.read_csv(FILINGS_CSV, dtype=str)
    if pilot:
        filings = filings[filings["cik"].isin(target_ciks(True))]
    docs = pd.read_csv(DOCUMENTS_CSV, dtype=str)
    docs = docs[docs["status"] == "stored"].assign(seq_n=lambda d: d["seq"].astype(float)).sort_values(["accession", "seq_n"])
    docs["path"] = [str(FILINGS_DIR / c / a / f"{d}.gz") for c, a, d in zip(docs["cik"], docs["accession"], docs["document"])]
    by_filing = {a: g[["document", "type", "seq", "path"]].to_dict("records") for a, g in docs.groupby("accession")}
    jobs = [(f, by_filing.get(f["accession"], [])) for f in filings.to_dict("records")]

    start = time.monotonic()
    summaries, passages = [], []
    with ProcessPoolExecutor(workers) as pool:
        for i, (summary, rows) in enumerate(pool.map(_filing_passages, jobs, chunksize=4), 1):
            summaries.append(summary)
            passages.extend(rows)
            if i % 500 == 0:
                print(f"  {i}/{len(jobs)} filings, {time.monotonic() - start:.0f}s", flush=True)
    summary = pd.DataFrame(summaries)
    passages = pd.DataFrame(passages)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out_dir / PASSAGE_FILINGS_CSV.name, index=False)
    passages.to_csv(out_dir / PASSAGES_CSV.name, index=False)

    print(f"filings: {len(summary)}, {time.monotonic() - start:.0f}s with {workers} workers")
    print(summary["status"].value_counts().to_string())
    print("\nreports with an AI hit, by FY:")
    print(summary.groupby("fy")["ai_hit"].agg(["sum", "count"]).to_string())
    if len(passages):
        print(f"\nAI passages (main period): {len(passages)}")
        print(pd.crosstab(passages["fy"], passages["section"], margins=True).to_string())
    for s in ("business", "risk_factors", "mdna"):
        missing = summary[(summary["status"] == "ok") & (summary[f"chars_{s}"] == 0)]
        print(f"\nreports with no {s} text: {len(missing)}")
        if 0 < len(missing) <= 30:
            print(missing[["cik", "fy", "form", "section_method"]].to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["pilot", "filings", "documents", "passages"])
    parser.add_argument("--pilot", action="store_true", help="only the firms in pilot_firms.csv (filings, passages)")
    parser.add_argument("--workers", type=int, default=4, help="processes for the passages step")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR,
                        help="where the passages step writes passages.csv and passage_filings.csv")
    args = parser.parse_args()
    if args.step == "pilot":
        step_pilot()
    elif args.step == "filings":
        step_filings(args.pilot)
    elif args.step == "documents":
        step_documents()
    else:
        step_passages(args.pilot, args.workers, args.out_dir)


if __name__ == "__main__":
    main()
