import csv
import json
import re
import time

from symsub import issuer_rules, pilot_batch


def test_issuer_rules_mask_names_tickers_and_ampersand_variants():
    issuer_rules.WORDS.update({"smart", "extreme"})
    rules = issuer_rules.rules_for(["MARSH & MCLENNAN COMPANIES, INC."], ["MMC"])
    masked = re.compile("|".join(rules), re.I).sub("the Company", "Marsh McLennan and Marsh & McLennan Companies, Inc.")
    assert masked == "the Company and the Company"
    rules = issuer_rules.rules_for(["HDFC BANK LTD"], ["HDB"])
    assert re.compile("|".join(rules), re.I).sub("X", "HDFC and HDB, but hdfc stays") == "X and X, but hdfc stays"
    # A one-word core that is an English word matches only in Title or UPPER case.
    rules = issuer_rules.rules_for(["EXTREME NETWORKS INC"], [])
    assert re.compile("|".join(rules), re.I).sub("X", "Extreme Networks faces extreme weather") == "X faces extreme weather"
    # Common acronyms across many firms are not used as tickers.
    assert issuer_rules.rules_for(["C3 AI INC"], ["API"], generic_caps={"API"}) == issuer_rules.rules_for(["C3 AI INC"], [])


def test_requests_are_evenly_spaced(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    with source.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["passage_id", "target", "section", "previous", "following"])
        writer.writeheader()
        for i in range(4):
            writer.writerow(dict(passage_id=str(i), section="other", target="AI " * 70000, previous="", following=""))
    book = tmp_path / "codebook.md"
    book.write_text("book")
    sent = []

    def model(row, folder, rules, name, correction, **kw):
        sent.append(time.monotonic())
        folder.mkdir()
        label = dict(passage_id=row["passage_id"], category="not_ai", anchors=None, substance=None, anchor_types=[],
                     content_type=None, status=None, evidence=None, needs_review=False, review_note=None)
        (folder / "label.json").write_text(json.dumps(label))
        return label

    monkeypatch.setattr(pilot_batch, "classify_one", model)
    monkeypatch.setattr(pilot_batch, "checked", lambda label, row, schema: label)
    assert pilot_batch.run(source, book, tmp_path / "run", "test:free", 4, max_requests_per_minute=600)
    gaps = [b - a for a, b in zip(sorted(sent), sorted(sent)[1:])]
    assert len(sent) == 4 and min(gaps) >= 0.09
