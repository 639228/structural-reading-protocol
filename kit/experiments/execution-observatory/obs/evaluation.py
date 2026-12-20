"""Read-only assessment of an existing run; optional narrow pinned-gate replay."""
import ast
import json
import subprocess
import sys
from pathlib import Path
from .events import read_json, read_chain, safe_evidence, write_json
from .source_loader import ROOT, sha
from .auditor import audit

HISTORICAL_HEAD = "e0c4225a73b153dfff383d59b6a14517e2cbf670"


def fingerprints(path):
    return {p.relative_to(path).as_posix(): sha(p.read_bytes())
            for p in sorted(path.rglob('*')) if p.is_file()}


from .legacy_profile import identity as historical_code_identity


def _compare(directory, raw, saved, identity, result):
    gate_path = directory / "evidence/work/external_gate.json"
    # This is deliberately one approved pure-function revision, not a general
    # bundle/checkout runner. Its sole dependency is the standard re module.
    tree = ast.parse(raw)
    imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    if any(not isinstance(n, ast.Import) or [a.name for a in n.names] != ['re'] for n in imports):
        return {**result, "reason_code": "HISTORICAL_DEPENDENCIES_UNSUPPORTED"}
    ns = {'__name__': 'pinned_historical_gate'}
    exec(compile(raw, '<pinned-historical-gate>', 'exec'), ns)
    events = read_chain(directory / 'events.jsonl')
    signs = [e for e in events if e['type'] == 'SIGN_OBSERVED']
    if len(signs) != 1:
        return {**result, "reason_code": "HISTORICAL_INPUT_UNCONFIRMED"}
    extracts = {k: read_json(safe_evidence(directory, ref)) for k, ref in saved['norm_refs'].items()}
    observed = ns['external_gate'](read_json(directory / 'evidence/input/case.json'),
                                  signs[0]['candidate'], saved['norm_refs'], ns['policy_evidence'](extracts))
    return {**result, "status": "PASS" if observed == saved else "FAIL",
            "reason_code": "EXACT_GATE_OUTPUT_COMPARISON", "source_sha256": sha(raw),
            "implementation_identity": identity,
            "saved_gate_sha256": sha(gate_path.read_bytes()), "actual_output": observed,
            "compared_fields": "all gate output fields; not Controller event history"}


def replay_gate(directory, revision, *, synthetic_derivation=None, persisted=None, sources=None):
    if persisted is not None:
        from .persisted import assess_proof
        return assess_proof(directory, None, revision, sources, persisted, synthetic_derivation)["historical_replay"]
    result = {"status": "UNCONFIRMED", "scope": "GATE_ONLY", "requested_revision": revision,
              "full_environment": "UNCONFIRMED", "python_used_now": sys.version,
              "scope_limit": "固定ゲートの保存入力再実行のみ。当時のPython/Controller全履歴/実LLM再生成は再現していない。"}
    if revision != HISTORICAL_HEAD:
        return {**result, "reason_code": "HISTORICAL_REVISION_UNSUPPORTED"}
    directory = Path(directory)
    gate_path = directory / 'evidence/work/external_gate.json'
    if not gate_path.exists():
        return {**result, "reason_code": "NO_SAVED_GATE"}
    saved = read_json(gate_path)
    if 'gate_contract' in saved:
        return {**result, "reason_code": "NOT_HISTORICAL_GATE_SHAPE"}
    try:
        raw = subprocess.check_output(['git', '-C', str(ROOT), 'show',
                                      revision + ':experiments/execution-observatory/obs/gate.py'], stderr=subprocess.DEVNULL)
        from .provenance import required_identity
        required, identity = required_identity(directory, raw, synthetic_derivation)
        if not required:
            identity = historical_code_identity(directory, raw)
        if identity is None:
            return {**result, "reason_code": "HISTORICAL_CODE_IDENTITY_UNCONFIRMED"}
        comparison = _compare(directory, raw, saved, identity, result)
        if "actual_output" in comparison:
            from .provenance import confirm
            confirm(directory, identity)
        return comparison
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError, TypeError):
        return {**result, "reason_code": "HISTORICAL_ENVIRONMENT_OR_INPUT_UNAVAILABLE"}


def evaluate(directory, output, replay_revision=None, *, sources=None, synthetic_derivation=None, persisted=None):
    if persisted is not None:
        from .persisted import assess_proof
        return assess_proof(directory, output, replay_revision, sources, persisted, synthetic_derivation)
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if not directory.is_dir() or output.exists() or output.is_relative_to(directory) or directory.is_relative_to(output):
        raise ValueError('Evaluation requires a new directory outside the source run')
    before = fingerprints(directory)
    result = audit(directory, sources=sources)
    if replay_revision is not None:
        result['historical_replay'] = (replay_gate(directory, replay_revision, synthetic_derivation=synthetic_derivation) if result['integrity']['status'] == 'PASS'
                                       else {"status": "NOT_EVALUATED", "scope": "NONE", "reason_code": "INTEGRITY_NOT_VERIFIED"})
    after = fingerprints(directory)
    if before != after:
        raise ValueError('Source evidence changed during evaluation')
    result['evaluation_identity'] = {
        'source_run': str(directory), 'source_files_sha256': before, 'source_unchanged': True,
        'code_sha256': {p.name: sha(p.read_bytes()) for p in Path(__file__).parent.glob('*.py')},
        'git_commit_reference': subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD']).decode().strip(),
        'note': 'Code hashes identify uncommitted evaluator changes; commit alone is not its identity.'}
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'assessment.json', result)
    (output / 'report_ja.md').write_text(
        '# 既存証拠の別保存評価\n\n'
        f"対象: {directory}\n\n"
        f"- 証拠完全性: {result['integrity']['status']}\n"
        f"- 歴史的再現: {result['historical_replay']['status']} / {result['historical_replay']['scope']}\n"
        f"- 規範評価: {result['normative_assessment']['status']}\n"
        '- 元証拠は全ファイルSHA256で前後不変。既存audit/reportは変更していない。\n'
        '- 肯定必要性validator・一般自由文・完全歴史環境は未確認。\n\n'
        + '\n'.join(f"- {f['verdict']}: {f['reason_ja']}" for f in result['findings']) + '\n', encoding='utf-8')
    return result
