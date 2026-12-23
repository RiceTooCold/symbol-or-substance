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
            category="ai_mention",
            anchors=dict.fromkeys(("named_system", "specified_task", "number", "governance_body", "policy",
                                   "named_counterparty")),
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
        json.dumps({"model": "test:free", "label_schema": "checklist", "codebook_sha256": digest(book),
                    "input_sha256": digest(prior)})
    )
    (old_run / "labels.json").write_text(json.dumps([annotation(i) for i in ("a", "b")]))
    sent = []

    def model(row, folder, rules, name, correction, *, api_key=None, gateway_profile=None, schema=None, **kw):
        assert schema == "checklist"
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

    ids = tmp_path / "ids.txt"
    ids.write_text("b\n\n")
    selected = tmp_path / "selected"
    assert pilot_batch.run(source, book, selected, "test:free", 1, ids=pilot_batch.read_ids(ids))
    assert sent == ["b", "b"]
    config = json.loads((selected / "configuration.json").read_text())
    assert config["selected_passages"] == 1 and config["label_schema"] == "checklist"
    ids.write_text("b\nmissing\n")
    try:
        pilot_batch.run(source, book, tmp_path / "bad", "test:free", 1, ids=pilot_batch.read_ids(ids))
    except ValueError as exc:
        assert "not in the input" in str(exc)
    else:
        raise AssertionError("an unknown ID must stop the run")


def test_reused_quote_retains_original_attempt_and_prompt_change(tmp_path):
    from symsub.pilot_results import accepted_attempt

    prior = tmp_path / "prior"
    current = tmp_path / "passage-007"
    current.mkdir()
    rejected = prior / "passage-001" / "attempt-1"
    accepted = prior / "passage-001" / "attempt-2"
    rejected.mkdir(parents=True)
    accepted.mkdir()
    info = {"model": "m", "codebook_sha256": "codebook", "failures": {}}
    row = {"passage_id": "document-007", "target": "AI regulation"}
    fields = dict(category="external_ai", substance=None, anchor_types=[], content_type=None,
                  status=None, evidence="AI regulation", needs_review=False, review_note=None)
    label = {"passage_id": row["passage_id"], **fields}
    files = {
        prior / "run.json": info,
        prior / "labels.json": [label],
        current / "reused.json": {"source": str(prior), "label": label},
        accepted / "label.json": label,
        accepted / "response.txt": {"labels": [{"id": "P1", **fields}]},
        accepted / "run.json": {"returned_model": "m", "response_id": "ok", "codebook_sha256": "codebook"},
        rejected / "request.json": {"messages": ["first"], "format": {"type": "object"}},
        accepted / "request.json": {"messages": ["corrected"], "format": {"anyOf": []}},
    }
    for file, value in files.items():
        file.write_text(json.dumps(value))
    assert accepted_attempt(current, row, label, info, {}) == {
        "accepted_attempt": 2, "retry_count": 1, "retry_changed_messages": True, "retry_changed_schema": True,
    }


def test_preparation_uses_corpus_boundaries_without_source_html(tmp_path):
    from symsub.prepare_pilot import prepare, read_csv, write_csv

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    c = {"cik": "1", "fy": "2024", "accession": "annual"}
    write_csv(corpus / "passage_filings.csv", [{**c, "status": "ok", "n_ai_units": "1"}])
    write_csv(corpus / "passages.csv", [{**c, "document": "a.htm", "section": "other", "passage_id": "annual-1",
              "text": "9% and ACME uses AI.", "prev_text": "Growth of", "next_text": ""}])
    firms = tmp_path / "firms.csv"
    write_csv(firms, [{"cik": "1", "name": "ACME"}])
    rules = tmp_path / "mask.json"
    rules.write_text(json.dumps({"1": ["ACME"]}))
    output = tmp_path / "out"
    prepare(corpus, tmp_path / "absent-raw-filings", rules, output, firms_path=firms)
    row, = read_csv(output / "passages.csv")
    assert row["target"] == "9% and the Company uses AI." and row["previous"] == "Growth of"
    assert json.loads((output / "preparation.json").read_text())["target_boundaries"] == "corpus"


def test_local_run_resumes_with_a_larger_context_but_not_another_model_setting(tmp_path, monkeypatch):
    import pytest

    source = tmp_path / "input.csv"
    with source.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["passage_id", "target", "section", "previous", "following"])
        writer.writeheader()
        writer.writerow(dict(passage_id="a", section="other", target="AI rule", previous="", following=""))
    book = tmp_path / "codebook.md"
    book.write_text("book")
    seen = []
    monkeypatch.setattr(pilot_batch, "local_model_info", lambda model, local=None: {"llamacpp_model": "q.gguf"})

    def classify(row, folder, *args, local=None, **kwargs):
        seen.append(local)
        folder.mkdir(parents=True)
        raise ValueError("context limit")

    monkeypatch.setattr(pilot_batch, "classify_local", classify)
    base = {"backend": "llamacpp", "think": True}
    out = tmp_path / "run"
    pilot_batch.run(source, book, out, "local:35b", 1, ollama=True, local={**base, "num_ctx": 24576})
    pilot_batch.run(source, book, out, "local:35b", 1, ollama=True,
                    local={**base, "num_ctx": 65536, "num_predict": 32768})
    assert seen[-1]["num_ctx"] == 65536 and seen[-1]["num_predict"] == 32768
    with pytest.raises(ValueError, match="different inputs"):
        pilot_batch.run(source, book, out, "local:35b", 1, ollama=True, local={**base, "think": "high", "num_ctx": 65536})
