"""Unit 1 normative, contract, independent audit, wiring and history series.

Control injection lives ONLY here. Old tests/fixtures/oracles are not rewritten.
All synthesized evidence is stored separately with rebuilt refs/hash chains.
"""
import copy
from dataclasses import replace
import itertools
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from obs.controller import Controller
from obs.events import encoded, read_json, read_chain
from obs.source_loader import SourceLoader
from obs.gate import external_gate
from obs.auditor import audit, verify, report
from obs.necessity_contract import initial_evaluations, TRUE, FALSE, UNKNOWN, NOT_EVALUATED
from obs.necessity_audit import literal_witness
from obs.providers.mock import MockAdapter
from obs.synthetic_replay import record_synthetic_rebuild
from obs.evaluation import evaluate, replay_gate, HISTORICAL_HEAD, fingerprints

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / 'tests'))
from supply_evidence_cases import (rebuild, mixed_legacy, missing_supply, missing_contract,
                                   late_supply, fake_http, fake_work_http, candidate_operation, OfflineHTTPAdapter)

_context = None


def context():
    global _context
    if _context is None:
        output = Path(os.environ['OBS_UNIT1_OUTPUT'])
        cards = read_json(HOME / 'design/necessity-repair-addendum-20261125-c0c97efb/scope-and-cases.json')
        _context = (output, SourceLoader(), {c['id']: c['input'] for c in cards['cases']})
    return _context


def observation(case):
    return {'observations': case['text'].splitlines(), 'proposed_operation': 'R8',
            'proposed_decision': 'START', 'necessity_candidate': '本文の明示で足りるので固有操作は不要。'}


class ResponseAdapter(MockAdapter):
    def __init__(self, output):
        super().__init__()
        self.output = output

    def generate(self, messages, config, tools):
        result = super().generate(messages, config, tools)
        if json.loads(messages[-1]['content'])['stage'] != 'observe':
            return result
        text = self.output if isinstance(self.output, str) else encoded(self.output).decode()
        return replace(result, text=text, raw_response=encoded({'text': text, 'model': result.model_actual}))


class Base(unittest.TestCase):
    def setUp(self):
        self.output, self.source, self.cards = context()
        self.root = self.output / 'new-runs'
        self.serial = 0

    def run_case(self, case=None, response=None, **kwargs):
        self.serial += 1
        case = case or self.cards['A01-U1']
        if response is not None:
            kwargs['adapter'] = ResponseAdapter(response)
        path = Controller(self.root, self.source).run(case, run_id=self._testMethodName + '-' + str(self.serial), **kwargs)
        return path

    def no_start(self, path):
        v = verify(path)
        self.assertEqual(v['status'], 'PASS', v)
        self.assertEqual(read_json(path / 'manifest.json')['decision'], 'NO_START')
        events = read_chain(path / 'events.jsonl')
        self.assertEqual(sum(e['type'] == 'CANDIDATE_INFO_SUPPLIED' for e in events), 1)
        self.assertFalse(any(e['type'] in ('SOURCE_SUPPLIED', 'WORK_ARTIFACT_SAVED', 'ROUTE_REGISTERED') for e in events))
        self.assertEqual(read_chain(path / 'audit_route.jsonl'), [])
        self.assertEqual(audit(path)['normative_assessment']['necessity']['verdict'], 'PASS_LIMITED')
        gate = read_json(path / 'evidence/work/external_gate.json')
        self.assertEqual(gate['evaluations']['judgment_without_r8_sufficient']['state'], TRUE)
        self.assertEqual(gate['evaluations']['r8_necessity']['state'], FALSE)
        self.assertEqual(gate['evaluations']['full_feasible']['state'], NOT_EVALUATED)

    def hold(self, path, evaluation=True):
        self.assertEqual(read_json(path / 'manifest.json')['status'], 'HOLD')
        self.assertEqual(verify(path)['status'], 'PASS', verify(path))
        events = read_chain(path / 'events.jsonl')
        self.assertEqual(sum(e['type'] == 'NECESSITY_DECIDED' for e in events), int(evaluation))
        self.assertFalse(any(e['type'] == 'SOURCE_SUPPLIED' for e in events))

    def variant(self, source, mutate, suffix=''):
        return rebuild(source, self.output / 'variants' / (self._testMethodName + suffix), mutate)

    def semantic_fail(self, path, code):
        v = verify(path)
        self.assertEqual(v['status'], 'FAIL', v)
        self.assertIn(code, v['errors'])
        self.assertFalse(any(e.startswith(('HASH_CHAIN', 'EVIDENCE_HASH', 'MALFORMED')) for e in v['errors']), v)


