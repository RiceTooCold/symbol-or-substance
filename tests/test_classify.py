import json

import pytest

from symsub.classify import parse_labels


NO_ANCHORS = dict.fromkeys(("named_system", "specified_task", "number", "governance_body", "policy",
                            "named_counterparty"))


def external_label(id):
    return {"id": id, "category": "ai_mention", "anchors": dict(NO_ANCHORS),
            "content_type": None, "status": None, "evidence": "AI legislation",
            "needs_review": False, "review_note": None}


def legacy_label(id):
    return {"id": id, "category": "external_ai", "substance": None, "anchor_types": [],
            "content_type": None, "status": None, "evidence": "AI legislation",
            "needs_review": False, "review_note": None}


def own_label(**anchors):
    return {"id": "P1", "category": "ai_claim", "anchors": {**NO_ANCHORS, **anchors},
            "content_type": "internal_process", "status": "in_use", "evidence": "uses AI",
            "needs_review": False, "review_note": None}


def test_checklist_derives_substance_and_anchor_types_from_quotes():
    row = {"passage_id": "x", "target": "The Company uses AI to triage claims in its Claims Hub."}
    label, = parse_labels(json.dumps({"labels": [own_label(named_system="Claims Hub",
                                                          specified_task="triage claims")]}), [row])
    assert label["substance"] == "substantive"
    assert label["anchor_types"] == ["named_system", "specified_task"]
    label, = parse_labels(json.dumps({"labels": [own_label()]}), [row])
    assert label["substance"] == "symbolic" and label["anchor_types"] == []


def test_checklist_ignores_model_supplied_substance_and_rejects_unquoted_anchor():
    row = {"passage_id": "x", "target": "The Company uses AI."}
    claimed = {**own_label(), "substance": "substantive", "anchor_types": ["number"]}
    assert parse_labels(json.dumps({"labels": [claimed]}), [row])[0]["substance"] == "symbolic"
    with pytest.raises(ValueError, match="Anchor named_system"):
        parse_labels(json.dumps({"labels": [own_label(named_system="Claims Hub")]}), [row])
    with pytest.raises(ValueError, match="every anchor must be null"):
        quoted = {**external_label("P1"), "anchors": {**NO_ANCHORS, "policy": "uses AI"}}
        parse_labels(json.dumps({"labels": [quoted]}), [row])


def test_schema_can_be_required_and_legacy_runs_still_parse():
    row = {"passage_id": "x", "target": "AI legislation changes."}
    assert parse_labels(json.dumps({"labels": [legacy_label("P1")]}), [row])[0]["anchor_types"] == []
    with pytest.raises(ValueError, match="fields"):
        parse_labels(json.dumps({"labels": [legacy_label("P1")]}), [row], "checklist")
    with pytest.raises(ValueError, match="fields"):
        parse_labels(json.dumps({"labels": [external_label("P1")]}), [row], "legacy")


def test_labels_link_back_to_target_even_when_model_reorders():
    rows = [{"passage_id": i, "target": "AI legislation changes."} for i in ("first", "second")]
    result = parse_labels(json.dumps({"labels": [external_label("P2"), external_label("P1")]}), rows)
    assert [r["passage_id"] for r in result] == ["first", "second"]
    with pytest.raises(ValueError, match="ID"):
        parse_labels(json.dumps({"labels": [external_label("P1")] * 2}), rows)


def test_rejects_evidence_borrowed_from_context():
    row = {"passage_id": "first", "target": "Competitors use AI.", "previous": "AI legislation changes."}
    with pytest.raises(ValueError, match="Evidence"):
        parse_labels(json.dumps({"labels": [external_label("P1")]}), [row])


