"""External review regressions: rehashed contradictions are not hash corruption."""
import copy
import itertools
import json
from unittest.mock import patch
from pathlib import Path
import importlib.util

from test_unit1 import Base, injected_gate, observation
from obs.events import read_json, read_chain, encoded, write_json
from obs.auditor import audit, verify
from obs.necessity_audit import assess, literal_witness
from obs.necessity_contract import TRUE, FALSE, UNKNOWN


def mutation(name):
    def change(m, chains, files):
        gate=files['evidence/work/external_gate.json']
        needs=[e for e in chains['events.jsonl'] if e['type']=='NECESSITY_DECIDED']
        commits=[e for e in chains['events.jsonl'] if e['type']=='DECISION_COMMITTED']
        if name=='N01':
            gate['evaluations']['r8_necessity']['state']=TRUE
            gate['evaluations']['judgment_without_r8_sufficient']['state']=FALSE
            m['necessity_evaluations']=copy.deepcopy(gate['evaluations'])
        elif name=='N02': needs[0]['mode']='FULL_START'
        elif name=='N03': m['decision']='FULL_START'
        elif name=='N05':
            needs[0]['operation_id']=commits[0]['operation_id']='R19'
        elif name=='gate-J': gate['judgment']='先行関係の作用範囲と競合する原因を弁別せよ。'
        else:
            stage='work' if name.startswith('work-') else 'observe'
            field='text' if name.endswith('text') else 'judgment'
            r=files['evidence/request/'+('02-work.json' if stage=='work' else '01-observe.json')]
            u=json.loads(r['messages'][-1]['content'])
            u[field]='別の本文。' if field=='text' else '先行関係の作用範囲と競合する原因を弁別せよ。'
            r['messages'][-1]['content']=encoded(u).decode()
    return change


class ReviewContracts(Base):
    series='contract'

    def wired(self, mode='FULL_START'):
        with patch('obs.controller.external_gate',side_effect=injected_gate(mode)):
            return self.run_case()

    def test_review_need_gate_reference(self):
        def mutate(m,c,f):
            e=next(e for e in c['events.jsonl'] if e['type']=='NECESSITY_DECIDED')
            e['evidence_refs']=[r for r in e['evidence_refs'] if r['path']!='evidence/work/external_gate.json']
        self.semantic_fail(self.variant(self.run_case(),mutate),'NECESSITY_GATE_INPUT_LINK')

    def test_review_need_input_reference(self):
        def mutate(m,c,f):
            e=next(e for e in c['events.jsonl'] if e['type']=='NECESSITY_DECIDED')
            e['evidence_refs']=[r for r in e['evidence_refs'] if r['path']!='evidence/input/case.json']
        self.semantic_fail(self.variant(self.run_case(),mutate),'NECESSITY_GATE_INPUT_LINK')

    def test_review_judgment_id(self):
        def mutate(m,c,f):next(e for e in c['events.jsonl'] if e['type']=='NECESSITY_DECIDED')['judgment_id']='J2'
        self.semantic_fail(self.variant(self.run_case(),mutate),'GATE_JUDGMENT_ID_MISMATCH')

    def test_review_transition_is_not_initial_decision(self):
        p=self.wired('LIMITED_PROBE')
        self.assertEqual(verify(p)['status'],'PASS',verify(p))
        self.assertEqual(read_json(p/'manifest.json')['decision'],'LIMITED_PROBE')
        commits=[e for e in read_chain(p/'events.jsonl') if e['type']=='DECISION_COMMITTED']
        self.assertEqual([e['mode'] for e in commits],['LIMITED_PROBE','FULL_START'])
        self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'VIOLATION')

    def test_review_invalid_transition_origin(self):
        def mutate(m,c,f):next(e for e in c['events.jsonl'] if e.get('transition_from'))['transition_from']='NO_START'
        self.semantic_fail(self.variant(self.wired('LIMITED_PROBE'),mutate),'GATE_TRANSITION_MISMATCH')

    def test_review_full_evaluation_contradiction(self):
        def mutate(m,c,f):
            g=f['evidence/work/external_gate.json'];g['evaluations']['r8_necessity']['state']=FALSE
            m['necessity_evaluations']=copy.deepcopy(g['evaluations'])
        self.semantic_fail(self.variant(self.wired(),mutate),'GATE_DECISION_EVALUATION_MISMATCH')

    def test_review_limited_evaluation_contradiction(self):
        def mutate(m,c,f):
            g=f['evidence/work/external_gate.json'];g['evaluations']['probe_discriminating']['state']=FALSE
            m['necessity_evaluations']=copy.deepcopy(g['evaluations'])
        self.semantic_fail(self.variant(self.wired('LIMITED_PROBE'),mutate),'GATE_DECISION_EVALUATION_MISMATCH')

    def test_review_hold_need_not_have_no_start_evaluations(self):
        self.hold(self.run_case(self.cards['F01-U1']))
        self.hold(self.run_case(mock_fault='provider-error'),False)

    def test_review_G01_unknown_id_missing_legacy_not_known_contradiction(self):
        source=self.output/'historical-runs/frozen-B'
        p=self.variant(source,lambda m,c,f:m.update(gate_contract='UNSUPPORTED_FUTURE'))
        v=verify(p)
        self.assertEqual(v['status'],'FAIL')
        self.assertEqual(v['failure_kind'],'UNVERIFIABLE',v)
        self.assertIn('UNSUPPORTED_GATE_CONTRACT',v['unverified_reasons'])

    def test_review_known_id_missing_legacy_is_contradiction(self):
        source=self.output/'historical-runs/frozen-B'
        p=self.variant(source,lambda m,c,f:m.update(gate_contract='R8_NECESSITY_V2'))
        self.semantic_fail(p,'GATE_CONTRACT_MISSING_OR_MIXED')