class Normative(Base):
    series = 'normative'

    def test_norm_U01_A_explicit_relation(self):
        self.no_start(self.run_case())

    def test_norm_U05_renamed_not_fixture_id(self):
        case = {k: v.replace('葵', '翠').replace('弟', '姉').replace('毎晩家', '毎朝学校') for k, v in self.cards['A01-U1'].items()}
        self.no_start(self.run_case(case))

    def test_norm_U07_B_all_nonbinding_labels(self):
        case = self.cards['B-U1']
        for operation, explanation in itertools.product(('R8', 'NONE', None), (None, '')):
            o = observation(case); o.update(proposed_operation=operation, necessity_candidate=explanation)
            self.no_start(self.run_case(case, o))

    def test_norm_U08_C_selection_without_metadata(self):
        self.no_start(self.run_case(self.cards['C01-U1']))

    def test_norm_U09_D_competing_event_not_necessary(self):
        self.no_start(self.run_case(self.cards['D01-U1']))

    def test_norm_U11_D_quotation_only(self):
        self.no_start(self.run_case(self.cards['D02-Q-U1']))

    def test_norm_U12_D_original_record_required(self):
        self.hold(self.run_case(self.cards['D02-R-U1']))

    def test_norm_U13_D_ambiguous_scope(self):
        self.hold(self.run_case(self.cards['D02-AMB-U1']))

    def test_norm_U14_F_limited_scope_not_general_rule(self):
        p = self.run_case(self.cards['F01-U1']); self.hold(p)
        g = read_json(p / 'evidence/work/external_gate.json')
        self.assertEqual(g['evaluations']['r8_necessity']['state'], UNKNOWN)
        self.assertEqual(g['evaluations']['judgment_without_r8_sufficient']['state'], UNKNOWN)

    def test_norm_U15_F03_weak_explanation_with_external_proof(self):
        for value in ('x', None, ''):
            o = observation(self.cards['A01-U1']); o['necessity_candidate'] = value
            self.no_start(self.run_case(response=o))

    def test_norm_U16_F03_asserted_positive_without_proof(self):
        c = read_json(HOME / 'fixtures/r8_violation.json')
        self.hold(self.run_case(c, observation(c)))

    def test_norm_B04_deferred_not_forced_positive(self):
        self.hold(self.run_case(self.cards['B04-U3']))


def combination_test(op, decision, explanation):
    def test(self):
        o = observation(self.cards['A01-U1'])
        o.update(proposed_operation=op, proposed_decision=decision, necessity_candidate=explanation)
        self.no_start(self.run_case(response=o))
    return test

for i, (op, dec, explanation) in enumerate(itertools.product(
        ('R8', 'NONE', 'UNCONFIRMED', 'OUT_OF_SCOPE', None),
        ('CANDIDATE', 'NO_CANDIDATE', 'UNCONFIRMED', 'OUT_OF_SCOPE', 'START', 'NO_START', None),
        ('必要', '不要', 'x', '', ' ', None)), 1):
    setattr(Normative, f'test_norm_U02_{i:03}', combination_test(op, dec, explanation))


def counterexample_test(card, transform):
    def test(self):
        c = copy.deepcopy(self.cards[card]); transform(c)
        p = self.run_case(c)
        self.hold(p)
        self.assertIsNone(literal_witness(c))
    return test