def test_classification_sends_one_blind_request_per_passage(tmp_path, monkeypatch):
    import csv
    import io

    from symsub import classify

    inputs = tmp_path / "passages.csv"
    with inputs.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["passage_id", "section", "target", "previous", "following"])
        for i in (1, 2):
            writer.writerow([f"secret-id-{i}", "other", f"AI legislation {i}", "before", "after"])
    book = tmp_path / "book.md"
    book.write_text("Test codebook")
    seen = []

    def fake_urlopen(request, timeout):
        messages = json.loads(request.data)["messages"]
        assert "secret-id" not in str(messages)
        record = json.loads(messages[1]["content"])
        assert record["id"] == "P1" and record["CONTEXT"] == {"before": "before", "after": "after"}
        seen.append(record["TARGET"])
        message = {"content": json.dumps({"labels": [external_label("P1")]})}
        reply = {"choices": [{"message": message, "finish_reason": "stop"}],
                 "usage": {"total_tokens": 25, "cost": 0}}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(classify, "urlopen", fake_urlopen)
    out = tmp_path / "run"
    classify.classify(inputs, out, book, "model:free")
    assert seen == ["AI legislation 1", "AI legislation 2"]
    labels = json.loads((out / "labels.json").read_text())
    assert [r["passage_id"] for r in labels] == ["secret-id-1", "secret-id-2"]
    summary = json.loads((out / "run.json").read_text())
    assert summary["attempts"] == 2 and summary["reported_usage"]["total_tokens"] == 50


