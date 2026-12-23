"""Run a resumable pilot on the same blinded inputs, with bounded request concurrency."""

import argparse
import hashlib
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError

from .classify import (
    MODEL,
    GATEWAY_PROFILES,
    PROVIDERS,
    LABEL_SCHEMAS,
    resolve_gateway_profile,
    classify_one,
    load_passages,
    request_totals,
    save_json,
    validate,
    write_review_csv,
)
from .ollama_pilot import LOCAL_DEFAULTS, classify_local, local_model_info

try:
    from fcntl import LOCK_EX, LOCK_NB, flock
except ImportError:  # Windows
    import msvcrt

    LOCK_EX = LOCK_NB = 0

    def flock(lock_file, _operation):
        lock_file.seek(0)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise BlockingIOError(str(exc)) from exc


def read_json(path):
    return json.loads(path.read_text())


def checked(label, row, schema):
    record = dict(label)
    if record.pop("passage_id") != row["passage_id"]:
        raise ValueError("Unexpected result ID")
    validate({**record, "id": "P1"}, row["target"], schema)
    return label


def read_ids(path):
    """Read passage IDs, one per line; blank lines are ignored."""
    ids = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError(f"Expected distinct passage IDs, one per line, in {path}")
    return ids


RERUN_SETTINGS = {"local_num_ctx", "local_num_predict", "local_url"}


