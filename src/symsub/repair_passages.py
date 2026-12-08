"""Prepare blinded classifier inputs from one filing, checking numeric continuations against its HTML."""

import argparse
import csv
import gzip
import hashlib
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from .classify import load_passages, save_json


PAGE_BREAK = re.compile(r"(?:^|;)\s*(?:page-)?break-(?:before|after)\s*:\s*(?:always|page)\b", re.I)
QUANTITY_LEAD = re.compile(r"\b(?:of|by|to|from|at|was|were|totaled|totalled)$", re.I)
QUANTITY = re.compile(r"^(?:[$€£]\s*[0-9]|[0-9][\d,]*(?:\.\d+)?\s*(?:%|percent\b|million\b|billion\b|thousand\b))", re.I)
FURNITURE = r"(?:\d{1,4}|table of contents)"
STRUCTURED_BLOCKS = {"table", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6"}


class FilingPages(HTMLParser):
    """Gather visible text on either side of explicit HTML page breaks."""

    def __init__(self):
        super().__init__()
        self.pages = [[]]
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head", "ix:hidden"}:
            self.hidden += 1
        if not self.hidden and tag == "hr" and PAGE_BREAK.search(dict(attrs).get("style") or ""):
            self.pages.append([])
        if not self.hidden and tag in STRUCTURED_BLOCKS:
            # A new list, table or heading is not a continuation of body prose.
            self.pages[-1].append("\x00")

    def handle_endtag(self, tag):
        if not self.hidden and tag in STRUCTURED_BLOCKS:
            self.pages[-1].append("\x00")
        if tag in {"script", "style", "head", "ix:hidden"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, text):
        if not self.hidden and text.strip():
            self.pages[-1].append(text)


def page_boundaries(html):
    parser = FilingPages()
    parser.feed(html)
    parser.close()
    pages = [" ".join(" ".join(chunks).split()) for chunks in parser.pages]
    boundaries = []
    for before, after in zip(pages, pages[1:]):
        tail = re.sub(rf"(?:\s+{FURNITURE})+\s*$", "", before, flags=re.I)
        head = re.sub(rf"^(?:{FURNITURE}\s+)+", "", after, flags=re.I)
        boundaries.append((tail, head))
    return boundaries


def verified_break(left, right, boundaries):
    left = " ".join(left.split())
    right = " ".join(right.split())
    if not QUANTITY_LEAD.search(left) or not QUANTITY.match(right):
        return None
    # Longer excerpts distinguish repeated headers. Ambiguous or masked boundaries stay unchanged.
    matches = [i for i, (tail, head) in enumerate(boundaries, 1)
               if tail.endswith(left[-140:]) and head.startswith(right[:140])]
    return matches[0] if len(matches) == 1 else None


def repair_rows(rows, html):
    boundaries = page_boundaries(html)
    targets = Counter(row["target"].strip() for row in rows)
    prepared, edits = [], []
    for original in rows:
        row = original.copy()
        segments = [("target", original["target"])]
        for neighbor, left, right in (("previous", original["previous"], original["target"]),
                                      ("following", original["target"], original["following"])):
            page = verified_break(left, right, boundaries)
            if page is None:
                continue
            event = {"passage_id": row["passage_id"], "neighbor": neighbor, "html_break_number": page}
            if targets[original[neighbor].strip()]:
                edits.append({**event, "action": "review_overlapping_targets"})
                continue
            if neighbor == "previous":
                segments.insert(0, (neighbor, left))
            else:
                segments.append((neighbor, right))
            row[neighbor] = ""
            edits.append({**event, "action": "joined", "source_text": original[neighbor]})
        row["target"] = " ".join(text.strip() for _, text in segments) if len(segments) > 1 else original["target"]
        prepared.append(row)
    return prepared, edits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("passages", type=Path, help="Pre-blinded CSV for exactly one filing document")
    parser.add_argument("filing", type=Path, help="Source filing HTML, optionally gzip compressed")
    parser.add_argument("output_dir", type=Path, help="New local directory for the prepared inputs")
    args = parser.parse_args()
    rows = load_passages(args.passages)
    if len({r["passage_id"].rsplit("-", 1)[0] for r in rows}) != 1:
        parser.error("Prepare each filing document separately")
    raw = args.filing.read_bytes()
    html = gzip.decompress(raw) if args.filing.suffix == ".gz" else raw
    try:
        decoded = html.decode("utf-8")
    except UnicodeDecodeError:
        decoded = html.decode("windows-1252", errors="replace")
    prepared, edits = repair_rows(rows, decoded)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    dest = args.output_dir / "passages.csv"
    with dest.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(prepared)
    save_json(args.output_dir / "repairs.json", {
        "filing": str(args.filing), "html_sha256": hashlib.sha256(html).hexdigest(),
        "input": str(args.passages), "input_sha256": hashlib.sha256(args.passages.read_bytes()).hexdigest(),
        "output_sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
        "rows": len(rows), "edits": edits,
    })


if __name__ == "__main__":
    main()
