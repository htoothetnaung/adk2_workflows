"""CLI for real navigation preflight, budgeted runs and observation exports."""
import argparse
import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv

from .browser import BrowserDriver
from .config import RunRequest
from .scenarios import CASES, source_oracle
from .service import ACTIVE, _all_events, safe_error, start_run
from .store import get_store


async def preflight():
    store = get_store()
    rid = store.create({"mode": "navigation_preflight"})
    rows = []
    for case in CASES.values():
        try:
            oracle = await source_oracle(case)
            rows.append({"case_id": case.id, "status": "source_available", "source": oracle["required_url"]})
        except Exception as exc:
            rows.append({"case_id": case.id, "status": "environment_failure", "error": safe_error(exc)})
    import uuid
    for cid in ["books_details", "python_json", "wiki_ada"]:
        tid = str(uuid.uuid4())
        driver = BrowserDriver(store.artifact_dir(rid, tid), lambda payload: store.event(rid, {"trial_id": tid, **payload}))
        try:
            await driver.start(CASES[cid].start_url)
            rows.append({"case_id": cid, "status": "navigation_available", "trial_id": tid})
        except Exception as exc:
            rows.append({"case_id": cid, "status": "navigation_failure", "error": safe_error(exc)})
        finally:
            await driver.close()
    store.status(rid, "complete", {"checks": rows})
    return rid


async def main(args):
    if args.preflight:
        rid = await preflight()
    elif args.export_run:
        rid = args.export_run
    else:
        request = RunRequest(mode=args.mode, case_ids=list(CASES) if args.scenario == "all" else [args.scenario],
            variants=args.variants.split(","), evidence_mode=args.evidence, repetitions=args.repetitions,
            seed=args.seed, budget_usd=args.budget, replay_run_id=args.source)
        rid = start_run(request)["id"]
        print("Run:", rid, flush=True)
        try:
            await ACTIVE[rid]
        except asyncio.CancelledError:
            pass
    run = get_store().get(rid)
    if not run:
        raise SystemExit("Run not found")
    payload = {**run, "events": list(_all_events(get_store(), rid))}
    if args.output:
        # Runtime report output, not application source editing.
        Path(args.output).write_text(json.dumps(payload, indent=2))
    if args.csv_output:
        from .api import report_csv
        response = await report_csv(rid)
        Path(args.csv_output).write_bytes(response.body)
    print(json.dumps({"run_id": rid, "status": run["status"], "report": run["report"]}, indent=2))


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--export-run")
    parser.add_argument("--mode", choices=["showcase", "benchmark", "replay"], default="showcase")
    parser.add_argument("--scenario", choices=["all", *CASES], default="books_details")
    parser.add_argument("--variants", default="agent_only,llm_verifier,openai,gemini,jev")
    parser.add_argument("--evidence", choices=["text", "vision"], default="text")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--budget", type=float, default=5)
    parser.add_argument("--source")
    parser.add_argument("--output")
    parser.add_argument("--csv-output")
    asyncio.run(main(parser.parse_args()))