def run(inputs, book, out, model, workers, previous_inputs=None, previous_run=None, *, api_key=None, ollama=False,
        gateway_profile=None, schema="checklist", ids=None, provider="kilo", max_requests_per_minute=None,
        local=None):
    if schema not in LABEL_SCHEMAS:
        raise ValueError(f"Unknown label schema: {schema}")
    if provider not in PROVIDERS or (ollama and provider != "kilo"):
        raise ValueError(f"Unknown or inapplicable provider: {provider}")
    if workers < 1 or (not ollama and provider == "kilo" and not model.endswith(":free")) or (ollama and api_key):
        raise ValueError("Use a local model, a free Kilo model or another provider, and at least one worker")
    if ollama and gateway_profile:
        raise ValueError("The gateway profile applies only to gateway runs")
    if local and not ollama:
        raise ValueError("Local model settings apply only to local runs")
    local_info = local_model_info(model, local) if ollama else {}
    # Record only settings that differ from the defaults, so earlier local runs still resume.
    local_info.update({"local_" + k: v for k, v in (local or {}).items() if LOCAL_DEFAULTS.get(k) != v})
    gateway_settings = {} if ollama else {"gateway_profile": resolve_gateway_profile(model, gateway_profile)}
    provider_settings = {"provider": provider} if provider != "kilo" else {}
    rows = load_passages(inputs)
    selection = {}
    if ids is not None:
        wanted = set(ids)
        unknown = wanted - {r["passage_id"] for r in rows}
        if unknown:
            raise ValueError(f"{len(unknown)} listed IDs are not in the input, e.g. {sorted(unknown)[0]}")
        rows = [r for r in rows if r["passage_id"] in wanted]
        selection = {"selected_ids_sha256": hashlib.sha256("\n".join(sorted(wanted)).encode()).hexdigest(),
                     "selected_passages": len(rows)}
    rules = book.read_text()
    settings = {
        **local_info,
        **gateway_settings,
        **provider_settings,
        "requested_model": model,
        "label_schema": schema,
        "codebook_sha256": hashlib.sha256(rules.encode()).hexdigest(),
        "input_sha256": hashlib.sha256(inputs.read_bytes()).hexdigest(),
        **selection,
    }
    out.mkdir(parents=True, exist_ok=True)
    meta = out / "configuration.json"
    if meta.exists():
        existing = read_json(meta)
        if not ollama:
            existing.setdefault("gateway_profile", resolve_gateway_profile(model))
        existing.setdefault("label_schema", "legacy")  # runs from before the schema option
        existing_local = bool(existing.get("ollama_digest") or existing.get("llamacpp_model"))
        # A larger context or output limit may finish passages that failed; each attempt's request.json records it.
        if existing_local != ollama or any(existing.get(k) != v for k, v in settings.items() if k not in RERUN_SETTINGS):
            raise ValueError("This run was created with different inputs, model or codebook")
    else:
        save_json(meta, {**settings, "started_utc": datetime.now(timezone.utc).isoformat()})
    reuse = {}
    if previous_inputs or previous_run:
        if not (previous_inputs and previous_run):
            raise ValueError("Reusing outputs needs the original inputs and run directory")
        prior = read_json(previous_run / "run.json")
        if (
            prior["model"] != model
            or (not ollama and prior.get("gateway_profile", resolve_gateway_profile(model)) != gateway_settings["gateway_profile"])
            or prior.get("ollama_digest") != local_info.get("ollama_digest")
            or prior.get("label_schema", "legacy") != schema
            or prior["codebook_sha256"] != settings["codebook_sha256"]
            or prior["input_sha256"] != hashlib.sha256(previous_inputs.read_bytes()).hexdigest()
        ):
            raise ValueError("Reference run is incompatible")
        old_rows = {r["passage_id"]: r for r in load_passages(previous_inputs)}
        for label in read_json(previous_run / "labels.json"):
            reuse[label["passage_id"]] = (old_rows[label["passage_id"]], label)
    if max_requests_per_minute is not None and max_requests_per_minute <= 0:
        raise ValueError("The request rate must be positive")
    stop = threading.Event()
    cooldown = 0.0
    next_slot = 0.0
    lock = threading.Lock()

    def pace():
        # Space requests evenly: providers count bursts, and one 429 pauses every worker.
        nonlocal next_slot
        if not max_requests_per_minute:
            return
        with lock:
            now = time.monotonic()
            slot = max(now, next_slot)
            next_slot = slot + 60 / max_requests_per_minute
        time.sleep(slot - now)

    def one(item):
        nonlocal cooldown
        idx, row = item
        ident = row["passage_id"]
        dest = out / f"passage-{idx:03d}"
        dest.mkdir(exist_ok=True)
        saved = dest / "reused.json"
        if saved.exists():
            return "reused", checked(read_json(saved)["label"], row, schema)
        valid = list(dest.glob("attempt-*/label.json"))
        if len(valid) > 1:
            raise ValueError(f"Multiple accepted responses for {ident}")
        if valid:
            return "cached", checked(read_json(valid[0]), row, schema)
        if ident in reuse and row == reuse[ident][0]:
            label = checked(reuse[ident][1], row, schema)
            save_json(saved, {"source": str(previous_run), "label": label})
            return "reused", label
        if stop.is_set():
            return "deferred", None
        attempts = sorted(dest.glob("attempt-*"), key=lambda p: int(p.name.split("-")[1]))
        count = int(attempts[-1].name.split("-")[1]) if attempts else 0
        correction = None
        for attempt in reversed(attempts):
            if (attempt / "response.txt").is_file() and (attempt / "error.json").is_file():
                correction = read_json(attempt / "error.json")["error"]
                break
        for step in range(5):
            while True:
                if stop.is_set():
                    return "deferred", None
                with lock:
                    delay = cooldown - time.monotonic()
                if delay <= 0:
                    break
                time.sleep(min(delay, 2))
            folder = dest / f"attempt-{count+step+1}"
            if not ollama:
                pace()
            try:
                if ollama:
                    return "new", classify_local(row, folder, rules, model, correction, model_info=local_info,
                                                 schema=schema, local=local)
                return "new", classify_one(row, folder, rules, model, correction, api_key=api_key, schema=schema,
                                           **provider_settings, **gateway_settings)
            except (HTTPError, URLError, TimeoutError, ConnectionError, HTTPException) as exc:
                error = str(exc)
                save_json(folder / "error.json", {"error": error})
                if isinstance(exc, (TimeoutError, ConnectionError, HTTPException)) or isinstance(
                    getattr(exc, "reason", None), (TimeoutError, ConnectionError)
                ):
                    continue
                if isinstance(exc, URLError) and not isinstance(exc, HTTPError) and isinstance(exc.reason, OSError):
                    # Lost network or DNS: pause every worker and retry rather than ending the batch.
                    with lock:
                        cooldown = max(cooldown, time.monotonic() + 30 * (step + 1))
                    continue
                if isinstance(exc, HTTPError) and exc.code == 429:
                    detail = read_json(folder / "run.json").get("api_error", "")
                    if "PROMOTION_MODEL_LIMIT_REACHED" in detail:
                        stop.set()
                        return "quota_reached", None
                if isinstance(exc, HTTPError) and exc.code in {408, 429, 500, 502, 503, 504}:
                    wait = exc.headers.get("Retry-After", "")
                    delay = max(10 * (step + 1), int(wait) if wait.isdigit() else 0)
                    with lock:
                        cooldown = max(cooldown, time.monotonic() + delay)
                    if step >= 2 and exc.code in {429, 503}:
                        stop.set()
                    continue
                stop.set()
                return "service_error", None
            except (ValueError, TypeError, KeyError) as exc:
                correction = str(exc)
                if "verbatim substring of TARGET" in correction:
                    correction += " Re-evaluate the final paragraph and all its labels independently."
                    if step >= 1:
                        correction += " Quote one exact contiguous phrase from the final TARGET. Recheck its location."
                save_json(folder / "error.json", {"error": str(exc)})
        return "unresolved", None

    counts = Counter()
    result = {}
    missing = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(one, item): item[1]["passage_id"] for item in enumerate(rows, 1)}
        for job in as_completed(jobs):
            ident = jobs[job]
            state, label = job.result()
            counts[state] += 1
            if label:
                result[ident] = label
            else:
                missing[ident] = state
            n = sum(counts.values())
            if n % 20 == 0 or state in {"unresolved", "service_error"}:
                print(n, "/", len(rows), dict(counts), flush=True)
    labels = [result[r["passage_id"]] for r in rows if r["passage_id"] in result]
    completed = [r for r in rows if r["passage_id"] in result]
    summary = {
        **settings,
        "model": model,
        "requested": len(rows),
        "validated": len(labels),
        "states": dict(counts),
        "failures": missing,
        **request_totals(out),
        "finished_utc": datetime.now(timezone.utc).isoformat(),
    }
    save_json(out / "run.json", summary)
    stem = "partial_labels" if missing else "labels"
    save_json(out / (stem + ".json"), labels)
    if labels:
        temp = out / (stem + ".tmp.csv")
        temp.unlink(missing_ok=True)
        write_review_csv(temp, completed, labels)
        temp.replace(out / (stem + ".csv"))
    print(f"Validated {len(labels)}/{len(rows)}: {dict(counts)}", flush=True)
    return not missing


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("inputs", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--codebook", type=Path, default=Path("codebook/codebook.md"))
    cli.add_argument("--model", default=MODEL)
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--previous-inputs", type=Path)
    cli.add_argument("--previous-run", type=Path)
    cli.add_argument("--gateway-profile", choices=GATEWAY_PROFILES, help="Gateway reasoning and response mode")
    cli.add_argument("--label-schema", choices=LABEL_SCHEMAS, default="checklist",
                     help="checklist: quote each anchor (current codebook); legacy: reproduce earlier runs")
    cli.add_argument("--ids", type=Path, help="Classify only the passage IDs listed in this file, one per line")
    cli.add_argument("--provider", choices=sorted(PROVIDERS), default="kilo",
                     help="Chat-completions service; meta and openai read META_API_KEY or OPENAI_API_KEY")
    cli.add_argument("--max-requests-per-minute", type=float,
                     help="Send at most this many requests per minute, evenly spaced (e.g. 125 for a 150/min limit)")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--authenticated", action="store_true", help="Use KILO_API_KEY with the selected free model")
    mode.add_argument("--ollama", action="store_true",
                      help="Use a local model: Ollama at 127.0.0.1:11434, or llama-server with --local-backend llamacpp")
    local = cli.add_argument_group("local models (with --ollama)")
    local.add_argument("--local-backend", choices=["ollama", "llamacpp"], default="ollama",
                       help="llamacpp: llama.cpp's llama-server (default 127.0.0.1:8080), e.g. for split GGUF files")
    local.add_argument("--local-url", help="Base URL of the local server")
    local.add_argument("--think", default="false",
                       help="Reasoning: false (default), true, or low/medium/high for gpt-oss")
    local.add_argument("--num-ctx", type=int, default=LOCAL_DEFAULTS["num_ctx"],
                       help="Context size; prompts reaching it are rejected. For llamacpp, match the server's per-slot context")
    local.add_argument("--num-predict", type=int, default=LOCAL_DEFAULTS["num_predict"],
                       help="Maximum output tokens, reasoning included (default 2048; use about 16384 with --think)")
    a = cli.parse_args()
    think = {"false": False, "true": True}.get(a.think.lower(), a.think.lower())
    local = {"backend": a.local_backend, "think": think, "num_ctx": a.num_ctx, "num_predict": a.num_predict,
             **({"url": a.local_url} if a.local_url else {})}
    local = {k: v for k, v in local.items() if LOCAL_DEFAULTS.get(k) != v} if a.ollama else None
    if not a.ollama and (a.local_backend != "ollama" or a.local_url or think or a.num_ctx != LOCAL_DEFAULTS["num_ctx"]
                         or a.num_predict != LOCAL_DEFAULTS["num_predict"]):
        cli.error("Local model options need --ollama")
    api_key = None
    if a.authenticated or a.provider != "kilo":
        name = PROVIDERS[a.provider][1]
        api_key = os.environ.get(name)
        if not api_key and Path(".env").is_file():
            from dotenv import dotenv_values
            api_key = dotenv_values(".env").get(name)
        if not api_key:
            cli.exit(1, f"Set {name} in the project environment.\n")
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "batch.lock").open("a") as lock_file:
        try:
            flock(lock_file, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            cli.exit(1, "This output directory already has an active classification run.\n")
        success = run(a.inputs, a.codebook, a.out, a.model, a.workers, a.previous_inputs, a.previous_run,
                      api_key=api_key, ollama=a.ollama, gateway_profile=a.gateway_profile,
                      schema=a.label_schema, ids=read_ids(a.ids) if a.ids else None, provider=a.provider,
                      max_requests_per_minute=a.max_requests_per_minute, local=local or None)
    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()