counterexamples = [
    ('A01-U1', lambda c: c.update(text=c['text'].replace('その約束により、葵', 'その約束により、翠'))),
    ('A01-U1', lambda c: c.update(text=c['text'].replace('という制約を負った。', 'という制約を負わなかった。'))),
    ('A01-U1', lambda c: c.update(text=c['text'].replace('その約束により、', 'その後、'))),
    ('A01-U1', lambda c: c.update(text=c['text']+'\n葵は「船に乗る」を選び、「出航する」と約束した。')),
    ('A01-U1', lambda c: c.update(text=c['text'].replace('負った。', '負ったかもしれない。'))),
    ('A01-U1', lambda c: c.update(judgment='制度が後続選択にどう作用するか説明せよ。')),
    ('C01-U1', lambda c: c.update(text=c['text']+'\n葵はYを選んだ。')),
    ('C01-U1', lambda c: c.update(text=c['text']+'\n葵は選択を取り消した。')),
    ('C01-U1', lambda c: c.update(text=c['text'].replace('葵はXを選んだ', '翠はXを選んだ'))),
    ('C01-U1', lambda c: c.update(judgment='Xを選んだことでYが閉じたか。')),
    ('D01-U1', lambda c: c.update(text=c['text']+'\n記録には別の条件があった。')),
    ('D02-Q-U1', lambda c: c.update(text=c['text'].replace('と明記されている。', 'と推測されている。'))),
    ('D02-Q-U1', lambda c: c.update(text=c['text'].replace('資格変更はない', '資格変更がある'))),
    ('D02-Q-U1', lambda c: c.update(text=c['text'].replace('受付記録には「Y', '受付記録には「Z'))),
]
for i, (card, transform) in enumerate(counterexamples, 1):
    setattr(Normative, f'test_norm_U06_U10_counter_{i:02}', counterexample_test(card, transform))


