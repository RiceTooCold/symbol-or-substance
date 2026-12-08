"""Run the same blinded classification prompt against a locally installed Ollama model."""

import hashlib
import json
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from .classify import ANCHORS, CONTENT, STATUS, parse_labels, passage_messages, save_json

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


def label_schema(*, enforce_category_fields=False, enforce_governance_status=False):
    def nullable_enum(values):
        return {"enum": [*sorted(values), None]}

    fields = {
        "id": {"enum": ["P1"]},
        "category": {"enum": ["own_ai", "external_ai", "not_ai"]},
        "substance": nullable_enum(["substantive", "symbolic"]),
        "anchor_types": {"type": "array", "items": {"enum": sorted(ANCHORS)}},
        "content_type": nullable_enum(CONTENT),
        "status": nullable_enum(STATUS),
        "evidence": {"type": "string"},
        "needs_review": {"type": "boolean"},
        "review_note": {"type": ["string", "null"]},
    }
    label = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    if enforce_category_fields or enforce_governance_status:
        own = {**fields, "category": {"enum": ["own_ai"]}, "substance": {"enum": ["symbolic", "substantive"]},
               "content_type": {"enum": sorted(CONTENT)}, "status": {"enum": sorted(STATUS)}}
        other = {**fields, "category": {"enum": ["external_ai", "not_ai"]},
                 **{key: {"type": "null"} for key in ("substance", "content_type", "status")},
                 "anchor_types": {"type": "array", "items": {"enum": sorted(ANCHORS)}, "maxItems": 0}}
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


def classify_local(row, folder, rules, model, correction=None, *, model_info):
    folder.mkdir(parents=True, exist_ok=False)
    category_error = bool(correction and ("own_ai attributes" in correction or "non-own AI" in correction))
    governance_error = bool(correction and "Governance requires status not_stated" in correction)
    if category_error:
        correction += (" Choose the category independently. For every own_ai entry, including symbolic entries,"
                       " choose one content_type and one status from the codebook. Use not_stated when the"
                       " stage is unspecified. Both fields are null for external_ai and not_ai.")
    payload = {"model": model, "messages": passage_messages(row, rules, correction), "stream": False,
               "format": label_schema(enforce_category_fields=category_error, enforce_governance_status=governance_error),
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
    label = parse_labels(content, [row])[0]
    save_json(folder / "label.json", label)
    return label
