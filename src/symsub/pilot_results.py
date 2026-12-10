"""Validate pilot labels and summarize every in-scope firm-year, including years with zero matches."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .classify import load_passages, parse_labels, save_json
from .prepare_pilot import read_csv, write_csv


def source_quote(target, quote, original, replacements):
    start = target.find(quote)
    if start >= 0:
        end = start + len(quote)
    else:
        match = re.search(r"\s+".join(re.escape(word) for word in quote.split()), target)
        if not match:
            raise ValueError("Cannot locate the evidence in its target")
        start, end = match.span()

    def boundary(index, is_end):
        delta = 0
        for a, b, source_a, source_b in replacements:
            if index <= a:
                break
            if index < b:
                return source_b if is_end else source_a
            delta = source_b - b
        return index + delta

    lo, hi = boundary(start, False), boundary(end, True)
    return lo, hi, original[lo:hi]


def accepted_attempt(folder, row, label, info, references):
    """Follow reused labels back to an actual model response, including pre-existing runs."""
    visited = set()
    while (folder / "reused.json").is_file():
        seed = json.loads((folder / "reused.json").read_text())
        if seed["label"] != label:
            raise ValueError(f"Reference label mismatch for {row['passage_id']}")
        prior = Path(seed["source"]).resolve()
        if prior in visited:
            raise ValueError(f"Cyclic reference for {row['passage_id']}")
        visited.add(prior)
        if prior not in references:
            meta = json.loads((prior / "run.json").read_text())
            if meta.get("failures") or any(meta.get(k) != info.get(k) for k in ("model", "codebook_sha256", "ollama_digest")):
                raise ValueError(f"Incompatible reference run: {prior}")
            records = json.loads((prior / "labels.json").read_text())
            index = {r["passage_id"]: i for i, r in enumerate(records, 1)}
            if len(index) != len(records):
                raise ValueError(f"Duplicate passage in reference run: {prior}")
            references[prior] = index
        folder = prior / f"passage-{references[prior][row['passage_id']]:03d}"
    paths = list(folder.glob("attempt-*/label.json"))
    if len(paths) != 1:
        raise ValueError(f"Expected one accepted response for {row['passage_id']}")
    attempt = paths[0].parent
    receipt = json.loads((attempt / "run.json").read_text())
    if (receipt["returned_model"] != info["model"] or not receipt["response_id"]
            or receipt.get("ollama_digest") != info.get("ollama_digest")
            or receipt["codebook_sha256"] != info["codebook_sha256"]):
        raise ValueError(f"Wrong source model or codebook for {row['passage_id']}")
    if parse_labels((attempt / "response.txt").read_text(), [row])[0] != label:
        raise ValueError(f"Output differs from raw response for {row['passage_id']}")
    number = int(attempt.name.split("-")[1])
    prior_request = json.loads((folder / "attempt-1" / "request.json").read_text())
    request = json.loads((attempt / "request.json").read_text())
    return {
        "accepted_attempt": number,
        "retry_count": number - 1,
        "retry_changed_messages": request["messages"] != prior_request["messages"],
        "retry_changed_schema": request.get("format") != prior_request.get("format"),
    }


def summarize(prepared, run, firms_path, out, partial=False):
    inputs = load_passages(prepared / "passages.csv")
    source = {r["passage_id"]: r for r in read_csv(prepared / "source_index.csv")}
    filings = read_csv(prepared / "filings.csv")
    names = {r["cik"]: r["name"] for r in read_csv(firms_path)}
    info = json.loads((run / "run.json").read_text())
    if info["input_sha256"] != hashlib.sha256((prepared / "passages.csv").read_bytes()).hexdigest():
        raise ValueError("Inputs differ from the pilot run")
    incomplete = bool(info["failures"])
    if incomplete and not partial:
        raise ValueError("Only a complete pilot can produce the final firm-year table")
    filename = "partial_labels.json" if incomplete else "labels.json"
    labels = json.loads((run / filename).read_text())
    by_id = {label["passage_id"]: label for label in labels}
    if (len(labels) != len(by_id) or len(source) != len(inputs) or len(labels) != info["validated"]
            or set(by_id) != set(source) - set(info["failures"])):
        raise ValueError("Accepted labels and pending passages do not match the source index")
    classified, panel, counts = [], [], Counter()
    literal_count = 0
    original_unchanged = 0
    reused = 0
    references = {}
    for index, row in enumerate(inputs, 1):
        ident = row["passage_id"]
        if ident not in by_id:
            continue
        label = by_id[ident]
        folder = run / f"passage-{index:03d}"
        reused += (folder / "reused.json").is_file()
        attempt_details = accepted_attempt(folder, row, label, info, references)
        m = source[ident]
        original = m["source_target"]
        spans = json.loads(m["target_replacements"])
        reconstructed = original
        for a, b, x, y in reversed(spans):
            reconstructed = reconstructed[:x] + "the Company" + reconstructed[y:]
        if reconstructed != row["target"]:
            raise ValueError(f"Original target and blinded target do not align for {ident}")
        lo, hi, evidence = source_quote(row["target"], label["evidence"], original, spans)
        if not evidence:
            raise ValueError(f"Empty original evidence for {ident}")
        literal_count += label["evidence"] in row["target"]
        original_unchanged += label["evidence"] == evidence
        # Count legacy external_ai with ai_mention so panels from either naming line up.
        group = label["substance"] or {"external_ai": "ai_mention"}.get(label["category"], label["category"])
        counts[m["cik"], m["fy"], group] += 1
        classified.append(
            {
                "passage_id": ident,
                "cik": m["cik"],
                "firm": names[m["cik"]],
                "fy": m["fy"],
                "section": m["section"],
                **label,
                "anchor_types": json.dumps(label["anchor_types"]),
                **({"anchors": json.dumps(label["anchors"], ensure_ascii=False)} if "anchors" in label else {}),
                "source_evidence": evidence,
                "source_start": lo,
                "source_end": hi,
                "source_target": original,
                "reused": (folder / "reused.json").exists(),
                **attempt_details,
            }
        )
    for f in sorted(filings, key=lambda x: (names[x["cik"]], x["fy"])):
        cik, fy = f["cik"], f["fy"]
        row = {
            group: counts[cik, fy, group] for group in ("substantive", "symbolic", "ai_mention", "not_ai")
        }
        n = sum(row.values())
        expected = int(f["n_ai_units"])
        if n > expected or (not incomplete and n != expected):
            raise ValueError(f"Classification count does not match the filing for {cik}/{fy}")
        den = row["substantive"] + row["symbolic"]
        panel.append(
            {
                "cik": cik,
                "firm": names[cik],
                "fy": fy,
                "passages": expected,
                "validated": n,
                "pending": expected - n,
                **row,
                "ai_claim": den,
                "substantive_share": row["substantive"] / den if den and n == expected else "",
            }
        )
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out / "passage_labels.csv", classified)
    write_csv(out / "firm_year.csv", panel)
    save_json(
        out / "validation.json",
        {
            "model": info["model"],
            **{key: info[key] for key in ("ollama_digest", "ollama_version") if key in info},
            "passages": len(classified),
            "pending": len(inputs) - len(classified),
            "firms": len({r["cik"] for r in panel}),
            "firm_years": len(panel),
            "zero_passage_firm_years": sum(r["passages"] == 0 for r in panel),
            "source_evidence_verified": len(classified),
            "literal_blinded_evidence": literal_count,
            "identical_original_and_model_quotes": original_unchanged,
            "reused": reused,
            "new": len(classified) - reused,
            "labels": Counter(r["substance"] or r["category"] for r in classified),
            "retried_passages": sum(r["accepted_attempt"] > 1 for r in classified),
            "attempt_histogram": Counter(r["accepted_attempt"] for r in classified),
            "retry_changed_messages": sum(r["retry_changed_messages"] for r in classified),
            "retry_changed_schema": sum(r["retry_changed_schema"] for r in classified),
            "needs_review": sum(r["needs_review"] for r in classified),
            "input_sha256": info["input_sha256"],
            "codebook_sha256": info["codebook_sha256"],
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prepared", type=Path)
    cli.add_argument("run", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--firms", type=Path, default=Path("data/corpus/pilot_firms.csv"))
    cli.add_argument("--partial", action="store_true", help="Export coverage even when classifications are pending")
    a = cli.parse_args()
    summarize(a.prepared, a.run, a.firms, a.output, partial=a.partial)
