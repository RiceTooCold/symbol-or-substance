"""Compare two completed passage-level pilot exports by passage ID."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from .classify import CLAIMS, save_json
from .prepare_pilot import read_csv


def agreement(pairs):
    n = len(pairs)
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    matches = sum(a == b for a, b in pairs)
    expected = sum(count * right[label] for label, count in left.items())
    return {
        "paired": n,
        "agree": matches,
        "disagree": n - matches,
        "agreement": matches / n if n else None,
        "cohen_kappa": (n * matches - expected) / (n * n - expected) if n * n != expected else None,
        "model_a_counts": left,
        "model_b_counts": right,
    }


def compare(first, second, output):
    summaries = [json.loads((path / "validation.json").read_text()) for path in (first, second)]
    a, b = summaries
    if a["model"] == b["model"] or any(s["pending"] for s in summaries):
        raise ValueError("Compare complete exports from two distinct models")
    if any(a[key] != b[key] for key in ("input_sha256", "codebook_sha256", "passages")):
        raise ValueError("The models must use the same inputs and codebook")
    tables = []
    for path in (first, second):
        rows = read_csv(path / "passage_labels.csv")
        table = {r["passage_id"]: r for r in rows}
        if len(table) != len(rows) or len(table) != a["passages"]:
            raise ValueError("Missing or duplicate passage IDs")
        tables.append(table)
    left, right = tables
    if left.keys() != right.keys():
        raise ValueError("The models labeled different passage IDs")

    paired = []
    primary_pairs, category_pairs, own_pairs = [], [], []
    matrix = {}
    for ident, x in left.items():
        y = right[ident]
        if any(x[k] != y[k] for k in ("cik", "fy", "section", "source_target")):
            raise ValueError(f"Source mismatch for {ident}")
        label_a, label_b = (r["substance"] or r["category"] for r in (x, y))
        primary_pairs.append((label_a, label_b))
        category_pairs.append((x["category"], y["category"]))
        if x["category"] in CLAIMS and y["category"] in CLAIMS:
            own_pairs.append((x["substance"], y["substance"]))
        matrix.setdefault(label_a, Counter())[label_b] += 1
        row = {k: x[k] for k in ("passage_id", "firm", "fy", "section", "source_target")}
        row.update(label_a=label_a, label_b=label_b, same_label=label_a == label_b)
        for suffix, source in (("a", x), ("b", y)):
            row.update({f"{field}_{suffix}": source[field] for field in (
                "source_evidence", "anchor_types", "content_type", "status", "needs_review", "review_note"
            )})
        paired.append(row)

    output.mkdir(parents=True, exist_ok=False)
    for name, rows in (("paired.csv", paired), ("disagreements.csv", [r for r in paired if not r["same_label"]])):
        with (output / name).open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=paired[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    save_json(output / "agreement.json", {
        "model_a": a["model"], "model_b": b["model"],
        "input_sha256": a["input_sha256"], "codebook_sha256": a["codebook_sha256"],
        "primary_label": agreement(primary_pairs),
        "category": agreement(category_pairs),
        "substance_among_both_ai_claim": agreement(own_pairs),
        "primary_matrix_rows_a_columns_b": matrix,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("first", "second", "output"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    compare(args.first, args.second, args.output)
