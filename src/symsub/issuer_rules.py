"""Generate issuer-masking rules for every cohort firm, in the format of the pilot's issuer_rules.json.

  uv run python -m symsub.issuer_rules OUT.json --keep PILOT_RULES.json --corpus-passages PASSAGES.csv

Sources per CIK: the cohort name, the current SEC name, former SEC names in use from 2018 on, and tickers.
Each name's core (legal suffixes and SEC state tags removed) is matched with optional trailing suffix words.
prepare_pilot compiles a firm's patterns case-insensitively, so a core of four characters or fewer, or one that
is a single English word, is wrapped in (?-i:...) and matches only in UPPER or Title case. The first word of a
multi-word core is added as a short name when it has five or more letters and is not a generic word. Tickers and
a leading acronym (3-5 capitals, not an English word) are matched in upper case only, unless the token appears in
the passages of ten or more firms (a common acronym). Rules for CIKs in --keep (the pilot's reviewed rules) are
copied unchanged. The rules are not reviewed firm by firm; check a sample of masked passages before relying on them.
"""


import argparse
import csv
import json
import re
from pathlib import Path

SUFFIX = {
    "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "COMPANIES", "LTD", "LIMITED", "PLC", "LLC",
    "LP", "L.P", "LLP", "SA", "S.A", "NV", "N.V", "AG", "SE", "SPA", "S.P.A", "AB", "ASA", "OYJ", "KK", "BV",
    "HOLDINGS", "HOLDING", "GROUP", "TRUST", "THE", "&", "AND", "DE", "CV", "SAB", "S.A.B", "DE C.V", "TR", "COM",
}
STATE_TAG = re.compile(r"/[A-Z]{2,3}/?|\\[A-Z]{2,3}\\?")
WORDS = set()  # English word list, loaded in main() from --words
# Words too generic to stand alone as a short name even if absent from the dictionary file.
GENERIC = {"global", "international", "american", "national", "united", "first", "general", "energy", "financial",
           "bancorp", "bancshares", "technologies", "technology", "systems", "solutions", "industries", "capital",
           "partners", "resources", "pharmaceuticals", "therapeutics", "brands", "services", "networks"}


def tokens(name):
    name = STATE_TAG.sub(" ", name.upper().replace(".COM", " COM")).replace(",", " ").replace("  ", " ")
    return [t for t in re.split(r"\s+", name.strip()) if t]


def core(name):
    t = tokens(name)
    while t and t[-1].rstrip(".") in SUFFIX:
        t.pop()
    while t and t[0] == "THE":
        t.pop(0)
    return t


def is_word(s):
    return s.lower() in WORDS or s.lower() in GENERIC


def join(parts):
    # "MARSH & MCLENNAN" also matches "Marsh McLennan" and "Marsh and McLennan"
    out = ""
    for i, w in enumerate(parts):
        if w in ("&", "AND") and 0 < i < len(parts) - 1:
            out += r"\s*(?:&|and)?\s*"
        elif i and parts[i - 1] not in ("&", "AND"):
            out += r"\s+" + w
        else:
            out += w
    return out


def name_pattern(words):
    body = join([w if w in ("&", "AND") else re.escape(w) for w in words])
    plain = " ".join(words)
    tail = r"(?:,?\s+(?:Inc\.?|Incorporated|Corp\.?|Corporation|Co\.|Company|Companies|Ltd\.?|Limited|plc|LLC|L\.P\.|Holdings?|Group)){0,3}"
    if len(plain.replace(" ", "")) <= 4 or (len(words) == 1 and is_word(words[0])):
        title = join([w if w in ("&", "AND") else re.escape(w.title()) if w.isalpha() else re.escape(w) for w in words])
        return rf"(?-i:\b(?:{body}|{title})\b){tail}"
    return rf"\b{body}\b{tail}"


def rules_for(names, tickers, generic_caps=frozenset()):
    pats, cores = [], []
    for n in names:
        c = core(n)
        if c and c not in cores:
            cores.append(c)
    cores.sort(key=lambda c: -len(" ".join(c)))  # longest first so full names win over short ones
    for c in cores:
        pats.append(name_pattern(c))
    for c in cores:
        first = c[0]
        if len(c) > 1 and first.isalpha() and len(first) >= 5 and first.lower() not in GENERIC:
            p = name_pattern([first]) if is_word(first) else rf"\b{re.escape(first)}\b"
            if p not in pats:
                pats.append(p)
    # Short all-caps forms: tickers and a leading acronym word ("HDFC" in "HDFC BANK LTD"), matched in
    # upper case only, unless the token is a common acronym across many firms' passages (generic_caps).
    caps = [t.upper() for t in tickers] + [c[0] for c in cores if len(c) > 1]
    for t in caps:
        if t.isalpha() and 3 <= len(t) <= 5 and not is_word(t) and t not in generic_caps:
            p = rf"(?-i:\b{re.escape(t)}\b)"
            if p not in pats:
                pats.append(p)
    return pats


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--keep", type=Path)
    cli.add_argument("--cohort", type=Path, default=Path("data/cohort/cohort.csv"))
    cli.add_argument("--corpus-passages", type=Path,
                     help="passages.csv of the corpus; all-caps tokens found in 10+ firms' passages are not used")
    cli.add_argument("--submissions", type=Path, default=Path("data/raw/edgar/submissions"))
    cli.add_argument("--words", type=Path, default=Path("/usr/share/dict/words"),
                     help="English word list, one word per line (default: the system dictionary)")
    a = cli.parse_args()
    if not a.words.is_file():
        cli.exit(1, f"Word list not found: {a.words}. Pass --words with one English word per line.\n")
    WORDS.update(w.strip().lower() for w in a.words.read_text(errors="ignore").splitlines())
    keep = json.loads(a.keep.read_text()) if a.keep else {}
    names = {}
    with a.cohort.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            names.setdefault(r["cik"], set()).add(r["name"])
    generic_caps = set()
    if a.corpus_passages:
        csv.field_size_limit(10**9)
        seen = {}
        with a.corpus_passages.open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                for t in set(re.findall(r"\b[A-Z]{3,5}\b", r["text"])):
                    seen.setdefault(t, set()).add(r["cik"])
        generic_caps = {t for t, firms in seen.items() if len(firms) >= 10}
    out = {}
    for cik in sorted(names, key=int):
        if cik in keep:
            out[cik] = keep[cik]
            continue
        n, tickers = set(names[cik]), []
        sub = a.submissions / f"CIK{int(cik):010d}.json"
        if sub.exists():
            d = json.loads(sub.read_text())
            n.add(d.get("name") or "")
            tickers = d.get("tickers") or []
            for former in d.get("formerNames") or []:
                if (former.get("to") or "9999") >= "2018":
                    n.add(former["name"])
        out[cik] = rules_for(sorted(x for x in n if x), tickers, generic_caps)
        for p in out[cik]:
            re.compile(p)
    a.out.write_text(json.dumps(out, indent=1))
    print(f"word list: {a.words} ({len(WORDS)} words)")
    print(f"{len(out)} firms, {sum(map(len, out.values()))} patterns, {len(keep)} kept from pilot")


if __name__ == "__main__":
    main()
