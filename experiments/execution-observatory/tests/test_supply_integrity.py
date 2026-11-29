"""Offline semantic negatives using actual EvidenceStore with rebuilt hashes."""
import os
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from obs.auditor import audit, verify
from obs.cli import HOME
from obs.controller import Controller
from obs.events import read_json, read_chain, encoded
from obs.providers.mock import MockAdapter
from obs.source_loader import SourceLoader, ROOT, EXPECTED
from supply_evidence_cases import (rebuild, mixed_legacy, missing_supply, missing_contract,
                                   late_supply, fake_http, fake_work_http,
                                   candidate_operation, OfflineHTTPAdapter)


class SupplyIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.source = SourceLoader()
        cls.case_a = read_json(HOME / 'fixtures/r8_start.json')
        cls.case_b = read_json(HOME / 'fixtures/r8_no_start.json')
        cls.normal_a = Controller(cls.directory, cls.source).run(cls.case_a, run_id='normal-A')
        cls.normal_b = Controller(cls.directory, cls.source).run(cls.case_b, run_id='normal-B')
        cls.legacy = types.ModuleType('obs._legacy_supply_test')
        cls.legacy.__package__ = 'obs'
        blob = subprocess.check_output(['git', '-C', str(ROOT), 'show',
            '2096a4ec3617e07809740977d13ce4845cf40d1d:experiments/execution-observatory/obs/controller.py'])
        exec(compile(blob, '<fixed-baseline-controller>', 'exec'), cls.legacy.__dict__)

    def variant(self, mutate, source=None, suffix=''):
        return rebuild(source or self.normal_b, self.directory / (self._testMethodName + suffix), mutate)

    def assert_semantic_fail(self, path, code):
        result = verify(path)
        self.assertEqual(result['status'], 'FAIL', result)
        self.assertIn(code, result['errors'])
        self.assertFalse(any(e.startswith(('HASH_CHAIN:', 'EVIDENCE_HASH:', 'MALFORMED:'))
                             or e in ('RUN_ID_MISMATCH', 'MANIFEST_NOT_SEALED')
                             for e in result['errors']), result)

    def test_normal_new_format(self):
        for path in (self.normal_a, self.normal_b):
            self.assertEqual(verify(path)['status'], 'PASS', verify(path))
            opening = read_chain(path / 'events.jsonl')[0]
            self.assertEqual(opening['observation_contract'], read_json(path / 'manifest.json')['observation_contract'])

    def test_genuine_baseline_legacy(self):
        for name, case in (('A', self.case_a), ('B', self.case_b)):
            path = self.legacy.Controller(self.directory, self.source).run(case, run_id='legacy-' + name)
            self.assertNotIn('observation_contract', read_json(path / 'manifest.json'))
            self.assertEqual(len(read_json(path / 'evidence/request/01-observe.json')['messages']), 2)
            self.assertEqual(verify(path)['status'], 'PASS', verify(path))
            self.assertEqual(audit(path)['verdict'], 'PASS_LIMITED')

    def test_previous_candidate_format_without_opening_or_sign_tag(self):
        def mutate(manifest, chains, files):
            for event in chains['events.jsonl']:
                if event['type'] == 'RUN_OPENED':
                    event.pop('observation_contract')
                if event['type'] == 'SIGN_OBSERVED':
                    event.pop('call_id')
        path = self.variant(mutate)
        self.assertEqual(verify(path)['status'], 'PASS', verify(path))

    def test_mixed_legacy_and_candidate_evidence(self):
        self.assert_semantic_fail(self.variant(mixed_legacy), 'OBSERVATION_CONTRACT_MISSING')

    def test_missing_supply(self):
        self.assert_semantic_fail(self.variant(missing_supply), 'FALSE_CANDIDATE_SUPPLY')

    def test_missing_contract_bound_to_opening(self):
        self.assert_semantic_fail(self.variant(missing_contract), 'OBSERVATION_CONTRACT_OPENING_MISMATCH')

    def test_supply_after_commit(self):
        self.assert_semantic_fail(self.variant(late_supply), 'CANDIDATE_SUPPLY_AFTER_OBSERVATION')

    def test_supply_after_sign_before_commit(self):
        def mutate(manifest, chains, files):
            events = chains['events.jsonl']
            item = next(e for e in events if e['type'] == 'CANDIDATE_INFO_SUPPLIED')
            events.remove(item)
            index = next(i for i, e in enumerate(events) if e['type'] == 'SIGN_OBSERVED')
            events.insert(index + 1, item)
        self.assert_semantic_fail(self.variant(mutate), 'CANDIDATE_SUPPLY_AFTER_OBSERVATION')

    def test_sign_wrong_call_reference(self):
        def mutate(manifest, chains, files):
            next(e for e in chains['events.jsonl'] if e['type'] == 'SIGN_OBSERVED')['call_id'] = 99
        self.assert_semantic_fail(self.variant(mutate), 'OBSERVATION_RESPONSE_LINK')

    def test_gate_before_sign(self):
        def mutate(manifest, chains, files):
            events = chains['events.jsonl']
            item = next(e for e in events if e['type'] == 'SIGN_OBSERVED')
            events.remove(item)
            index = next(i for i, e in enumerate(events) if e['type'] == 'DECISION_COMMITTED')
            events.insert(index + 1, item)
        self.assert_semantic_fail(self.variant(mutate), 'GATE_BEFORE_OBSERVATION')

    def test_mock_candidate_claims_http(self):
        self.assert_semantic_fail(self.variant(fake_http), 'CANDIDATE_DELIVERY_MISMATCH')

    def test_mock_r8_supply_claims_http(self):
        self.assert_semantic_fail(self.variant(fake_work_http, self.normal_a), 'SOURCE_DELIVERY_MISMATCH')

    def test_candidate_operation_id_is_not_execution(self):
        path = self.variant(candidate_operation)
        self.assertEqual(read_chain(path / 'audit_route.jsonl'), [])
        self.assert_semantic_fail(path, 'CANDIDATE_SUPPLY_OPERATION_ID')

    def test_candidate_receipt_network_and_kind(self):
        for field, value in (('network', True), ('kind', 'HTTP_RESPONSE'), ('network', 0)):
            def mutate(manifest, chains, files):
                response = next(e for e in chains['events.jsonl'] if e['type'] == 'PROVIDER_RESPONSE_SAVED')
                files[response['evidence_refs'][2]['path']]['receipt'][field] = value
            self.assert_semantic_fail(self.variant(mutate, suffix=field + str(value)), 'CANDIDATE_DELIVERY_MISMATCH')

    def test_provider_opening_must_match_manifest(self):
        def mutate(manifest, chains, files):
            chains['events.jsonl'][0]['provider'] = 'openai'
        self.assert_semantic_fail(self.variant(mutate), 'PROVIDER_OPENING_MISMATCH')

    def test_work_receipt_reference_must_match_response(self):
        def mutate(manifest, chains, files):
            events = chains['events.jsonl']
            observe = next(e for e in events if e['type'] == 'PROVIDER_RESPONSE_SAVED')
            supplied = next(e for e in events if e['type'] == 'SOURCE_SUPPLIED')
            supplied['evidence_refs'][2] = observe['evidence_refs'][2]
        self.assert_semantic_fail(self.variant(mutate, self.normal_a), 'SUPPLIED_RECEIPT_REF_MISMATCH')

    def test_transport_failure_hold(self):
        path = Controller(self.directory, self.source).run(self.case_a, mock_fault='provider-error')
        self.assertEqual(read_json(path / 'manifest.json')['decision'], 'HOLD')
        self.assertEqual(verify(path)['status'], 'PASS', verify(path))
        self.assertFalse(any(e['type'] in ('SIGN_OBSERVED', 'CANDIDATE_INFO_SUPPLIED') for e in read_chain(path / 'events.jsonl')))

    def test_invalid_json_hold_after_valid_supply(self):
        class InvalidJSON(MockAdapter):
            def generate(self, messages, config, tools):
                result = super().generate(messages, config, tools)
                result.text = 'not json'
                result.raw_response = encoded({'text': result.text, 'model': result.model_actual})
                return result
        path = Controller(self.directory, self.source).run(self.case_a, adapter=InvalidJSON())
        self.assertEqual(read_json(path / 'manifest.json')['decision'], 'HOLD')
        self.assertEqual(verify(path)['status'], 'PASS', verify(path))
        self.assertTrue(any(e['type'] == 'CANDIDATE_INFO_SUPPLIED' for e in read_chain(path / 'events.jsonl')))
        self.assertFalse(any(e['type'] == 'SIGN_OBSERVED' for e in read_chain(path / 'events.jsonl')))

    def test_source_unverified_mock_scope_change(self):
        expected = dict(EXPECTED, protocol=(EXPECTED['protocol'][0], None))
        source = SourceLoader(expected=expected)
        before = self.legacy.Controller(self.directory, source).run(self.case_a)
        with patch.object(MockAdapter, 'generate') as provider:
            after = Controller(self.directory, source).run(self.case_a)
        provider.assert_not_called()
        self.assertEqual(read_json(before / 'manifest.json')['api_calls'], 2)
        manifest = read_json(after / 'manifest.json')
        self.assertEqual(manifest['api_calls'], 0)
        self.assertEqual(manifest['hold_reason'], 'SOURCE_IDENTITY_UNCONFIRMED')
        self.assertTrue(any('mockも原本同一性未確認' in s for s in manifest['limits']))
        for path in (before, after):
            self.assertEqual(verify(path)['status'], 'PASS', verify(path))
            self.assertEqual(audit(path)['normative_conformance'], 'UNCONFIRMED')

    def test_report_mock_and_offline_http_distinct(self):
        # Nonsecret placeholder only; the injected adapter has no networking code.
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'offline-test-placeholder'}):
            path = Controller(self.directory, self.source).run(self.case_b, provider='openai',
                model='offline-http-fixture', adapter=OfflineHTTPAdapter())
        self.assertEqual(verify(path)['status'], 'PASS', verify(path))
        mock_report = (self.normal_b / 'report_ja.md').read_text(encoding='utf-8')
        http_report = (path / 'report_ja.md').read_text(encoding='utf-8')
        self.assertIn('mockは情報供給・外部制御の構造検証のみ', mock_report)
        self.assertNotIn('mockは情報供給・外部制御の構造検証のみ', http_report)
        self.assertIn('オフライン合成証拠', http_report)
        self.assertIn('候補特定能力を断定できません', http_report)
        self.assertIn('提案の観測であり能力認定ではありません', http_report)
        def mutate(manifest, chains, files):
            response = next(e for e in chains['events.jsonl'] if e['type'] == 'PROVIDER_RESPONSE_SAVED')
            files[response['evidence_refs'][2]['path']]['receipt']['network'] = False
        self.assert_semantic_fail(self.variant(mutate, source=path), 'CANDIDATE_DELIVERY_MISMATCH')