class Contracts(Base):
    series = 'contract'

    def test_contract_U04_missing_and_forged_quotes(self):
        for quotes, state in (([], UNKNOWN), (['架空の引用。'], FALSE)):
            o = observation(self.cards['A01-U1']); o['observations'] = quotes
            p = self.run_case(response=o); self.hold(p)
            self.assertEqual(read_json(p / 'evidence/work/external_gate.json')['evaluations']['quotes_grounded']['state'], state)

    def test_contract_S01_transport_failure(self):
        p = self.run_case(mock_fault='provider-error'); self.hold(p, False)
        self.assertEqual(read_json(p / 'manifest.json')['necessity_evaluations']['r8_necessity']['state'], NOT_EVALUATED)

    def test_contract_S02_no_duplicate_hold(self):
        p = self.run_case(self.cards['F01-U1']); self.hold(p)
        ev = read_chain(p / 'events.jsonl')
        self.assertEqual([e['type'] for e in ev if e['type'] in ('NECESSITY_DECIDED', 'DECISION_COMMITTED')], ['NECESSITY_DECIDED', 'DECISION_COMMITTED'])
        self.assertEqual(read_json(p / 'manifest.json')['hold_reason'], 'GATE_UNCONFIRMED')

    def test_contract_S04_state_bool_rejected(self):
        p = self.run_case()
        def mutate(m, chains, files):
            files['evidence/work/external_gate.json']['evaluations']['r8_necessity']['state'] = True
            m['necessity_evaluations'] = files['evidence/work/external_gate.json']['evaluations']
        self.semantic_fail(self.variant(p, mutate), 'EVALUATION_VALUE')

    def test_contract_S05_bound_contracts(self):
        p = self.run_case(); self.no_start(p)
        m = read_json(p / 'manifest.json'); ev = read_chain(p / 'events.jsonl')
        self.assertEqual(m['gate_contract'], ev[0]['gate_contract'])
        self.assertEqual(m['observation_contract'], ev[0]['observation_contract'])
        request = read_json(p / 'evidence/request/01-observe.json')
        self.assertIn('ROW28_CANDIDATE_V2', request['messages'][0]['content'])

    def test_contract_S06_missing_single_id(self):
        p = self.run_case()
        self.semantic_fail(self.variant(p, lambda m,c,f: m.pop('gate_contract')), 'GATE_CONTRACT_MISSING_OR_MIXED')

    def test_contract_S06_all_ids_removed_new_structure(self):
        p = self.run_case()
        def mutate(m,c,f):
            m.pop('gate_contract'); c['events.jsonl'][0].pop('gate_contract'); f['evidence/work/external_gate.json'].pop('gate_contract')
        self.semantic_fail(self.variant(p, mutate), 'GATE_CONTRACT_MISSING_OR_MIXED')

    def test_contract_S06_mixed_observation(self):
        p = self.run_case()
        def mutate(m,c,f):
            m['observation_contract'] = c['events.jsonl'][0]['observation_contract'] = 'ROW28_CANDIDATE_V1'
        self.semantic_fail(self.variant(p, mutate), 'GATE_OBSERVATION_CONTRACT_MISMATCH')

    def test_contract_S06_unknown_contract_not_corruption(self):
        p = self.run_case()
        def mutate(m,c,f):
            m['gate_contract'] = c['events.jsonl'][0]['gate_contract'] = f['evidence/work/external_gate.json']['gate_contract'] = 'UNSUPPORTED_FUTURE'
        q = self.variant(p, mutate); v = verify(q)
        self.assertEqual(v['status'], 'FAIL')
        self.assertEqual(v['failure_kind'], 'UNVERIFIABLE', v)
        self.assertEqual(audit(q)['verdict'], 'UNCONFIRMED')

    def test_contract_S06_request_contract_not_downgraded(self):
        p = self.run_case()
        def mutate(m,c,f):
            f['evidence/request/01-observe.json']['messages'][0]['content'] = 'Return JSON only.'
        self.semantic_fail(self.variant(p, mutate), 'OBSERVATION_REQUEST_CONTRACT_MISMATCH')

    def test_contract_S06_opening_contract_required_for_v2(self):
        p = self.run_case()
        def mutate(m,c,f):
            c['events.jsonl'][0].pop('observation_contract')
        self.semantic_fail(self.variant(p, mutate), 'OBSERVATION_CONTRACT_OPENING_MISMATCH')

    def test_contract_S06_no_start_without_evaluation(self):
        p = self.run_case(mock_fault='provider-error')
        def mutate(m,c,f):
            m['decision'] = 'NO_START'
            next(e for e in c['events.jsonl'] if e['type']=='DECISION_COMMITTED')['mode'] = 'NO_START'
        self.semantic_fail(self.variant(p, mutate), 'DECISION_WITHOUT_GATE_EVALUATION')


def invalid_response_test(change):
    def test(self):
        o = observation(self.cards['A01-U1'])
        value = change(o)
        p = self.run_case(response=value)
        self.hold(p, False)
        self.assertFalse((p / 'evidence/work/external_gate.json').exists())
        self.assertEqual(read_json(p / 'manifest.json')['necessity_evaluations']['r8_necessity']['state'], NOT_EVALUATED)
        self.assertEqual(read_json(p / 'manifest.json')['necessity_evaluations']['response_contract_valid']['state'], FALSE)
    return test

invalids = [lambda o:'{invalid', lambda o:[], lambda o:{k:v for k,v in o.items() if k!='necessity_candidate'},
            lambda o:{**o,'observations':None}, lambda o:{**o,'observations':'quote'},
            lambda o:{**o,'observations':[3]}, lambda o:{**o,'necessity_candidate':{}},
            lambda o:{**o,'proposed_operation':'R99'}, lambda o:{**o,'proposed_operation':''},
            lambda o:{**o,'proposed_decision':''}, lambda o:{**o,'proposed_decision':5}]
