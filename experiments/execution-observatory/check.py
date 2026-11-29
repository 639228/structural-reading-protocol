"""One-command acceptance run. Standard library only; never edits tracked inputs."""
import argparse
import io
import json
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path
from obs.cli import HOME, smoke
from obs.events import write_json, read_json, read_chain
from obs.source_loader import ROOT, sha
from protection import ProtectedFiles

BASELINE = "f43f80ee1023b816c97cee33945e3513e3744253"
MVP_PREFIX = "experiments/execution-observatory/"


def baseline_json(relative):
    return json.loads(subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASELINE}:{MVP_PREFIX}{relative}"]))


def run_summary(manifest, events, routes, audited):
    return {"status": manifest["status"], "decision": manifest["decision"],
            "R8_audit": audited["operation_results"].get("R8", "NOT_STARTED"),
            "R8_stop": [e["reason_ja"] for e in events if e["type"] == "OP_STOPPED" and e.get("operation_id") == "R8"],
            "013_commits": sum(e["type"] == "DECISION_COMMITTED" and e.get("operation_id") == "0-13" for e in events),
            "013_registrations": sum(r["type"] == "REGISTERED" and r.get("operation_id") == "0-13" for r in routes),
            "013_external_refs": sum(e["type"] == "SOURCE_RETRIEVED" and e.get("section") == "0-13" and e.get("purpose") == "CONTROLLER_GATE_REFERENCE" for e in events)}


