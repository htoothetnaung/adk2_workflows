"""Run management, native ADK execution, independent grading and replay."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import random
import time
import uuid

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .browser import BrowserDriver
from .config import WorkflowConfig
from .metrics import BudgetExceeded, Ledger, summarize
from .providers import actor_model, classifier, credentials
from .scenarios import CASES, SourceUnavailable, grade, source_oracle
from .store import get_store
from .workflow import Runtime, build_replay_workflow, build_workflow

ACTIVE: dict[str, asyncio.Task] = {}
TERMINAL = {"complete", "failed", "cancelled", "interrupted", "budget_exhausted"}


def safe_error(exc):
    if isinstance(exc, (BudgetExceeded, SourceUnavailable)):
        return str(exc)
    status = getattr(exc, "status_code", None)
    if status is None and getattr(exc, "response", None) is not None:
        status = exc.response.status_code
    message = str(exc).lower()
    hint = "Check endpoint access, credentials, quota, supported model and input. No fallback model was used."
    if "invalidated" in message or "authentication" in message or "401" in message:
        hint = "Provider authentication failed (HTTP 401). Replace the server API key and confirm account access; no fallback was used."
    elif "location" in message or "region" in message or "country" in message:
        hint = "The provider rejected the request's region/location. Check account and regional endpoint access."
    elif "model" in message and ("not found" in message or "does not exist" in message or "not available" in message):
        hint = "The configured model is unavailable to this account. No substitute model was used."
    elif isinstance(exc, TimeoutError) or "timeout" in message or "timed out" in message:
        hint = "A browser/model deadline was exceeded. Partial observations and usage are retained."
    elif "browser" in message and ("install" in message or "executable" in message):
        hint = "Install the browser dependency group and Chromium; see the Browser benchmark README."
    return f"{type(exc).__name__}" + (f" (HTTP {status})" if status else "") + f": {hint}"


async def _native_run(workflow, on_event, timeout):
    sessions = InMemorySessionService()
    sid = str(uuid.uuid4())
    await sessions.create_session(app_name="browser_decision_benchmark", user_id="browser-research", session_id=sid)
    runner = Runner(app_name="browser_decision_benchmark", agent=workflow, session_service=sessions)
    try:
        async with asyncio.timeout(timeout):
            async for event in runner.run_async(user_id="browser-research", session_id=sid,
                    new_message=types.Content(role="user", parts=[types.Part(text="Run the configured public browser research task.")])):
                info = event.node_info
                record = {"type": "adk_event", "node": info.name if info else event.author,
                          "route": event.actions.route if event.actions else None,
                          "error": bool(event.error_message),
                          "state_keys": list(event.actions.state_delta) if event.actions else []}
                if event.actions and "browser_completion" in event.actions.state_delta:
                    record["judgment"] = event.actions.state_delta["browser_completion"]
                on_event(record)
                if event.error_message:
                    raise RuntimeError(event.error_message)
    finally:
        await runner.close()


async def run_trial(store, rid, case, variant, request, ledger, oracle):
    tid = str(uuid.uuid4())
    started = time.perf_counter()
    calls_start = len(ledger.calls)
    def emit(payload):
        store.event(rid, {"trial_id": tid, "case_id": case.id, "variant": variant, **payload})
    config = WorkflowConfig(variant=variant, evidence_mode=request.evidence_mode)
    record = {"id": tid, "case_id": case.id, "variant": variant, "evidence_mode": request.evidence_mode,
              "scope": "workflow", "config": config.model_dump(), "status": "running", "claims": []}
    emit({"type": "trial_started", "trial": record})
    driver = BrowserDriver(store.artifact_dir(rid, tid), emit)
    runtime = Runtime(case=case, config=config, driver=driver, ledger=ledger, emit=emit)
    cancelled = False
    error = None
    try:
        workflow = build_workflow(config, runtime)
        await _native_run(workflow, emit, config.task_timeout_seconds)
        record["status"] = runtime.status
    except asyncio.CancelledError as exc:
        cancelled = True
        error = exc
        record["status"] = "cancelled"
    except BudgetExceeded as exc:
        error = exc
        record["status"] = "budget_exhausted"
    except Exception as exc:
        error = exc
        calls = ledger.calls[calls_start:]
        record["status"] = "budget_exhausted" if ledger.exhausted else "environment_failure" if not calls else "provider_failure" if calls[-1]["status"] == "error" else "error"
    finally:
        try:
            await asyncio.wait_for(asyncio.shield(driver.close()), timeout=15)
        except Exception as exc:
            emit({"type": "cleanup_error", "error_type": type(exc).__name__})
        for client in runtime.clients:
            await client.aclose()
    if error:
        record["error"] = safe_error(error)
    proposal = runtime.proposal
    fields = [item.model_dump() for item in proposal.fields] if proposal else []
    citations = proposal.citations if proposal else []
    record["grade"] = grade(case, oracle, fields, citations, driver.visited)
    record["claimed_complete"] = runtime.status == "complete"
    for claim in runtime.claims:
        claim["gold_route"] = "complete" if grade(case, oracle, claim["fields"], claim["citations"], claim["visited"])["success"] else "incomplete"
        claim["evidence_hash"] = hashlib.sha256(json.dumps(claim["evidence"], sort_keys=True).encode()).hexdigest()
    record.update(claims=runtime.claims, fields=fields, citations=citations, visited=driver.visited,
                  actions=driver.actions, action_attempts=runtime.actions_taken, recovery_attempts=runtime.rejections,
                  tool_errors=runtime.tool_errors, browser_ms=round(driver.browser_ms, 2), browser_startup_ms=driver.startup_ms,
                  latency_ms=round((time.perf_counter() - started) * 1000, 2),
                  calls=copy.deepcopy(ledger.calls[calls_start:]))
    record["verifier_latency_ms"] = sum(call["latency_ms"] for call in record["calls"] if call["role"] == "verifier")
    record["estimated_usd"] = sum(call["estimated_usd"] for call in record["calls"]) if all(call["estimated_usd"] is not None for call in record["calls"]) else None
    store.trial(rid, record)
    if cancelled:
        raise asyncio.CancelledError()
    return record


def replay_dataset(store, source_id, case_ids):
    source = store.get(source_id)
    if not source or source["status"] not in TERMINAL:
        raise ValueError("Choose a completed or stopped source run")
    data = []
    seen = set()
    initial_seen = set()
    for trial in source["trials"]:
        if trial["case_id"] not in case_ids or trial.get("scope") != "workflow":
            continue
        for claim in trial.get("claims", []):
            key = claim["evidence_hash"]
            if key not in seen:
                data.append({"evidence": claim["evidence"], "gold_route": claim["gold_route"], "hash": key,
                             "source_run": source_id, "source_trial": trial["id"], "screenshot": claim["screenshot"],
                             "case_id": trial["case_id"], "provenance": "actual_completion_claim"})
                seen.add(key)
        # A real initial browser observation before any answer is proposed is
        # an incomplete checkpoint. It is data replay, never a fake response.
        for event in _all_events(store, source_id):
            if event.get("trial_id") == trial["id"] and event["type"] == "observation":
                signature = (trial["case_id"], event["observation"].get("content_hash"))
                if signature in initial_seen:
                    break
                initial_seen.add(signature)
                evidence = {"task": CASES[trial["case_id"]].public(), "observation": event["observation"],
                            "visited_urls": [event["observation"]["url"]], "action_history": [],
                            "feedback": "", "proposed_answer": None}
                key = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
                if key not in seen:
                    data.append({"evidence": evidence, "gold_route": "incomplete", "hash": key,
                                 "source_run": source_id, "source_trial": trial["id"],
                                 "screenshot": event["observation"]["screenshot"], "case_id": trial["case_id"],
                                 "provenance": "actual_initial_page_no_answer"})
                    seen.add(key)
                break
    if not data:
        raise ValueError("The source run has no captured public browser observations")
    return data


def _all_events(store, rid):
    after = 0
    while batch := store.events(rid, after):
        yield from batch
        after = batch[-1]["seq"]


async def replay_trial(store, rid, item, variant, request, ledger):
    tid = str(uuid.uuid4())
    started = time.perf_counter()
    offset = len(ledger.calls)
    config = WorkflowConfig(variant=variant, evidence_mode=request.evidence_mode, execution_scope="replay")
    clients = []
    selected_route = None
    def emit(payload):
        store.event(rid, {"trial_id": tid, "case_id": item["case_id"], "variant": variant, **payload})
    emit({"type": "trial_started", "trial": {"id": tid, "case_id": item["case_id"], "variant": variant, "scope": "replay"}})
    evidence = item["evidence"]
    content = evidence
    if request.evidence_mode == "vision":
        image = store.root / "artifacts" / item["source_run"] / item["source_trial"] / item["screenshot"]
        content = types.Content(role="user", parts=[types.Part(text=json.dumps(evidence, ensure_ascii=False)),
                                types.Part.from_bytes(data=image.read_bytes(), mime_type="image/png")])
    def receive_route(route):
        nonlocal selected_route
        selected_route = route
    status = "complete"
    error = None
    try:
        workflow = build_replay_workflow(config, content,
            llm_instance=actor_model(ledger, role="verifier") if variant == "llm_verifier" else None,
            classifier_instance=classifier(config, ledger, clients) if variant != "llm_verifier" else None,
            on_route=receive_route)
        await _native_run(workflow, emit, 60)
    except asyncio.CancelledError:
        status, error = "cancelled", "Run cancelled; partial usage retained."
    except BudgetExceeded as exc:
        status, error = "budget_exhausted", safe_error(exc)
    except Exception as exc:
        calls = ledger.calls[offset:]
        status = "budget_exhausted" if ledger.exhausted else "provider_failure" if calls and calls[-1]["status"] == "error" else "error"
        error = safe_error(exc)
    finally:
        for client in clients:
            await client.aclose()
    calls = copy.deepcopy(ledger.calls[offset:])
    correct = selected_route == item["gold_route"]
    record = {"id": tid, "case_id": item["case_id"], "variant": variant, "evidence_mode": request.evidence_mode,
              "scope": "replay", "status": status, "error": error, "route": selected_route,
              "gold_route": item["gold_route"], "evidence_hash": item["hash"], "provenance": item["provenance"],
              "source_run": item["source_run"], "source_trial": item["source_trial"],
              "screenshot": item["screenshot"], "evidence": evidence,
              "grade": {"success": correct, "field_accuracy": float(correct)},
              "claimed_complete": selected_route == "complete", "calls": calls,
              "estimated_usd": sum(call["estimated_usd"] for call in calls) if all(call["estimated_usd"] is not None for call in calls) else None,
              "latency_ms": round((time.perf_counter() - started) * 1000, 2),
              "verifier_latency_ms": sum(call["latency_ms"] for call in calls)}
    store.trial(rid, record)
    if status == "cancelled":
        raise asyncio.CancelledError()
    return record


async def execute_run(rid, request):
    store = get_store()
    ledger = Ledger(request.budget_usd, emit=lambda payload: store.event(rid, payload))
    records = []
    planned = 0
    status = "complete"
    store.status(rid, "running")
    try:
        repetitions = 1 if request.mode == "showcase" else request.repetitions
        if request.mode == "replay":
            data = replay_dataset(store, request.replay_run_id, request.case_ids)
            jobs = [(item, variant) for _ in range(repetitions) for item in data for variant in request.variants if variant != "agent_only"]
        else:
            jobs = [(case_id, variant) for _ in range(repetitions) for case_id in request.case_ids for variant in request.variants]
        random.Random(request.seed).shuffle(jobs)
        planned = len(jobs)
        store.event(rid, {"type": "schedule", "total_trials": len(jobs), "budget_usd": request.budget_usd})
        oracles = {}
        for index, (case_or_item, variant) in enumerate(jobs):
            store.event(rid, {"type": "progress", "index": index + 1, "total": len(jobs)})
            if request.mode == "replay":
                record = await replay_trial(store, rid, case_or_item, variant, request, ledger)
            else:
                case = CASES[case_or_item]
                if case.id not in oracles:
                    try:
                        oracles[case.id] = await source_oracle(case)
                        store.event(rid, {"type": "source_checked", "case_id": case.id, "url": case.source_url})
                    except SourceUnavailable as exc:
                        oracles[case.id] = exc
                if isinstance(oracles[case.id], SourceUnavailable):
                    record = {"id": str(uuid.uuid4()), "case_id": case.id, "variant": variant, "scope": "workflow",
                              "evidence_mode": request.evidence_mode, "status": "environment_failure", "latency_ms": 0,
                              "estimated_usd": 0, "calls": [], "error": str(oracles[case.id]), "claimed_complete": False}
                    store.trial(rid, record)
                else:
                    record = await run_trial(store, rid, case, variant, request, ledger, oracles[case.id])
            records.append(record)
            if record["status"] == "budget_exhausted":
                status = "budget_exhausted"
                break
            if any(call["role"] == "actor" and call.get("error_type") == "AuthenticationError" for call in record.get("calls", [])):
                status = "failed"
                store.event(rid, {"type": "error", "message": "Browser actor authentication failed. Remaining trials were not scheduled; replace OPENAI_API_KEY before retrying."})
                break
    except asyncio.CancelledError:
        status = "cancelled"
    except Exception as exc:
        status = "failed"
        store.event(rid, {"type": "error", "message": safe_error(exc)})
    finally:
        persisted = store.get(rid)
        records = persisted["trials"] if persisted else records
        if status == "complete" and records and all(row["status"] in {"error", "provider_failure", "environment_failure"} for row in records):
            status = "failed"
        report = {"run_id": rid, "status": status, "config": request.model_dump(), "summary": summarize(records),
                  "recorded_trials": len(records), "calls": len(ledger.calls), "accounted_budget_usd": ledger.accounted,
                  "planned_trials": planned, "unattempted_trials": max(0, planned - len(records)),
                  "measured_usage_calls": sum(call["usage"] is not None for call in ledger.calls),
                  "cost_notice": "USD values are standard list-price estimates from measured usage. Unknown usage stays unavailable; conservative call reservations still count against the scheduling budget. Local browser time is reported separately, not priced as an API tool fee.",
                  "accuracy_notice": "Independent source-backed grading; public-site failures are reported separately. Single runs and small samples do not establish superiority.",
                  "replay_notice": "Captured-evidence replay runs real endpoints. Initial-page/no-answer checkpoints are easy negative examples; inspect provenance and sample balance before interpreting accuracy.",
                  "statistics_notice": "Wilson 95% intervals describe trial outcomes under a binomial assumption; repetitions of the same task may be correlated. Field accuracy is a macro-average over graded tasks. p95 uses nearest rank; small samples do not provide a stable tail estimate.",
                  "adk_version": "2.14.0"}
        store.status(rid, status, report)
        ACTIVE.pop(rid, None)


def start_run(request):
    if any(not task.done() for task in ACTIVE.values()):
        raise ValueError("A browser benchmark is already running. Cancel it or wait before starting another.")
    if any(case_id not in CASES for case_id in request.case_ids):
        raise ValueError("Unknown browser scenario")
    if request.mode == "replay" and request.variants == ["agent_only"]:
        raise ValueError("Replay evaluates verifiers; select at least one verifier variant")
    missing = [key for key, present in credentials(request.variants, actor=request.mode != "replay").items() if not present]
    if missing:
        raise ValueError("Configure server credentials: " + ", ".join(missing))
    store = get_store()
    if request.mode == "replay":
        replay_dataset(store, request.replay_run_id, request.case_ids)
    rid = store.create(request.model_dump())
    ACTIVE[rid] = asyncio.create_task(execute_run(rid, request))
    return {"id": rid, "status": "queued"}


def cancel_run(rid):
    task = ACTIVE.get(rid)
    if task and not task.done():
        task.cancel()
        return {"id": rid, "status": "cancelling"}
    run = get_store().get(rid)
    if not run:
        raise KeyError(rid)
    return {"id": rid, "status": run["status"]}