def test_quote_retry_keeps_context_and_puts_only_target_in_final_message(tmp_path, monkeypatch):
    import io

    from symsub import classify

    row = {"passage_id": "local-id", "section": "other", "previous": "Prior sentence.",
           "target": "AI legislation changes.", "following": "Next sentence."}

    def fake_urlopen(request, timeout):
        messages = json.loads(request.data)["messages"]
        assert json.loads(messages[1]["content"]) == {"CONTEXT": {"before": row["previous"], "after": row["following"]}}
        assert json.loads(messages[2]["content"]) == {"id": "P1", "SECTION": row["section"], "TARGET": row["target"]}
        reply = {"choices": [{"message": {"content": json.dumps({"labels": [external_label("P1")]})},
                              "finish_reason": "stop"}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(classify, "urlopen", fake_urlopen)
    result = classify.classify_one(row, tmp_path / "attempt", "Same codebook", "model:free",
                                   "Evidence is not a nonempty verbatim substring of TARGET")
    assert result["evidence"] in row["target"]


def test_stream_requires_final_usage_and_joins_only_answer_text():
    import io

    from symsub.classify import read_stream

    events = [
        {"id": "example", "model": "m", "choices": [{"delta": {"reasoning": "ignored"}}]},
        {"choices": [{"delta": {"content": "ab"}}]},
        {"choices": [{"delta": {"content": "c"}, "finish_reason": "stop"}]},
        {"usage": {"cost": 0, "total_tokens": 5}, "choices": []},
    ]
    body = b"".join(b"data: " + json.dumps(event).encode() + b"\n\n" for event in events)
    reply = read_stream(io.BytesIO(body + b"data: [DONE]\n"))
    assert reply["choices"] == [{"finish_reason": "stop", "message": {"content": "abc"}}]
    assert (reply["id"], reply["model"], reply["usage"]["cost"]) == ("example", "m", 0)
    with pytest.raises(ConnectionError):
        read_stream(io.BytesIO(b"data: [DONE]\n"))


def test_ollama_uses_the_same_blind_prompt_and_saves_its_native_receipt(tmp_path, monkeypatch):
    import io
    from symsub import ollama_pilot
    from symsub.classify import passage_messages

    row = {"passage_id": "private-id", "section": "other", "previous": "before",
           "target": "AI legislation affects competitors.", "following": "after"}
    def reply(req, timeout):
        assert req.full_url == "http://127.0.0.1:11434/api/chat"
        assert "Authorization" not in req.headers
        payload = json.loads(req.data)
        assert payload["messages"] == passage_messages(row, "English codebook")
        assert "private-id" not in str(payload)
        assert payload["options"]["num_ctx"] >= 10000
        return io.BytesIO(json.dumps({
            "model": "local:8b", "created_at": "receipt-time", "done": True, "done_reason": "stop",
            "prompt_eval_count": 160, "eval_count": 40,
            "message": {"content": json.dumps({"labels": [external_label("P1")]})},
        }).encode())

    monkeypatch.setattr(ollama_pilot, "urlopen", reply)
    attempt = tmp_path / "attempt"
    annotation = ollama_pilot.classify_local(row, attempt, "English codebook", "local:8b",
                                             model_info={"ollama_digest": "pinned"})
    receipt = json.loads((attempt / "run.json").read_text())
    assert annotation["passage_id"] == "private-id"
    assert receipt["response_id"] == "receipt-time" and receipt["ollama_digest"] == "pinned"
    assert receipt["usage"]["total_tokens"] == 200 and receipt["usage"]["cost"] == 0


def test_typographic_retry_still_allows_every_original_excerpt(tmp_path):
    import re
    from symsub.ollama_pilot import quote_retry_hint

    previous = tmp_path / "attempt-1"
    previous.mkdir()
    (previous / "response.txt").write_text(json.dumps({"labels": [{"evidence": "AI-driven tools"}]}))
    target = "AI‑driven tools support testing."
    hint, pattern = quote_retry_hint(tmp_path / "attempt-2", target)
    assert hint == "AI‑driven tools" and not re.fullmatch(pattern, "AI-driven tools")
    assert all(re.fullmatch(pattern, target[i:j]) for i in range(len(target)) for j in range(i+1, len(target)+1))
    # An ASCII hyphen elsewhere in TARGET must remain possible.
    assert quote_retry_hint(tmp_path / "attempt-2", target + " Test-case.") == (hint, None)


def test_verbatim_retry_offers_substring_without_filling_in_an_answer(tmp_path):
    from symsub.ollama_pilot import quote_retry_hint
    attempt = tmp_path / "attempt-1"
    attempt.mkdir()
    quote = "we rely on third parties for AI functions."
    (attempt / "response.txt").write_text(json.dumps({"labels": [{"evidence": quote}]}))
    hint, pattern = quote_retry_hint(tmp_path / "attempt-2", "We also rely on third parties for AI functions.")
    assert hint == "rely on third parties for AI functions." and pattern is None


def test_quote_retry_retains_prior_category_constraint(tmp_path, monkeypatch):
    import io
    from symsub.ollama_pilot import classify_local
    previous = tmp_path / "attempt-1"
    previous.mkdir()
    (previous / "error.json").write_text(json.dumps({"error": "Invalid ai_claim attributes"}))
    row = dict(passage_id="annual-7", section="risk_factors", target="AI legislation changes.", previous="", following="")
    def reply(req, timeout):
        payload = json.loads(req.data)
        assert "anyOf" in payload["format"]["properties"]["labels"]["items"]
        assert json.loads(payload["messages"][-1]["content"])["TARGET"] == row["target"]
        return io.BytesIO(json.dumps({"model": "local:8b", "created_at": "test", "done": True, "done_reason": "stop",
            "prompt_eval_count": 100, "eval_count": 30, "message": {"content": json.dumps({"labels": [external_label("P1")]})}}).encode())
    monkeypatch.setattr("symsub.ollama_pilot.urlopen", reply)
    result = classify_local(row, tmp_path / "attempt-3", "Same rules", "local:8b",
                            "Evidence is not a nonempty verbatim substring of TARGET", model_info={})
    assert result["category"] == "ai_mention"


def test_literal_choices_ground_quotes_and_keep_prior_exact_long_excerpts(tmp_path):
    from symsub.ollama_pilot import literal_evidence_choices
    previous = tmp_path / "attempt-1"
    previous.mkdir()
    quote = "uses AI to rank incoming claims"
    target = "ACME uses AI to rank incoming claims daily. A committee reviews errors."
    (previous / "response.txt").write_text(json.dumps({"labels": [{"evidence": quote}]}))
    choices = literal_evidence_choices(tmp_path / "attempt-7", target)
    assert all(s in target for s in choices)
    assert {quote, "rank incoming claims", "A committee reviews errors.", target} <= set(choices)


def test_checklist_quotes_match_across_curly_and_straight_apostrophes():
    row = {"passage_id": "x", "target": "The Company\u2019s Falcon platform\u2019s AI algorithms detect threats."}
    label = {**own_label(named_system="Falcon platform's AI"), "evidence": "Company's Falcon platform"}
    assert parse_labels(json.dumps({"labels": [label]}), [row])[0]["substance"] == "substantive"


def test_other_providers_use_their_endpoint_and_key(tmp_path, monkeypatch):
    import io

    from symsub import classify

    row = {"passage_id": "p", "section": "other", "previous": "", "target": "AI legislation changes.", "following": ""}
    seen = []

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data)
        seen.append((request.full_url, request.unredirected_hdrs.get("Authorization"), payload))
        reply = {"choices": [{"message": {"content": json.dumps({"labels": [external_label("P1")]})},
                              "finish_reason": "stop"}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(classify, "urlopen", fake_urlopen)
    classify.classify_one(row, tmp_path / "o", "rules", "some-model", api_key="k", provider="openai")
    classify.classify_one(row, tmp_path / "m", "rules", "muse-ember-1.1", api_key="k", provider="meta")
    (o_url, o_auth, o_payload), (m_url, _, m_payload) = seen
    assert o_url == "https://api.openai.com/v1/chat/completions" and o_auth == "Bearer k"
    assert "max_tokens" not in o_payload and o_payload["max_completion_tokens"] == 7000
    assert "temperature" not in o_payload and m_payload["temperature"] == 0
    assert "reasoning" not in o_payload and "reasoning" not in m_payload
    assert m_url == "https://api.meta.ai/v1/chat/completions" and m_payload["model"] == "muse-ember-1.1"
    run = json.loads((tmp_path / "o" / "run.json").read_text())
    assert run["provider"] == "openai" and run["endpoint"] == o_url


def test_checklist_requires_new_names_but_rereads_pre_rename_output():
    row = {"passage_id": "x", "target": "AI legislation changes."}
    old = {**external_label("P1"), "category": "external_ai"}
    assert parse_labels(json.dumps({"labels": [old]}), [row])[0]["category"] == "external_ai"
    with pytest.raises(ValueError, match="non-claim"):
        parse_labels(json.dumps({"labels": [old]}), [row], "checklist")
    old_claim = {**own_label(), "category": "own_ai"}
    row = {"passage_id": "x", "target": "The Company uses AI."}
    assert parse_labels(json.dumps({"labels": [old_claim]}), [row])[0]["substance"] == "symbolic"


def test_llamacpp_sends_the_same_prompt_with_thinking_and_reads_openai_usage(tmp_path, monkeypatch):
    import io
    from symsub import ollama_pilot
    from symsub.classify import passage_messages

    row = {"passage_id": "p-9", "section": "other", "previous": "", "target": "AI legislation affects competitors.",
           "following": ""}
    def reply(req, timeout):
        assert req.full_url == "http://127.0.0.1:8080/v1/chat/completions" and timeout >= 1800
        payload = json.loads(req.data)
        assert payload["messages"] == passage_messages(row, "English codebook")
        assert payload["chat_template_kwargs"] == {"enable_thinking": True} and payload["max_tokens"] == 16384
        assert payload["response_format"]["json_schema"]["schema"]["properties"]["labels"]
        return io.BytesIO(json.dumps({
            "id": "chatcmpl-1", "model": "served.gguf",
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"labels": [external_label("P1")]})}}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 300},
        }).encode())

    monkeypatch.setattr(ollama_pilot, "urlopen", reply)
    local = {"backend": "llamacpp", "think": True, "num_ctx": 24576, "num_predict": 16384}
    label = ollama_pilot.classify_local(row, tmp_path / "a", "English codebook", "local:35b",
                                        model_info={"llamacpp_model": "q.gguf"}, local=local)
    receipt = json.loads((tmp_path / "a" / "run.json").read_text())
    assert label["passage_id"] == "p-9" and receipt["usage"]["total_tokens"] == 1200
    assert receipt["endpoint"].endswith("/v1/chat/completions") and receipt["llamacpp_model"] == "q.gguf"


def test_llamacpp_context_overflow_is_a_passage_error_not_a_service_error(tmp_path, monkeypatch):
    import io
    import pytest
    from urllib.error import HTTPError
    from symsub import ollama_pilot

    def reply(req, timeout):
        body = io.BytesIO(b'{"error":{"code":400,"message":"the request exceeds the available context size"}}')
        raise HTTPError(req.full_url, 400, "Bad Request", {}, body)

    monkeypatch.setattr(ollama_pilot, "urlopen", reply)
    row = {"passage_id": "long", "section": "other", "previous": "", "target": "AI " * 10, "following": ""}
    with pytest.raises(ValueError, match="context limit"):
        ollama_pilot.classify_local(row, tmp_path / "a", "rules", "m", model_info={}, local={"backend": "llamacpp"})
