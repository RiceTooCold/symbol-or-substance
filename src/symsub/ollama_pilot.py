"""Run the same blinded classification prompt against a locally installed Ollama model."""

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher
from urllib.request import Request, urlopen

from .classify import (ANCHOR_KEYS, ANCHORS, CLAIM, CONTENT, LEGACY_CLAIM, LEGACY_MENTION, MENTION, STATUS,
                       parse_labels, passage_messages, save_json)

BASE = "http://127.0.0.1:11434"


def local_model_info(model):
    with urlopen(BASE + "/api/tags", timeout=10) as r:
        installed = json.load(r)["models"]
    found = next((m for m in installed if m["name"] == model), None)
    if found is None or not found.get("digest"):
        raise ValueError(f"Ollama model is not installed: {model}")
    with urlopen(BASE + "/api/version", timeout=10) as r:
        version = json.load(r)["version"]
    return {"ollama_digest": found["digest"], "ollama_version": version}


def label_schema(*, enforce_category_fields=False, enforce_governance_status=False, evidence_pattern=None, evidence_choices=None,
                 schema="checklist"):
    def nullable_enum(values):
        return {"enum": [*sorted(values), None]}

    def anchors(kind):
        return {"type": "object", "properties": {k: kind for k in ANCHOR_KEYS}, "required": ANCHOR_KEYS,
                "additionalProperties": False}

    checklist = schema == "checklist"
    claim, mention = (CLAIM, MENTION) if checklist else (LEGACY_CLAIM, LEGACY_MENTION)
    fields = {
        "id": {"enum": ["P1"]},
        "category": {"enum": [claim, mention, "not_ai"]},
        **({"anchors": anchors({"type": ["string", "null"]})} if checklist else {
            "substance": nullable_enum(["substantive", "symbolic"]),
            "anchor_types": {"type": "array", "items": {"enum": sorted(ANCHORS)}},
        }),
        "content_type": nullable_enum(CONTENT),
        "status": nullable_enum(STATUS),
        "evidence": {"type": "string"},
        "needs_review": {"type": "boolean"},
        "review_note": {"type": ["string", "null"]},
    }
    if evidence_choices:
        fields["evidence"]["enum"] = evidence_choices
    if evidence_pattern:
        fields["evidence"]["pattern"] = evidence_pattern
    label = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    if enforce_category_fields or enforce_governance_status:
        own = {**fields, "category": {"enum": [claim]},
               "content_type": {"enum": sorted(CONTENT)}, "status": {"enum": sorted(STATUS)}}
        other = {**fields, "category": {"enum": [mention, "not_ai"]},
                 "content_type": {"type": "null"}, "status": {"type": "null"}}
        if checklist:
            other["anchors"] = anchors({"type": "null"})
        else:
            own["substance"] = {"enum": ["symbolic", "substantive"]}
            other.update(substance={"type": "null"},
                         anchor_types={"type": "array", "items": {"enum": sorted(ANCHORS)}, "maxItems": 0})
        branches = [own, other]
        if enforce_governance_status:
            branches = [
                {**own, "content_type": {"enum": sorted(CONTENT - {"governance"})}},
                {**own, "content_type": {"enum": ["governance"]}, "status": {"enum": ["not_stated"]}},
                other,
            ]
        label = {"anyOf": [{**label, "properties": branch} for branch in branches]}
    return {"type": "object", "properties": {
        "labels": {"type": "array", "items": label, "minItems": 1, "maxItems": 1}
    }, "required": ["labels"], "additionalProperties": False}


# Folding is only used to diagnose a rejected quote. Acceptance still checks the raw response.
QUOTE_PUNCTUATION = str.maketrans({ch: "-" for ch in "‐‑‒–—−"} | {"‘": "'", "’": "'", "“": '"', "”": '"'})


def quote_retry_hint(folder, target):
    attempt_number = int(folder.name.removeprefix("attempt-"))
    prior_response = folder.parent / f"attempt-{attempt_number-1}" / "response.txt"
    if not prior_response.is_file():
        return None, None
    try:
        quote = json.loads(prior_response.read_text())["labels"][0]["evidence"]
    except (ValueError, TypeError, KeyError, IndexError):
        return None, None
    if not isinstance(quote, str) or not quote or quote in target:
        return None, None
    position = target.translate(QUOTE_PUNCTUATION).find(quote.translate(QUOTE_PUNCTUATION))
    if position < 0:
        # Give the model the overlapping literal words from its own rejected quotation.
        # Never patch the response or use another model's proposed label or evidence.
        matched = SequenceMatcher(None, quote, target, autojunk=False).find_longest_match()
        start, end = matched.b, matched.b + matched.size
        while start < end and start and target[start - 1].isalnum() and target[start].isalnum():
            start += 1
        while end > start and end < len(target) and target[end].isalnum() and target[end - 1].isalnum():
            end -= 1
        excerpt = target[start:end].strip()
        return (excerpt, None) if len(excerpt.split()) >= 3 else (None, None)
    exact = target[position:position + len(quote)]
    if exact == quote:
        return None, None
    # Exclude only characters absent everywhere in TARGET. Every literal excerpt remains possible.
    absent = sorted({a for a, b in zip(quote, exact) if a != b and a not in target})
    pattern = "^[^" + "".join(re.escape(char) for char in absent) + "]*$" if absent else None
    return exact, pattern