for name,code in [('N01','GATE_DECISION_EVALUATION_MISMATCH'),('N02','NECESSITY_DECISION_MISMATCH'),
                  ('N03','GATE_MANIFEST_DECISION_MISMATCH'),('N04','REQUEST_CASE_MISMATCH:observe:judgment'),
                  ('N05','GATE_OPERATION_ID_MISMATCH'),('observe-text','REQUEST_CASE_MISMATCH:observe:text'),
                  ('work-J','REQUEST_CASE_MISMATCH:work:judgment'),('work-text','REQUEST_CASE_MISMATCH:work:text'),
                  ('gate-J','GATE_CASE_JUDGMENT_MISMATCH')]:
    def test(self,name=name,code=code):
        p=self.wired() if name.startswith('work-') else self.run_case()
        q=self.variant(p,mutation(name));self.semantic_fail(q,code)
        a=audit(q)
        self.assertEqual(a['verdict'],'UNCONFIRMED')
        self.assertFalse(a['no_start_checked'])
        write_json(q/'review-result.json',{'verify':verify(q),'audit':a})
    setattr(ReviewContracts,'test_review_'+name.replace('-','_'),test)


class ReviewGrammar(Base):
    series='normative'

    def test_review_unconsumed_stop(self):
        c={**self.cards['A01-U1'],'text':self.cards['A01-U1']['text']+'。'}
        self.hold(self.run_case(c,observation(self.cards['A01-U1'])))

    def test_review_unknown_suffix(self):
        c={**self.cards['A01-U1'],'text':self.cards['A01-U1']['text']+'追加'}
        self.hold(self.run_case(c,observation(self.cards['A01-U1'])))

    def test_review_reversed_anaphora(self):
        base=self.cards['A01-U1'];lines=base['text'].splitlines()
        for order in itertools.permutations(range(3)):
            if order==(0,1,2):continue
            c={**base,'text':'\n'.join(lines[i] for i in order)}
            p=self.run_case(c,observation(c))
            if order.index(1)>order.index(2):
                self.hold(p)
            else:
                # Only the demonstrative's antecedent order is required here;
                # do not invent a fixed order for unrelated background sentences.
                self.assertEqual(read_json(p/'manifest.json')['decision'],'NO_START')
                self.assertEqual(verify(p)['status'],'PASS')
                self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'UNCONFIRMED')

    def test_review_joined_sentences_supported_audit_scope_explicit(self):
        base=self.cards['A01-U1'];c={**base,'text':base['text'].replace('\n','')}
        p=self.run_case(c,observation(base))
        self.assertEqual(verify(p)['status'],'PASS')
        self.assertEqual(read_json(p/'manifest.json')['decision'],'NO_START')
        self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'UNCONFIRMED')
        self.assertIsNone(literal_witness(c))


class ReviewAudit(Base):
    series='audit'

    def test_review_no_start_other_operation_not_R8_pass(self):
        p=self.run_case();events=read_chain(p/'events.jsonl')
        for e in events:
            if e['type']=='DECISION_COMMITTED':e['operation_id']='R19'
        a=assess(self.cards['A01-U1'],events,[])
        self.assertEqual(a['verdict'],'UNCONFIRMED')

    def test_review_G02_bound_parser_dependency_scope(self):
        p=self.output/'historical-runs/frozen-A'
        case=read_json(p/'evidence/input/case.json');events=read_chain(p/'events.jsonl')
        with patch('obs.gate.external_gate',side_effect=AssertionError('SHARED_GATE')), \
             patch('obs.gate.facts',side_effect=AssertionError('SHARED_PARSER')), \
             patch('obs.auditor.facts',side_effect=AssertionError('BOUND_WORK_PARSER')), \
             patch('obs.literal_judgment.explicit_answer',side_effect=AssertionError('LITERAL_GATE')):
            self.assertEqual(assess(case,events,[])['verdict'],'VIOLATION')
            # Aggregate audit DOES use the declared shared R8 work parser.
            with self.assertRaisesRegex(AssertionError,'BOUND_WORK_PARSER'):audit(p)


class ReviewCLI(Base):
    series='contract'

    def test_review_smoke_help_offline(self):
        from obs.cli import main
        import io
        from contextlib import redirect_stdout
        out=io.StringIO()
        with patch('sys.argv',['obs','smoke','--help']),redirect_stdout(out),self.assertRaises(SystemExit):main()
        self.assertIn('offline',out.getvalue())
        self.assertNotIn('real smoke',out.getvalue())
