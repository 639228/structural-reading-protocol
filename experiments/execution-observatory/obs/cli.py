import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from .controller import Controller
from .events import read_json, write_json
from .auditor import audit, verify, report

HOME = Path(__file__).resolve().parents[1]


def resolve_run(value, runs):
    path = Path(value)
    return path if path.is_dir() else Path(runs) / value


def smoke(runs, prefix=None, model=None):
    if model is not None:
        raise ValueError("Smoke is offline-only; explicit API runs are separate")
    prefix = prefix or datetime.now(timezone.utc).strftime("unit1-smoke-%Y%m%dT%H%M%S%f")
    results = []
    for label, fixture, expected in (("A", "r8_start", "NO_START"), ("B", "r8_no_start", "NO_START"),
                                     ("C", "r8_violation", "HOLD"), ("C-clean", "r8_violation", "HOLD")):
        path = Controller(runs).run(read_json(HOME / "fixtures" / (fixture + ".json")), run_id=prefix + "-" + label)
        manifest = read_json(path / "manifest.json")
        checked = verify(path)
        results.append({"case": label, "run_id": path.name, "decision": manifest["decision"],
                        "verify": checked["status"], "audit": audit(path)["verdict"],
                        "expectation_met": manifest["decision"] == expected and checked["status"] == "PASS"})
    result = {"mock_success": all(r["expectation_met"] for r in results), "cases": results,
              "real_provider_status": "REAL_PROVIDER_NOT_TESTED", "api_calls": 0,
              "scope": "Current Unit1 smoke. Old C work/route oracles remain historical/wiring tests; positive validator is unsupported."}
    # A new prefix is required for each smoke; no overwrite of the historical latest summary.
    target = Path(runs) / (prefix + "-summary.json")
    with target.open("xb") as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2).encode())
    return result


class ProofParser(argparse.ArgumentParser):
    def error(self, message):
        from .persisted import failure
        print(json.dumps(failure(2,message)))
        super().error(message)


def main(argv=None):
    import sys
    tokens = list(sys.argv[1:] if argv is None else argv)
    options = ("--proof-manifest","--expected-proof-sha256","--execution-id","--target-id","--proof-map")
    explicit = any(token.split("=",1)[0] in options for token in tokens)
    parser_type = ProofParser if explicit else argparse.ArgumentParser
    parser = parser_type(description="External Protocol/Trigger Execution Observatory (limited MVP)")
    parser.add_argument("--runs-dir", type=Path, default=HOME / "runs")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--fixture", type=Path, required=True)
    run.add_argument("--provider", choices=("mock", "openai"), default="mock")
    run.add_argument("--model")
    run.add_argument("--reasoning")
    run.add_argument("--temperature", type=float)
    run.add_argument("--max-api-calls", type=int, default=5)
    run.add_argument("--timeout", type=float, default=30)
    run.add_argument("--run-id")
    run.add_argument("--mock-fault", choices=("prediction-debt", "self-report", "fabricated-candidate", "provider-error"))
    def source_options(parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--source-root", type=Path, help="Directory containing both verified originals")
        group.add_argument("--source-map", type=Path, help="JSON protocol/trigger paths relative to the map")
    for command in ("verify", "audit"):
        command_parser = sub.add_parser(command, description="Writes into run. For saved evidence use evaluate --output NEW.")
        command_parser.add_argument("run_id")
        source_options(command_parser)
    for command in ("report",):
        sub.add_parser(command).add_argument("run_id")
    ev = sub.add_parser("evaluate", allow_abbrev=False)
    source_options(ev)
    for option in options:
        ev.add_argument(option)
    ev.add_argument("run_id")
    ev.add_argument("--output", type=Path, required=True)
    ev.add_argument("--replay-gate-commit")
    sample = sub.add_parser("smoke")
    sample.add_argument("--prefix")
    sample.add_argument("--model", help="Unsupported: smoke is offline/mock only; supplying a model is rejected")
    args = parser.parse_args(tokens)
    if explicit:
        from .persisted import Proof, failure
        from .relocation import SourceSpec
        from .evaluation import evaluate
        if args.command != "evaluate" or any(not t or t.endswith("=") for t in tokens):
            result = failure(2,"PROOF_CONFIGURATION")
        else:
            proof = Proof(args.proof_manifest,args.expected_proof_sha256,args.execution_id,args.target_id,args.proof_map)
            result = evaluate(Path(args.run_id),args.output,args.replay_gate_commit,persisted=proof,
                              sources=SourceSpec(args.source_root,args.source_map))
        print(json.dumps(result,ensure_ascii=False))
        return result["exit_code"]
    from .relocation import SourceSpec
    sources = None
    if getattr(args, "source_root", None) or getattr(args, "source_map", None):
        sources = SourceSpec(args.source_root, args.source_map)
    try:
        if args.command == "evaluate":
            from .evaluation import evaluate
            result = evaluate(resolve_run(args.run_id, args.runs_dir), args.output, args.replay_gate_commit, sources=sources)
            print(json.dumps({"output": str(args.output), "integrity": result["integrity"]["status"], "historical_replay": result["historical_replay"]["status"], "normative_assessment": result["normative_assessment"]["status"]}, ensure_ascii=False))
            return 0 if result["integrity"]["status"] == "PASS" else 1
        if args.command == "run":
            path = Controller(args.runs_dir).run(read_json(args.fixture), args.provider, args.model,
                                                 args.max_api_calls, args.timeout, args.mock_fault,
                                                 args.run_id, args.reasoning, args.temperature)
            manifest = read_json(path / "manifest.json")
            print(json.dumps({"run_id": path.name, "status": manifest["status"],
                              "report": str(path / "report_ja.md")}, ensure_ascii=False))
            return 2 if manifest["status"] == "HOLD" else 0
        if args.command == "smoke":
            result = smoke(args.runs_dir, args.prefix, args.model)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["mock_success"] else 1
        path = resolve_run(args.run_id, args.runs_dir)
        if args.command == "report":
            print(report(path))
            return 0
        result = verify(path, sources=sources) if args.command == "verify" else audit(path, sources=sources)
        write_json(path / (args.command + ".json"), result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status", result.get("verdict")) in ("PASS", "PASS_LIMITED") else 1
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": type(exc).__name__, "status": "HOLD"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
