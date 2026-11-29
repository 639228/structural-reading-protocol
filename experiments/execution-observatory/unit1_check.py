"""Offline Unit 1 acceptance, separate from the frozen 103-test history."""
import io
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from uuid import uuid4
from protection import ProtectedFiles
from obs.source_loader import ROOT, SourceLoader, sha
from obs.events import write_json
from obs.provenance import FreshLaunch, seal, session
from obs.relocation import SourceSpec, saved_run_sources

HOME = Path(__file__).parent
HISTORY = 'e0c4225a73b153dfff383d59b6a14517e2cbf670'


def historical_suite(output, *, fresh=None):
    """One fixed repository revision, not a generic environment restoration API."""
    snapshot = output / 'historical-source'
    snapshot.mkdir()
    paths = subprocess.check_output(['git', '-C', str(ROOT), 'ls-tree', '-r', '--name-only', '-z', HISTORY])
    hashes = {}
    for raw in paths.split(b'\0'):
        if not raw:
            continue
        name = raw.decode()
        prefix = 'experiments/execution-observatory/'
        rel = name.removeprefix(prefix)
        if name.startswith(prefix) and not (rel.startswith(('obs/', 'tests/', 'fixtures/')) or rel in ('check.py', 'protection.py')):
            continue
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = subprocess.check_output(['git', '-C', str(ROOT), 'show', HISTORY + ':' + name])
        target.write_bytes(data)
        hashes[name] = sha(data)
    frozen = snapshot / 'experiments/execution-observatory'
    child = HOME / 'history_child.py'
    git_cmd = ['git', '-C', str(ROOT)]
    mixed = '2096a4ec3617e07809740977d13ce4845cf40d1d:experiments/execution-observatory/obs/controller.py'
    ticket = {'execution_id': fresh.execution_id if fresh is not None else uuid4().hex, 'revision': HISTORY, 'sources': hashes,
              'checkout': subprocess.check_output(git_cmd + ['rev-parse', 'HEAD']).decode().strip(),
              'mixed_controller': sha(subprocess.check_output(git_cmd + ['show', mixed])),
              'entry_sha256': sha(child.read_bytes())}
    write_json(output / 'launch.json', ticket)
    completed = subprocess.run([sys.executable, '-B', str(child), str(frozen), str(output), str(ROOT)],
                               capture_output=True, timeout=300, env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1', 'GIT_CONFIG_COUNT': '2', 'GIT_CONFIG_KEY_1': 'core.longpaths', 'GIT_CONFIG_VALUE_1': 'true', 'GIT_CONFIG_KEY_0': 'safe.directory', 'GIT_CONFIG_VALUE_0': ROOT.as_posix(), 'GIT_DIR': str(ROOT / '.git'), 'GIT_WORK_TREE': str(snapshot)})
    (output / 'historical-process.txt').write_bytes(completed.stdout + completed.stderr)
    result = json.loads((output / 'historical-result.json').read_bytes())
    result.update(revision=HISTORY, source_sha256=hashes, returncode=completed.returncode,
                  execution_kind='NEW_EXECUTION', newly_executed_tests=result['run'],
                  python=sys.version, full_original_environment='UNCONFIRMED')
    write_json(output / 'historical-result.json', result)
    if result['successful'] and completed.returncode == 0:
        result['ledger_sha256'] = seal(output, ticket, child, fresh)
    else:
        result['successful'] = False
    return result


class RecordedResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        self.records.append({'id': test.id(), 'series': getattr(test, 'series', 'unclassified'), 'status': 'RUNNING'})

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records[-1]['status'] = 'PASS'

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.records[-1]['status'] = 'FAIL'

    def addError(self, test, err):
        super().addError(test, err)
        self.records[-1]['status'] = 'ERROR'

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records[-1].update(status='SKIP', reason=reason)


def reuse_history(reference, output):
    """Reuse measured 103-test results only after checking the pinned source bytes."""
    reference = Path(reference).resolve()
    from fixed_supply import pinned_sources, unique
    result_bytes = (reference / 'historical-result.json').read_bytes()
    result = json.loads(result_bytes, object_pairs_hook=unique)
    if result.get('revision') != HISTORY or result.get('run') != 103 or not result.get('successful'):
        raise ValueError('Not a successful pinned 103-test result')
    expected_sources = pinned_sources()
    recorded = result.get('source_sha256')
    if not isinstance(recorded, dict):
        raise ValueError('HISTORICAL_SOURCE_MAP_MISSING')
    if recorded.keys() - expected_sources.keys():
        raise ValueError('HISTORICAL_SOURCE_EXTRA')
    if expected_sources.keys() - recorded.keys():
        raise ValueError('HISTORICAL_SOURCE_MISSING')
    for name, expected in expected_sources.items():
        if recorded[name] != expected:
            raise ValueError('HISTORICAL_EXPECTATION_MISMATCH')
        stored = reference / 'historical-source' / name
        blob = subprocess.check_output(['git', '-C', str(ROOT), 'show', HISTORY + ':' + name])
        if sha(stored.read_bytes()) != expected or sha(blob) != expected:
            raise ValueError('Historical source identity differs')
    for name in ('historical-tests.txt', 'historical-process.txt'):
        shutil.copyfile(reference / name, output / name)
    shutil.copytree(reference / 'historical-runs', output / 'historical-runs')
    result.pop('ledger_sha256', None)
    result.update(execution_kind='REUSED', newly_executed_tests=0)
    result['reused_from'] = str(reference)
    result['reuse_kind'] = 'PREVIOUS_MEASURED_RESULT_NOT_REEXECUTED'
    result['source_result_sha256'] = sha(result_bytes)
    write_json(output / 'historical-result.json', result)
    return result


def run(output=None, history_reference=None, *, proof_receipt=None, trial=None):
    from contextlib import ExitStack
    with ExitStack() as stack:
        return _run(stack, output, history_reference, proof_receipt, trial)


def _run(stack, output, history_reference, proof_receipt, trial):
    from unittest.mock import patch
    output = Path(output or HOME / 'runs' / ('unit1-check-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid4().hex[:8])).resolve()
    output.mkdir(parents=True, exist_ok=False)
    guard = ProtectedFiles()
    before = guard.snapshot()
    stream = io.StringIO()
    summary = {'status': 'FAIL', 'tests_executed': True, 'api_calls': 0}
    print('Verification output: ' + str(output), flush=True)
    try:
        if guard.evaluate(before, before)['baseline_match']['status'] != 'PASS':
            raise ValueError('Protected baseline differs')
        fresh = FreshLaunch(output) if proof_receipt and not history_reference else None
        history = reuse_history(history_reference, output) if history_reference else historical_suite(output, fresh=fresh)
        summary['historical'] = history
        if not history['successful']:
            raise ValueError('Historical suite failed; inspect preserved result')
        suite = unittest.defaultTestLoader.discover(str(HOME / 'tests_unit1'))
        RecordedResult.records = []
        first = HOME / 'runs/first-real-A-20261124-fc5a8d78/case-A'
        stack.enter_context(session(output, history.get('ledger_sha256') if not history_reference else None,
                                    fresh=fresh))
        with (patch.dict(os.environ, {'OBS_UNIT1_OUTPUT': str(output)}),
              saved_run_sources([first], SourceSpec(root=ROOT / 'runtime')),
              patch.object(socket.socket, 'connect', side_effect=AssertionError('NETWORK_DISABLED'))):
            result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=RecordedResult).run(suite)
        summary['tests'] = {'run': result.testsRun, 'success': result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
                            'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped)}
        summary['test_records'] = RecordedResult.records
        summary['series'] = {}
        for record in RecordedResult.records:
            group = summary['series'].setdefault(record['series'], {'run': 0, 'success': 0, 'failures': 0, 'errors': 0, 'skipped': 0})
            group['run'] += 1
            field = {'PASS': 'success', 'FAIL': 'failures', 'ERROR': 'errors', 'SKIP': 'skipped'}.get(record['status'], 'errors')
            group[field] += 1
        summary['unsupported'] = ['available_materials/probe necessity validator', 'B04/full necessity validator', 'AU05/AU07 and general AU06 transition/stop validation', 'general free-text early-work recognition']
        summary['not_executed'] = ['real API', 'original interpreter/full environment historical restoration']
        summary['status'] = 'PASS' if result.wasSuccessful() else 'FAIL'
    except Exception as exc:
        summary['exception_type'] = type(exc).__name__
        summary['exception_detail'] = str(exc)
    finally:
        summary['protection'] = guard.evaluate(before, guard.snapshot())
        source = SourceLoader()
        summary['sources'] = source.inventory
        summary['source_verified'] = source.verified
        summary['code_sha256'] = {p.relative_to(HOME).as_posix(): sha(p.read_bytes()) for folder in ('obs', 'tests_unit1') for p in (HOME / folder).rglob('*.py')}
        if not source.verified or any(summary['protection'][k]['status'] != 'PASS' for k in ('baseline_match', 'runtime_immutability')):
            summary['status'] = 'FAIL'
        (output / 'test-results.txt').write_text(stream.getvalue(), encoding='utf-8')
        write_json(output / 'check-result.json', summary)
        (output / 'report_ja.md').write_text('# 第1単位オフライン受入\n\n' + json.dumps({k: summary.get(k) for k in ('status', 'tests', 'series', 'unsupported', 'not_executed', 'source_verified')}, ensure_ascii=False, indent=2)
                                           + '\n\n歴史103件はhistorical-result.jsonに別集計。原本保護はcheck-result.jsonのprotectionを参照。実API呼出0件。\n', encoding='utf-8')
    if proof_receipt and not history_reference and summary['status'] == 'PASS':
        from obs.provenance import finish
        summary['proof_receipt'] = finish(output, proof_receipt, trial)
    print(json.dumps({'status': summary['status'], 'tests': summary.get('tests'), 'series': summary.get('series'), 'output': str(output)}, ensure_ascii=False), flush=True)
    return summary


if __name__ == '__main__':
    sys.exit(0 if run()['status'] == 'PASS' else 1)