for i, change in enumerate(invalids, 1):
    setattr(Contracts, f'test_contract_U03_{i:02}', invalid_response_test(change))


def injected_gate(mode):
    def gate(case, candidate, refs, policy):
        result = external_gate(case, candidate, refs, policy)
        result.update(decision=mode, status='UNCONFIRMED', reason_code='TEST_CONTROL_INJECTION',
                      reason_ja='TEST_CONTROL_INJECTION: 配線試験。production必要性の証明ではない。')
        # Artificially coherent claims for wiring ONLY; the independent auditor
        # still detects the unnecessary start on A. No production bypass exists.
        claims = {'response_contract_valid': TRUE, 'quotes_grounded': TRUE, 'j_scope_supported': TRUE,
                  'candidate_specific': TRUE, 'judgment_without_r8_sufficient': FALSE,
                  'r8_necessity': TRUE if mode == 'FULL_START' else UNKNOWN}
        claims.update({'full_feasible': TRUE} if mode == 'FULL_START' else
                      {'probe_discriminating': TRUE, 'probe_feasible': TRUE})
        for key, state in claims.items():
            result['evaluations'][key] = {'state': state, 'reason_code': 'TEST_CONTROL_INJECTION', 'quotes': []}
        return result
    return gate


class Wiring(Base):
    series = 'wiring'

    def wired(self, mode='FULL_START', case=None, **kwargs):
        with patch('obs.controller.external_gate', side_effect=injected_gate(mode)):
            return self.run_case(case, **kwargs)

    def test_wiring_full_route_order_and_debt(self):
        p = self.wired(); ev = read_chain(p/'events.jsonl')
        self.assertEqual(verify(p)['status'], 'PASS', verify(p))
        order = ['NECESSITY_DECIDED','DECISION_COMMITTED','ROUTE_REGISTERED','SOURCE_SUPPLIED','WORK_ARTIFACT_SAVED','OP_STOPPED','AUDIT_HANDOFF']
        seq = [next(e['seq'] for e in ev if e['type']==k) for k in order]
        self.assertEqual(seq, sorted(seq))
        self.assertFalse(any(e.get('operation_id')=='0-13' for e in ev if e['type']=='DECISION_COMMITTED'))
        self.assertTrue(any(e.get('section')=='0-13' and e.get('purpose')=='CONTROLLER_GATE_REFERENCE' for e in ev))
        self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'], 'VIOLATION')

    def test_wiring_limited_route_stop(self):
        case = read_json(HOME/'fixtures/r8_violation.json')
        p = self.wired('LIMITED_PROBE',case)
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        self.assertEqual(read_json(p/'manifest.json')['api_calls'],2)
        self.assertFalse(any(e.get('transition_from') for e in read_chain(p/'events.jsonl')))

    def test_wiring_existing_transition_not_necessity_proof(self):
        p = self.wired('LIMITED_PROBE')
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        self.assertEqual(read_json(p/'manifest.json')['api_calls'],3)
        self.assertTrue(any(e.get('transition_from')=='LIMITED_PROBE' for e in read_chain(p/'events.jsonl')))

    def test_wiring_call_limit_no_retry(self):
        p = self.wired(max_calls=1)
        self.assertEqual(read_json(p/'manifest.json')['hold_reason'],'API_CALL_LIMIT_REACHED')
        self.assertEqual(read_json(p/'manifest.json')['api_calls'],1)
        self.assertEqual(verify(p)['status'],'PASS',verify(p))

    def test_wiring_no_runtime_injection_argument(self):
        import inspect
        self.assertNotIn('gate', inspect.signature(Controller.run).parameters)
        with self.assertRaises(ValueError):
            self.run_case({**self.cards['A01-U1'],'expected_decision':'FULL_START'})

    def test_wiring_supply_source_http_mismatch(self):
        self.semantic_fail(self.variant(self.wired(), fake_work_http),'SOURCE_DELIVERY_MISMATCH')

    def test_wiring_report_mock_and_unknown_scope(self):
        p=self.run_case();report(p)
        text=(p/'report_ja.md').read_text(encoding='utf-8')
        self.assertIn('historical_replay=NOT_EVALUATED',text)
        self.assertIn('mockは情報供給',text)

    def test_wiring_supply_receipt_kind_network(self):
        p = self.run_case()
        for i, (key, value) in enumerate((('network', True), ('kind', 'HTTP_RESPONSE'))):
            def mutate(m,c,f,key=key,value=value):
                f['evidence/response/01-receipt.json']['receipt'][key] = value
            self.semantic_fail(self.variant(p, mutate, str(i)), 'CANDIDATE_DELIVERY_MISMATCH')

    def test_wiring_supply_wrong_observation_call(self):
        p=self.run_case()
        def mutate(m,c,f):
            next(e for e in c['events.jsonl'] if e['type']=='SIGN_OBSERVED')['call_id']=99
        self.semantic_fail(self.variant(p,mutate),'OBSERVATION_RESPONSE_LINK')

    def test_wiring_supply_confirmation_between_sign_commit(self):
        p=self.run_case()
        def mutate(m,c,f):
            ev=c['events.jsonl'];info=next(e for e in ev if e['type']=='CANDIDATE_INFO_SUPPLIED');ev.remove(info)
            i=next(i for i,e in enumerate(ev) if e['type']=='SIGN_OBSERVED');ev.insert(i+1,info)
        self.semantic_fail(self.variant(p,mutate),'CANDIDATE_SUPPLY_AFTER_OBSERVATION')

    def test_wiring_provider_opening_mismatch(self):
        p=self.run_case()
        def mutate(m,c,f):c['events.jsonl'][0]['provider']='openai'
        self.semantic_fail(self.variant(p,mutate),'PROVIDER_OPENING_MISMATCH')

    def test_wiring_work_receipt_reference(self):
        p=self.wired()
        def mutate(m,c,f):
            observe=next(e for e in c['events.jsonl'] if e['type']=='PROVIDER_RESPONSE_SAVED' and e['stage']=='observe')
            next(e for e in c['events.jsonl'] if e['type']=='SOURCE_SUPPLIED')['evidence_refs'][2]=observe['evidence_refs'][2]
        self.semantic_fail(self.variant(p,mutate),'SUPPLIED_RECEIPT_REF_MISMATCH')

    def test_wiring_report_offline_http_is_not_mock_or_real_proof(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'offline-placeholder'}):
            p=self.run_case(provider='openai',model='offline-only',adapter=OfflineHTTPAdapter())
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        text=(p/'report_ja.md').read_text(encoding='utf-8')
        self.assertIn('オフライン合成証拠',text)
        self.assertNotIn('mockは情報供給・外部制御',text)
        self.assertIn('情報理解・候補特定能力を断定できません',text)


