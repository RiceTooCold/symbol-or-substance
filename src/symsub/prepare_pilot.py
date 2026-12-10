"""Build one blinded classification input shared by all pilot models."""

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .classify import load_passages, save_json
from .repair_passages import repair_rows


def read_csv(path):
    csv.field_size_limit(max(csv.field_size_limit(), 2**30))
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def prepare(corpus, filings_root, rules_path, output, *, firms_path=None, reproduce_page_repairs=False):
    issuers = json.loads(rules_path.read_text())
    firms = read_csv(firms_path or corpus / "pilot_firms.csv")
    if set(issuers) != {r["cik"] for r in firms}:
        raise ValueError("Each pilot issuer requires reviewed name rules")
    filings = [
        r
        for r in read_csv(corpus / "passage_filings.csv")
        if r["cik"] in issuers and r["fy"] in {"2022", "2023", "2024", "2025"}
    ]
    by_document = defaultdict(list)
    rows = read_csv(corpus / "passages.csv")
    for r in rows:
        if r["cik"] in issuers and r["fy"] in {"2022", "2023", "2024", "2025"}:
            by_document[r["cik"], r["accession"], r["document"]].append(r)
    counts = Counter(r["accession"] for group in by_document.values() for r in group)
    if any(r["status"] != "ok" or int(r["n_ai_units"]) != counts[r["accession"]] for r in filings):
        raise ValueError("Corpus coverage counts do not match source filing records")
    if set(counts) - {r["accession"] for r in filings}:
        raise ValueError("Passage has no corresponding filing")
    work, metadata, edits = [], [], []
    for (cik, accession, document), group in sorted(by_document.items()):
        patterns = re.compile("|".join(issuers[cik]), re.I)
        original = [
            dict(
                passage_id=r["passage_id"],
                section=r["section"],
                previous=r["prev_text"],
                target=r["text"],
                following=r["next_text"],
            )
            for r in group
        ]
        prepared = original
        if reproduce_page_repairs:
            path = filings_root / cik / accession / (document + ".gz")
            raw = gzip.decompress(path.read_bytes())
            try:
                html = raw.decode("utf-8")
            except UnicodeDecodeError:
                html = raw.decode("windows-1252", errors="replace")
            prepared, changes = repair_rows(original, html)
            edits.extend(changes)
        for r, p in zip(group, prepared, strict=True):
            meta = {key: r[key] for key in ("passage_id", "cik", "fy", "accession", "document", "section")}
            meta["source_target"] = p["target"]
            mask = []
            offset = 0
            for m in patterns.finditer(p["target"]):
                start = m.start() + offset
                mask.append([start, start + len("the Company"), m.start(), m.end()])
                offset += len("the Company") - len(m.group())
            meta["target_replacements"] = json.dumps(mask)
            metadata.append(meta)
            work.append(
                {
                    key: patterns.sub("the Company", val)
                    if key in {"target", "previous", "following"}
                    else val
                    for key, val in p.items()
                }
            )
    output.mkdir(parents=True, exist_ok=False)
    write_csv(output / "passages.csv", work)
    load_passages(output / "passages.csv")
    write_csv(output / "source_index.csv", metadata)
    write_csv(output / "filings.csv", filings)
    save_json(
        output / "preparation.json",
        {
            "firms": len(firms),
            "filings": len(filings),
            "passages": len(work),
            "target_boundaries": "archived_pilot_repairs" if reproduce_page_repairs else "corpus",
            "repairs": edits,
            "source_sha256": hashlib.sha256((corpus / "passages.csv").read_bytes()).hexdigest(),
            "issuer_rules_sha256": hashlib.sha256(rules_path.read_bytes()).hexdigest(),
            "input_sha256": hashlib.sha256((output / "passages.csv").read_bytes()).hexdigest(),
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rules", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    cli.add_argument("--filings-root", type=Path, default=Path("data/raw/edgar/filings"))
    cli.add_argument("--firms", type=Path, help="CSV of selected CIKs (default: pilot_firms.csv in the corpus)")
    cli.add_argument("--reproduce-page-repairs", action="store_true",
                     help="Reproduce the original pilot's documented page joins")
    args = cli.parse_args()
    prepare(args.corpus, args.filings_root, args.rules, args.output, firms_path=args.firms,
            reproduce_page_repairs=args.reproduce_page_repairs)