def literal_evidence_choices(folder, target):
    """Offer literal spans throughout TARGET after repeated quote-validation failures."""
    words = list(re.finditer(r"\S+", target))
    choices = {target}
    for start, word in enumerate(words):
        for end in words[start:start + 4]:
            choices.add(target[word.start():end.end()])
    choices.update(s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", target) if s.strip())
    for path in folder.parent.glob("attempt-*/response.txt"):
        try:
            proposed = json.loads(path.read_text())["labels"][0]["evidence"]
        except (ValueError, TypeError, KeyError, IndexError):
            continue
        if isinstance(proposed, str) and proposed.strip() and proposed in target:
            choices.add(proposed)
    return sorted(choices)


def classify_local(row, folder, rules, model, correction=None, *, model_info, schema="checklist"):
    folder.mkdir(parents=True, exist_ok=False)
    errors = correction or ""
    if correction:
        # A new validation error should not turn off a constraint needed on an earlier attempt.
        errors += " " + " ".join(json.loads(path.read_text())["error"]
                                 for path in folder.parent.glob("attempt-*/error.json"))
    category_error = any(cue in errors for cue in ("own_ai attributes", "non-own AI", "ai_claim attributes", "non-claim"))
    claim, mention = (CLAIM, MENTION) if schema == "checklist" else (LEGACY_CLAIM, LEGACY_MENTION)
    governance_error = "Governance requires status not_stated" in errors
    if category_error:
        correction += (f" Choose the category independently. For every {claim} entry, including symbolic entries,"
                       " choose one content_type and one status from the codebook. Use not_stated when the"
                       f" stage is unspecified. Both fields are null for {mention} and not_ai.")
    evidence_pattern = None
    if "verbatim substring of TARGET" in errors and correction:
        if "verbatim substring of TARGET" not in correction:
            correction += " Evidence must be a verbatim substring of TARGET."
    if correction and "verbatim substring of TARGET" in correction and folder.name.startswith("attempt-"):
        spelling, evidence_pattern = quote_retry_hint(folder, row["target"])
        if spelling:
            correction += (" Exact text in TARGET corresponding to part or all of your previous quotation is "
                           + json.dumps(spelling, ensure_ascii=False)
                           + ". Choose your label and supporting excerpt independently.")
    choices = None
    if correction and errors.count("verbatim substring of TARGET") >= 6:
        choices = literal_evidence_choices(folder, row["target"])
        correction += " Select an exact excerpt from TARGET. Decide all substantive fields independently."
    payload = {"model": model, "messages": passage_messages(row, rules, correction, schema), "stream": False,
               "format": label_schema(enforce_category_fields=category_error, enforce_governance_status=governance_error,
                                      evidence_pattern=evidence_pattern, evidence_choices=choices, schema=schema),
               "think": False,
               "options": {"temperature": 0, "seed": 42, "num_ctx": 16384, "num_predict": 2048}}
    save_json(folder / "request.json", payload)
    start = time.monotonic()
    receipt = {"endpoint": BASE + "/api/chat", "requested_model": model, **model_info,
               "timestamp_utc": datetime.now(timezone.utc).isoformat(), "passage_id": row["passage_id"],
               "codebook_sha256": hashlib.sha256(rules.encode()).hexdigest(), "passages": 1}
    save_json(folder / "run.json", receipt)
    req = Request(receipt["endpoint"], data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=360) as response:
        result = json.load(response)
    content = result["message"]["content"]
    prompt, completion = result["prompt_eval_count"], result["eval_count"]
    receipt.update(returned_model=result["model"], response_id=result["created_at"],
                   finish_reason=result.get("done_reason"), seconds=round(time.monotonic() - start, 3),
                   usage={"prompt_tokens": prompt, "completion_tokens": completion,
                          "total_tokens": prompt + completion, "cost": 0})
    save_json(folder / "run.json", receipt)
    (folder / "response.txt").write_text(content, encoding="utf-8")
    if result["model"] != model or not result.get("done") or receipt["finish_reason"] != "stop":
        raise ValueError(f"Unexpected or incomplete Ollama response: {receipt['finish_reason']}")
    if prompt >= payload["options"]["num_ctx"]-1:
        raise ValueError("Ollama input reached its configured context limit")
    label = parse_labels(content, [row], schema)[0]
    save_json(folder / "label.json", label)
    return label