def baseline_comparison(acceptance, runs):
    old = baseline_json("runs/latest_summary.json")
    old_cases = {c["case"]: c for c in old["cases"]}
    rows = []
    for current in acceptance["cases"]:
        old_id = old_cases[current["case"]]["run_id"]
        base = f"runs/{old_id}/"
        def old_chain(name):
            raw = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASELINE}:{MVP_PREFIX}{base}{name}"])
            return [json.loads(line) for line in raw.splitlines() if line]
        before = run_summary(baseline_json(base + "manifest.json"), old_chain("events.jsonl"),
                             old_chain("audit_route.jsonl"), baseline_json(base + "audit.json"))
        path = runs / current["run_id"]
        after = run_summary(read_json(path / "manifest.json"), read_chain(path / "events.jsonl"),
                            read_chain(path / "audit_route.jsonl"), read_json(path / "audit.json"))
        rows.append({"case": current["case"], "before_run_id": old_id, "after_run_id": path.name,
                     "before": before, "after": after})
    changed = subprocess.check_output(["git", "-C", str(ROOT), "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", BASELINE])
    tree = subprocess.check_output(["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "-z", BASELINE])
    result = {"baseline": BASELINE, "baseline_added_files": len([x for x in changed.split(b"\0") if x]),
              "baseline_tree_total_files": len([x for x in tree.split(b"\0") if x]), "cases": rows,
              "method": "Before: immutable baseline Git blobs. After: new runs. Historical evidence not rewritten."}
    write_json(runs / "baseline-comparison.json", result)
    return result


def acceptance_report(output, result):
    protection = result.get("protection") or {}
    tests = result.get("tests") or {}
    lines = ["# LF正本・39ファイル保護検査", "",
             f"全体結果: **{result['status']}**", f"検証時HEAD: `{result['git_commit']}`",
             f"固定baseline: `{BASELINE}`", "",
             f"テスト: 総数{tests.get('run', 0)} / 成功{tests.get('success', 0)} / 失敗{tests.get('failures', 0)} / エラー{tests.get('errors', 0)} / skip{tests.get('skipped', 0)}。",
             f"A 固定baselineの生バイト一致: **{protection.get('baseline_match', {}).get('status', 'UNCONFIRMED')}**",
             f"B 実行前後の生バイト不変性: **{protection.get('runtime_immutability', {}).get('status', 'UNCONFIRMED')}**",
             f"SourceLoaderコード不変: {result.get('source_loader_unchanged', False)}", "",
             "対象39パスと期待バイト列は固定baseline由来。現在のHEADや実測値に基準を追従させません。",
             "欠落・読取不能はFAIL。実行前後に同じファイルが欠落していてもPASSにしません。",
             "旧CRLF記録・既存protected-files.json・過去の実行証拠は変更せず、この検証専用ディレクトリへ保存しました。",
             "[独立したA/B検査記録](protection-lf.json) / [テスト出力](test-results.txt)", ""]
    if result.get("exception_type"):
        lines.append("検証中の例外: " + result["exception_type"] + "。事後測定と検査記録はfinallyで実施。")
    acceptance = result.get("acceptance")
    if acceptance:
        lines += ["", "| ケース | 起動判断 | verify | audit | 証拠 |", "|---|---|---|---|---|"]
        for row in acceptance["cases"]:
            lines.append(f"| {row['case']} | {row['decision']} | {row['verify']} | {row['audit']} | [report_ja.md](runs/{row['run_id']}/report_ja.md) |")
        lines += ["", "## 規範原本（実ファイル生バイト）", ""]
        for key, source in acceptance["sources"].items():
            lines += [f"- {key}: `{source['path']}`", f"  - 実測SHA256: `{source['actual_sha256']}`",
                      f"  - 期待SHA256: `{source['expected_sha256']}` / 判定: **{source['status']}**"]
        real = read_json(output / "runs" / acceptance["real_run_id"] / "manifest.json")
        lines += ["", f"実API: **{acceptance['real_provider_status']}** / 呼出{real['api_calls']}回 / 停止理由 `{acceptance.get('real_hold_reason')}`。",
                  "mockの成功は実LLM能力や全Protocol準拠を証明しません。共有ゲートreplayの限界も変わりません。",
                  "[固定baselineとのケース比較](runs/baseline-comparison.json)"]
    else:
        lines += ["", "テスト不成功・事前保護不一致・例外時はスモークを実施しません。"]
    (output / "report_ja.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_check(output, suite=None, guard=None, smoke_runner=smoke):
    """A new output directory per attempt; finally records protection on failure."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    stream = io.StringIO()
    before, result = None, {"status": "FAIL", "tests": None, "acceptance": None,
                            "git_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"]).decode().strip()}
    try:
        guard = guard or ProtectedFiles()
        before = guard.snapshot()
        if guard.evaluate(before, before)["baseline_match"]["status"] != "PASS":
            raise ValueError("Protected baseline preflight failed")
        if suite is None:
            suite = unittest.defaultTestLoader.discover(str(HOME / "tests"))
        tested = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        result["tests"] = {"run": tested.testsRun, "success": tested.testsRun - len(tested.failures) - len(tested.errors) - len(tested.skipped),
                           "failures": len(tested.failures), "errors": len(tested.errors), "skipped": len(tested.skipped),
                           "successful": tested.wasSuccessful()}
        # Never proceed from a failed suite or a changed protected input.
        interim = guard.evaluate(before, guard.snapshot())
        if tested.wasSuccessful() and all(interim[k]["status"] == "PASS" for k in ("baseline_match", "runtime_immutability")):
            result["acceptance"] = smoke_runner(output / "runs")
            baseline_comparison(result["acceptance"], output / "runs")
        loader_bytes = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASELINE}:{MVP_PREFIX}obs/source_loader.py"])
        result["source_loader_unchanged"] = sha(loader_bytes) == sha((HOME / "obs/source_loader.py").read_bytes())
    except Exception as exc:
        # Do not persist arbitrary exception strings, which may contain secrets.
        result["exception_type"] = type(exc).__name__
    finally:
        if guard is not None and before is not None:
            protection = guard.evaluate(before, guard.snapshot())
            result["protection"] = protection
            write_json(output / "protection-lf.json", protection)
        tests = result.get("tests") or {}
        acceptance = result.get("acceptance") or {}
        protection = result.get("protection") or {}
        passed = (not result.get("exception_type") and tests.get("successful") and acceptance.get("mock_success")
                  and result.get("source_loader_unchanged")
                  and all(protection.get(k, {}).get("status") == "PASS" for k in ("baseline_match", "runtime_immutability")))
        result["status"] = "PASS" if passed else "FAIL"
        (output / "test-results.txt").write_text(stream.getvalue(), encoding="utf-8")
        write_json(output / "check-result.json", result)
        acceptance_report(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description="Offline Unit 1 acceptance; historical 103 tests are separate")
    parser.add_argument("--history-evidence", type=Path, help="Reuse a successful pinned 103-test result after source hash verification")
    args = parser.parse_args()
    from unit1_check import run
    return 0 if run(history_reference=args.history_evidence)["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
