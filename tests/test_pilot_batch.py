import csv
import hashlib
import json

from symsub import pilot_batch
from symsub.pilot_results import source_quote


def test_evidence_offsets_survive_mask_and_whitespace():
    original = "ACME’s model\n  ranks claims for ACME."
    target = "the Company’s model\n  ranks claims for the Company."
    replacements = [[0, 11, 0, 4], [39, 50, 32, 36]]
    lo, hi, excerpt = source_quote(target, "model ranks claims for the Company", original, replacements)
    assert original[lo:hi] == excerpt == "model\n  ranks claims for ACME"
    assert source_quote(target, "Company’s model", original, replacements)[2] == "ACME’s model"


def test_batch_resumes_without_resending_cached_or_reused_passages(tmp_path, monkeypatch):
    def input_csv(path, records):
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=["passage_id", "target", "section", "previous", "following"]
            )
            writer.writeheader()
            for ident, value in records:
                writer.writerow(
                    dict(passage_id=ident, section="other", target=value, previous="", following="")
                )

    def annotation(ident):
        return dict(
            passage_id=ident,
            category="external_ai",
            substance=None,
            anchor_types=[],
            content_type=None,
            status=None,
            evidence="AI",
            needs_review=False,
            review_note=None,
        )

    source = tmp_path / "input.csv"
    prior = tmp_path / "old.csv"
    old_run = tmp_path / "old"
    old_run.mkdir()
    book = tmp_path / "codebook.md"
    book.write_text("book")
    input_csv(source, [("a", "AI rule"), ("b", "other AI rule")])
    input_csv(prior, [("a", "AI rule"), ("b", "different AI rule")])
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    (old_run / "run.json").write_text(
        json.dumps({"model": "test:free", "codebook_sha256": digest(book), "input_sha256": digest(prior)})
    )
    (old_run / "labels.json").write_text(json.dumps([annotation(i) for i in ("a", "b")]))
    sent = []

    def model(row, folder, rules, name, correction, *, api_key=None):
        sent.append(row["passage_id"])
        folder.mkdir()
        label = annotation(row["passage_id"])
        (folder / "label.json").write_text(json.dumps(label))
        return label

    monkeypatch.setattr(pilot_batch, "classify_one", model)
    out = tmp_path / "run"
    assert pilot_batch.run(source, book, out, "test:free", 1, prior, old_run)
    assert pilot_batch.run(source, book, out, "test:free", 1)
    assert sent == ["b"]
    assert json.loads((out / "run.json").read_text())["states"] == {"reused": 1, "cached": 1}