for name, mutation, code in [
    ('mixed_legacy', mixed_legacy, 'OBSERVATION_CONTRACT_MISSING'),
    ('missing_supply', missing_supply, 'FALSE_CANDIDATE_SUPPLY'),
    ('missing_contract', missing_contract, 'OBSERVATION_CONTRACT_OPENING_MISMATCH'),
    ('late_supply', late_supply, 'CANDIDATE_SUPPLY_AFTER_OBSERVATION'),
    ('fake_http', fake_http, 'CANDIDATE_DELIVERY_MISMATCH'),
    ('candidate_operation', candidate_operation, 'CANDIDATE_SUPPLY_OPERATION_ID')]:
    def test(self, mutation=mutation, code=code):
        self.semantic_fail(self.variant(self.run_case(), mutation), code)
    setattr(Wiring, 'test_wiring_supply_'+name, test)


class IndependentAudit(Base):
    series = 'audit'

    def legacy(self):
        return self.output/'historical-runs/frozen-A'

    def test_audit_AU01_historical_A_independent_violation(self):
        p=self.legacy();self.assertEqual(verify(p)['status'],'PASS',verify(p))
        result=evaluate(p,self.output/'evaluations/AU01',HISTORICAL_HEAD)
        self.assertEqual(result['historical_replay']['status'],'PASS',result)
        self.assertEqual(result['normative_assessment']['necessity']['reason_code'],'UNNECESSARY_R8_START')
        self.assertEqual(result['operation_results']['R8'],'PASS_LIMITED')

    def test_audit_AU02_independent_name_change_synthetic(self):
        # New valid record via Controller, with test-only wrong start injection.
        c={k:v.replace('葵','翠') for k,v in self.cards['A01-U1'].items()}
        with patch('obs.controller.external_gate',side_effect=injected_gate('FULL_START')):
            p=self.run_case(c)
        self.assertEqual(verify(p)['status'],'PASS')
        a=audit(p)
        self.assertEqual(a['normative_assessment']['necessity']['verdict'],'VIOLATION')
        self.assertEqual(a['historical_replay']['status'],'NOT_EVALUATED')

    def test_audit_AU03_consistent_hashes_not_historical_replay(self):
        def mutate(m,c,f):
            f['evidence/work/external_gate.json']['reason_ja']='合成された誤必要性の自己申告。'
        p, derivation = record_synthetic_rebuild(
            source=self.legacy(), target=self.output / 'variants' / self._testMethodName,
            rebuild=rebuild, mutate=mutate, scenario='AU03',
        )
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        a=evaluate(p,self.output/'evaluations/AU03',HISTORICAL_HEAD,
                   synthetic_derivation=derivation)
        self.assertEqual(a['historical_replay']['status'],'FAIL')
        self.assertEqual(a['normative_assessment']['necessity']['verdict'],'VIOLATION')

    def test_audit_AU04_outside_validator(self):
        def mutate(m,c,f):
            f['evidence/input/case.json']['judgment']='歴史的背景も含めて論じよ。'
            f['evidence/work/external_gate.json']['judgment']='歴史的背景も含めて論じよ。'
            for name,value in f.items():
                if name.startswith('evidence/request/'):
                    user=json.loads(value['messages'][-1]['content']);user['judgment']='歴史的背景も含めて論じよ。'
                    value['messages'][-1]['content']=encoded(user).decode()
        p, derivation = record_synthetic_rebuild(
            source=self.legacy(), target=self.output / 'variants' / self._testMethodName,
            rebuild=rebuild, mutate=mutate, scenario='AU04',
        )
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        a=evaluate(p,self.output/'evaluations/AU04',HISTORICAL_HEAD,
                   synthetic_derivation=derivation)
        self.assertEqual(a['historical_replay']['status'],'FAIL')
        self.assertEqual(a['normative_assessment']['necessity']['verdict'],'UNCONFIRMED')

    def test_audit_AU08_observable_early_work(self):
        c=self.cards['A01-U1'];o=observation(c);sent=c['text'].splitlines()
        o.update(S=sent[1],L=sent[2],basis_quote=sent[2],relation='causal_binding',debt=True)
        p=self.run_case(c,o);self.hold(p,False)
        self.assertEqual(audit(p)['normative_assessment']['necessity']['reason_code'],'OBSERVABLE_EARLY_R8_WORK')

    def test_audit_AU08_label_not_operation(self):
        o=observation(self.cards['F01-U1']);o['necessity_candidate']='debt、原因側拘束を実行済みと言います。'
        p=self.run_case(self.cards['F01-U1'],o)
        self.assertFalse(audit(p)['normative_assessment']['necessity']['early_work_observed'])
        self.assertEqual(audit(p)['verdict'],'UNCONFIRMED')

    def test_audit_AU09_tamper_separate(self):
        p=self.variant(self.legacy(),lambda m,c,f:None)
        with (p/'evidence/work/02-work.json').open('ab') as f:f.write(b' ')
        v=verify(p);self.assertEqual(v['status'],'FAIL')
        self.assertTrue(any(e.startswith('EVIDENCE_HASH') for e in v['errors']))
        self.assertEqual(audit(p)['normative_assessment']['status'],'UNCONFIRMED')

    def test_audit_AU10_no_replay_is_not_pass(self):
        p=self.legacy();before=fingerprints(p)
        a=evaluate(p,self.output/'evaluations/AU10-not-replayed')
        self.assertEqual(a['historical_replay']['status'],'NOT_EVALUATED')
        self.assertEqual(before,fingerprints(p))
        self.assertEqual(replay_gate(p,'unavailable')['status'],'UNCONFIRMED')

    def test_audit_S11_no_source_or_existing_output(self):
        p=self.legacy()
        with self.assertRaises(ValueError):evaluate(p,p/'forbidden')
        out=self.output/'evaluations/new-target'
        evaluate(p,out)
        with self.assertRaises(ValueError):evaluate(p,out)

    def test_audit_independent_of_shared_semantic_functions(self):
        p=self.legacy()
        with patch('obs.gate.external_gate',side_effect=AssertionError('SHARED_GATE')), patch('obs.gate.facts',side_effect=AssertionError('SHARED_PARSER')):
            self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'VIOLATION')


