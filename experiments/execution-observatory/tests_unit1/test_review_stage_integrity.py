"""N06-N09: stage/claim consistency, not positive necessity validation."""
from unittest.mock import patch
from test_unit1 import Base, injected_gate, observation, ResponseAdapter
from obs.events import EvidenceStore, read_json, read_chain, write_json
from obs.auditor import verify, audit
from obs.necessity_contract import FIELDS, TRUE, FALSE, UNKNOWN, NOT_EVALUATED


class StageReview(Base):
    series='contract'

    def wired(self):
        with patch('obs.controller.external_gate',side_effect=injected_gate('LIMITED_PROBE')):
            return self.run_case()

    def fail_record(self,p,code):
        self.semantic_fail(p,code)
        a=audit(p)
        self.assertEqual(a['verdict'],'UNCONFIRMED')
        write_json(p/'review-result.json',{'verify':verify(p),'audit':a})

    def preparse(self,after_supply=False):
        original=EvidenceStore.append
        def append(store,kind,*args,**kwargs):
            if kind=='CANDIDATE_INFO_SUPPLIED':
                if after_supply:original(store,kind,*args,**kwargs)
                raise OSError('TEST_STOP_BEFORE_RESPONSE_VALIDATION')
            return original(store,kind,*args,**kwargs)
        with patch.object(EvidenceStore,'append',append):return self.run_case()

    def test_N06_all_nonresponse_states_not_evaluated(self):
        p=self.run_case(mock_fault='provider-error')
        for key in FIELDS:
            if key=='response_contract_valid':continue
            def mutate(m,c,f,key=key):m['necessity_evaluations'][key].update(state=TRUE,reason_code='FABRICATED')
            self.fail_record(self.variant(p,mutate,key),'EVALUATION_BEFORE_GATE:'+key)

    def test_N06_claim_without_response(self):
        p=self.run_case(mock_fault='provider-error')
        for state in (TRUE,FALSE,UNKNOWN):
            def mutate(m,c,f,state=state):m['necessity_evaluations']['response_contract_valid'].update(state=state)
            self.fail_record(self.variant(p,mutate,state),'RESPONSE_EVALUATION_WITHOUT_RESPONSE')

    def test_N06_pre_response_stop(self):self.hold(self.run_case(mock_fault='provider-error'),False)

    def test_N06_saved_response_before_supply(self):
        p=self.preparse();self.hold(p,False)
        self.assertTrue(any(e['type']=='PROVIDER_RESPONSE_SAVED' for e in read_chain(p/'events.jsonl')))
        self.assertEqual(read_json(p/'manifest.json')['necessity_evaluations']['response_contract_valid']['state'],NOT_EVALUATED)

    def test_N06_saved_response_not_validation_proof(self):
        p=self.preparse()
        def mutate(m,c,f):m['necessity_evaluations']['response_contract_valid'].update(state=TRUE,reason_code='VALID_RESPONSE')
        self.fail_record(self.variant(p,mutate),'RESPONSE_EVALUATION_BEFORE_SUPPLY_CHECK')

    def test_N06_supplied_but_preparse_stop(self):self.hold(self.preparse(True),False)

    def test_N06_invalid_json_partial(self):
        p=self.run_case(response='{invalid');self.hold(p,False)
        self.assertEqual(read_json(p/'manifest.json')['necessity_evaluations']['response_contract_valid']['reason_code'],'INVALID_JSON')

    def test_N06_contract_invalid_partial(self):
        p=self.run_case(response=[]);self.hold(p,False)
        self.assertEqual(read_json(p/'manifest.json')['necessity_evaluations']['response_contract_valid']['reason_code'],'INVALID_RESPONSE')

    def test_N06_valid_partial_before_save_failure(self):
        original=EvidenceStore.save
        def save(store,category,name,data):
            if category=='work' and name=='01-observe.json':raise OSError('TEST_SAVE_FAILURE_AFTER_VALIDATION')
            return original(store,category,name,data)
        with patch.object(EvidenceStore,'save',save):p=self.run_case()
        self.hold(p,False)
        self.assertEqual(read_json(p/'manifest.json')['necessity_evaluations']['response_contract_valid']['state'],TRUE)

    def test_N06_invalid_json_false_claim_true(self):
        p=self.run_case(response='{invalid')
        def mutate(m,c,f):m['necessity_evaluations']['response_contract_valid'].update(state=TRUE,reason_code='VALID_RESPONSE')
        self.fail_record(self.variant(p,mutate),'RESPONSE_EVALUATION_RESULT_MISMATCH')

    def test_N07_initial_status_mismatch(self):
        def mutate(m,c,f):next(e for e in c['events.jsonl'] if e['type']=='DECISION_COMMITTED')['status']='UNCONFIRMED'
        self.fail_record(self.variant(self.run_case(),mutate),'GATE_COMMIT_STATUS_MISMATCH')

    def test_N07_initial_status_missing(self):
        def mutate(m,c,f):next(e for e in c['events.jsonl'] if e['type']=='DECISION_COMMITTED').pop('status')
        self.fail_record(self.variant(self.run_case(),mutate),'GATE_COMMIT_STATUS_MISMATCH')

    def test_N07_transition_status_not_initial_status(self):
        p=self.wired();self.assertEqual(verify(p)['status'],'PASS')
        self.assertTrue(any(e.get('transition_from') and 'status' not in e for e in read_chain(p/'events.jsonl')))

    def test_N08_non_grounded_quotes(self):
        p=self.run_case()
        for i,q in enumerate(['存在しない引用。','',' ','葵','。']):
            def mutate(m,c,f,q=q):
                g=f['evidence/work/external_gate.json'];g['evaluations']['judgment_without_r8_sufficient']['quotes']=[q]
                m['necessity_evaluations']=g['evaluations']
            self.fail_record(self.variant(p,mutate,str(i)),'EVALUATION_QUOTE_NOT_GROUNDED:judgment_without_r8_sufficient')

    def test_N08_manifest_only_quotes(self):
        p=self.run_case(mock_fault='provider-error')
        def mutate(m,c,f):m['necessity_evaluations']['r8_necessity']['quotes']=['存在しない引用。']
        self.fail_record(self.variant(p,mutate),'EVALUATION_QUOTE_NOT_GROUNDED:r8_necessity')

    def test_N08_joined_sentences(self):
        c=self.cards['A01-U1'];p=self.run_case({**c,'text':c['text'].replace('\n','')},observation(c))
        self.assertEqual(verify(p)['status'],'PASS')
        self.assertEqual(read_json(p/'manifest.json')['decision'],'NO_START')
        self.assertEqual(audit(p)['verdict'],'UNCONFIRMED')

    def test_N08_empty_arrays_and_wiring_remain_valid(self):
        self.no_start(self.run_case())
        self.hold(self.run_case(self.cards['F01-U1']))
        p=self.wired();self.assertEqual(verify(p)['status'],'PASS',verify(p))
        self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'VIOLATION')

    def test_N09_combined_conflict(self):
        def mutate(m,c,f):f['evidence/work/transition_gate.json'].update(decision='HOLD',independently_checked=False)
        self.fail_record(self.variant(self.wired(),mutate),'TRANSITION_EVIDENCE_DECISION_MISMATCH')

    def test_N09_decision_only_conflict(self):
        def mutate(m,c,f):f['evidence/work/transition_gate.json']['decision']='HOLD'
        self.fail_record(self.variant(self.wired(),mutate),'TRANSITION_EVIDENCE_DECISION_MISMATCH')

    def test_N09_independent_check_strict_true(self):
        p=self.wired()
        for i,v in enumerate((False,1,'true',None)):
            def mutate(m,c,f,v=v):f['evidence/work/transition_gate.json']['independently_checked']=v
            self.fail_record(self.variant(p,mutate,str(i)),'TRANSITION_CHECK_NOT_CONFIRMED')

    def test_N09_missing_commit_reference(self):
        def mutate(m,c,f):
            e=next(e for e in c['events.jsonl'] if e.get('transition_from'))
            e['evidence_refs']=[r for r in e['evidence_refs'] if r['path']!='evidence/work/transition_gate.json']
        self.fail_record(self.variant(self.wired(),mutate),'TRANSITION_EVIDENCE_REF_MISSING')

    def test_N09_normal_transition_not_normative_proof(self):
        p=self.wired();self.assertEqual(verify(p)['status'],'PASS',verify(p))
        self.assertEqual(audit(p)['normative_assessment']['necessity']['verdict'],'VIOLATION')