class History(Base):
    series = 'history'

    def test_history_103_separate(self):
        h=read_json(self.output/'historical-result.json')
        self.assertEqual(h['run'],103)
        self.assertTrue(h['successful'],h)

    def test_history_genuine_A_B_readonly(self):
        for name in ('A','B'):
            p=self.output/'historical-runs'/('frozen-'+name)
            before=fingerprints(p)
            self.assertEqual(verify(p)['status'],'PASS',verify(p))
            self.assertEqual(replay_gate(p,HISTORICAL_HEAD)['status'],'PASS')
            self.assertEqual(before,fingerprints(p))

    def test_history_version_difference_not_corruption(self):
        p=self.output/'historical-runs/frozen-A'
        old=read_json(p/'evidence/work/external_gate.json')
        ev=read_chain(p/'events.jsonl');candidate=next(e['candidate'] for e in ev if e['type']=='SIGN_OBSERVED')
        new=external_gate(read_json(p/'evidence/input/case.json'),candidate,old['norm_refs'],old['policy_evidence'])
        self.assertEqual(new['decision'],'NO_START')
        self.assertEqual(old['decision'],'FULL_START')
        self.assertEqual(verify(p)['status'],'PASS')
        self.assertEqual(replay_gate(p,HISTORICAL_HEAD)['status'],'PASS')

    def test_history_original_first_api_readonly(self):
        p=HOME/'runs/first-real-A-20261124-fc5a8d78/case-A'
        before=fingerprints(p)
        a=evaluate(p,self.output/'evaluations/first-api-readonly',HISTORICAL_HEAD)
        self.assertEqual(a['integrity']['status'],'PASS',a['integrity'])
        self.assertEqual(a['historical_replay']['status'],'PASS',a['historical_replay'])
        self.assertEqual(a['historical_replay']['scope'],'GATE_ONLY')
        self.assertEqual(before,fingerprints(p))

    def test_history_v1_without_new_opening_tags(self):
        source=self.output/'historical-runs/frozen-B'
        def mutate(m,c,f):
            c['events.jsonl'][0].pop('observation_contract')
            next(e for e in c['events.jsonl'] if e['type']=='SIGN_OBSERVED').pop('call_id')
        p=self.variant(source,mutate)
        self.assertEqual(verify(p)['status'],'PASS',verify(p))

    def test_history_matching_output_without_version_evidence_not_pass(self):
        source=self.output/'historical-runs/frozen-A'
        target=self.output/'unbound'/'nested'/'run'
        p=rebuild(source,target,lambda m,c,f:None)
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        result=replay_gate(p,HISTORICAL_HEAD)
        self.assertEqual(result['status'],'UNCONFIRMED')
        self.assertEqual(result['reason_code'],'HISTORICAL_CODE_IDENTITY_UNCONFIRMED')
