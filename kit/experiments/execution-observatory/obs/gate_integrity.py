"""Evidence structure checks, deliberately not a normative necessity validator."""
import json
import re
from .necessity_contract import (GATE_CONTRACT, OBSERVATION_CONTRACT,
                                 evaluation_errors, observation_errors, TRUE, FALSE, UNKNOWN, NOT_EVALUATED)


def check_gate_contract(manifest, events, gate, candidates, case, requests, read_saved):
    errors, unverified = [], []
    openings = [e for e in events if e['type'] == 'RUN_OPENED']
    ids = [manifest.get('gate_contract')] + [e.get('gate_contract') for e in openings]
    if gate is not None:
        ids.append(gate.get('gate_contract'))
    new_structure = ('necessity_evaluations' in manifest or manifest.get('observation_contract') == OBSERVATION_CONTRACT
                     or gate is not None and ('evaluations' in gate or 'positive_validator' in gate))
    known = any(x == GATE_CONTRACT for x in ids)
    unknown = any(x is not None and x != GATE_CONTRACT for x in ids)
    if unknown:
        unverified.append('UNSUPPORTED_GATE_CONTRACT')
    if unknown and len(set(x for x in ids if isinstance(x, str))) == 1 and all(x is not None for x in ids):
        return errors, unverified
    if known or new_structure:
        if any(x != GATE_CONTRACT for x in ids):
            errors.append('GATE_CONTRACT_MISSING_OR_MIXED')
        if manifest.get('observation_contract') != OBSERVATION_CONTRACT:
            errors.append('GATE_OBSERVATION_CONTRACT_MISMATCH')
        errors.extend(evaluation_errors(manifest.get('necessity_evaluations')))
        errors.extend(grounding_errors(manifest.get('necessity_evaluations'), case['text']))
        # Compare the actual sent user data, including unsuccessful attempts.
        # This is identity checking, not interpretation of text or judgment.
        for request_event, payload in requests:
            stage = request_event.get('stage')
            try:
                users = [m for m in payload['messages'] if m.get('role') == 'user']
                user = json.loads(users[0]['content']) if len(users) == 1 else None
                if not isinstance(user, dict):
                    raise ValueError('User data must be an object')
            except (KeyError, TypeError, ValueError):
                errors.append('REQUEST_CASE_PAYLOAD_INVALID')
                continue
            for field in ('text', 'judgment'):
                if user.get(field) != case[field]:
                    errors.append(f'REQUEST_CASE_MISMATCH:{stage}:{field}')
            if user.get('stage') != stage:
                errors.append('REQUEST_STAGE_MISMATCH')
        needs = [e for e in events if e['type'] == 'NECESSITY_DECIDED']
        decisions = [e for e in events if e['type'] == 'DECISION_COMMITTED']
        if any(e.get('operation_id') != 'R8' for e in needs + decisions):
            errors.append('GATE_OPERATION_ID_MISMATCH')
        if gate is None:
            errors.extend(pre_gate_evaluation_errors(manifest, events, read_saved))
            if needs or any(e['type'] == 'SIGN_OBSERVED' for e in events):
                errors.append('GATE_EVIDENCE_MISSING')
            if manifest.get('decision') not in (None, 'HOLD') or any(
                    e['type'] == 'DECISION_COMMITTED' and e.get('mode') != 'HOLD' for e in events):
                errors.append('DECISION_WITHOUT_GATE_EVALUATION')
        else:
            invalid_evaluations = evaluation_errors(gate.get('evaluations'))
            errors.extend(invalid_evaluations)
            errors.extend(grounding_errors(gate.get('evaluations'), case['text']))
            if not invalid_evaluations:
                errors.extend(decision_evaluation_errors(gate))
            if manifest.get('necessity_evaluations') != gate.get('evaluations'):
                errors.append('GATE_MANIFEST_EVALUATION_MISMATCH')
            if manifest.get('decision') != gate.get('decision'):
                # V2 manifest.decision records the initial gate result, not a later transition.
                errors.append('GATE_MANIFEST_DECISION_MISMATCH')
            if gate.get('judgment') != case['judgment']:
                errors.append('GATE_CASE_JUDGMENT_MISMATCH')
            if len(needs) != 1:
                errors.append('NECESSITY_EVENT_COUNT')
            for need in needs:
                if need.get('mode') != gate.get('decision'):
                    errors.append('NECESSITY_DECISION_MISMATCH')
                paths = {r['path'] for r in need['evidence_refs']}
                if not {'evidence/work/external_gate.json', 'evidence/input/case.json'} <= paths:
                    errors.append('NECESSITY_GATE_INPUT_LINK')
            if any(observation_errors(c) for c in candidates):
                errors.append('CONSUMED_INVALID_OBSERVATION')
            commits = [e for e in events if e['type'] == 'DECISION_COMMITTED'
                       and any(r['path'] == 'evidence/work/external_gate.json' for r in e['evidence_refs'])]
            if len(commits) != 1 or commits[0].get('mode') != gate.get('decision'):
                errors.append('GATE_COMMIT_DECISION_MISMATCH')
            elif decisions:
                initial = commits[0]
                if ('status' not in initial or 'status' not in gate
                        or initial['status'] != gate['status']):
                    errors.append('GATE_COMMIT_STATUS_MISMATCH')
                if initial != decisions[0] or initial.get('transition_from') is not None:
                    errors.append('GATE_INITIAL_COMMIT_MISMATCH')
                if any(not n.get('judgment_id') or n.get('judgment_id') != initial.get('judgment_id') for n in needs):
                    errors.append('GATE_JUDGMENT_ID_MISMATCH')
                previous_mode = initial.get('mode')
                for transition in decisions[1:]:
                    # Existing V2 transition is distinct from the first necessity evaluation.
                    # Future transition contracts require explicit support, not equality to initial mode.
                    if (previous_mode != 'LIMITED_PROBE' or transition.get('transition_from') != previous_mode
                            or transition.get('mode') != 'FULL_START'):
                        errors.append('GATE_TRANSITION_MISMATCH')
                    refs = [r for r in transition['evidence_refs']
                            if r['path'] == 'evidence/work/transition_gate.json']
                    if len(refs) != 1:
                        errors.append('TRANSITION_EVIDENCE_REF_MISSING')
                    else:
                        saved = json.loads(read_saved(refs[0]))
                        if not isinstance(saved, dict):
                            errors.append('TRANSITION_EVIDENCE_SHAPE')
                        else:
                            if saved.get('decision') != transition.get('mode'):
                                errors.append('TRANSITION_EVIDENCE_DECISION_MISMATCH')
                            if saved.get('independently_checked') is not True:
                                errors.append('TRANSITION_CHECK_NOT_CONFIRMED')
                    previous_mode = transition.get('mode')
            if gate.get('decision') not in ('NO_START', 'HOLD', 'LIMITED_PROBE', 'FULL_START'):
                errors.append('GATE_DECISION_VALUE')
    elif not unknown and gate is not None:
        # Recognize the historical finite shape, not mere absence of an ID.
        required = {'decision', 'status', 'checks', 'policy_evidence', 'norm_refs', 'facts',
                    'unknown_sentences', 'reason_ja', 'judgment', 'unexamined_judgment_sufficient'}
        check_keys = {'complete_supported_text', 'candidate_quotes_grounded', 'current_judgment_supported',
                      'specific_S_L', 'necessity', 'discriminating_probe'}
        if (set(gate) != required or not isinstance(gate.get('checks'), dict)
                or set(gate['checks']) != check_keys
                or any(type(v) is not bool for v in gate['checks'].values())):
            unverified.append('UNSUPPORTED_LEGACY_GATE_SHAPE')
    return errors, unverified


def grounding_errors(evaluations, text):
    """Complete sentence/line identity only. No semantic parser or truth test."""
    if evaluation_errors(evaluations):
        return []  # Shape errors are reported by the caller.
    units = {s for s in re.split(r'(?<=。)|\n', text.strip()) if s.strip() and s != '。'}
    return ['EVALUATION_QUOTE_NOT_GROUNDED:' + key for key, item in evaluations.items()
            if any(not q.strip() or q not in units for q in item['quotes'])]


def pre_gate_evaluation_errors(manifest, events, read_saved):
    """Reachability and saved format-result consistency, not proof of hidden execution."""
    values = manifest.get('necessity_evaluations')
    if evaluation_errors(values):
        return []
    errors = ['EVALUATION_BEFORE_GATE:' + key for key, item in values.items()
              if key != 'response_contract_valid' and item['state'] != NOT_EVALUATED]
    item = values['response_contract_valid']
    responses = [e for e in events if e['type'] == 'PROVIDER_RESPONSE_SAVED' and e.get('stage') == 'observe']
    if not responses:
        if item['state'] != NOT_EVALUATED:
            errors.append('RESPONSE_EVALUATION_WITHOUT_RESPONSE')
        return errors
    # Saving a response or even confirming candidate supply does not prove that
    # JSON/contract inspection was reached. Keep a pre-inspection stop unevaluated.
    if item['state'] == NOT_EVALUATED:
        return errors
    if len(responses) != 1:
        return errors + ['RESPONSE_EVALUATION_RESPONSE_LINK']
    response = responses[0]
    supplies = [e for e in events if e['type'] == 'CANDIDATE_INFO_SUPPLIED'
                and e.get('call_id') == response.get('call_id') and e['seq'] > response['seq']]
    if len(supplies) != 1:
        return errors + ['RESPONSE_EVALUATION_BEFORE_SUPPLY_CHECK']
    try:
        parsed = json.loads(read_saved(response['evidence_refs'][1]))
    except (ValueError, TypeError):
        expected = (FALSE, 'INVALID_JSON')
    else:
        expected = (FALSE, 'INVALID_RESPONSE') if observation_errors(parsed) else (TRUE, 'VALID_RESPONSE')
    if (item['state'], item['reason_code']) != expected:
        errors.append('RESPONSE_EVALUATION_RESULT_MISMATCH')
    return errors


def decision_evaluation_errors(gate):
    """Check recorded claims against V2 modes; never establish those claims as true."""
    states = {key: item['state'] for key, item in gate['evaluations'].items()}
    sufficient, necessary = states['judgment_without_r8_sufficient'], states['r8_necessity']
    mode = gate.get('decision')
    invalid = sufficient == TRUE and necessary == TRUE
    if mode == 'NO_START':
        invalid |= sufficient != TRUE or necessary != FALSE
    elif mode == 'FULL_START':
        invalid |= sufficient != FALSE or necessary != TRUE or states['full_feasible'] != TRUE
    elif mode == 'LIMITED_PROBE':
        # Inspection may itself settle necessity; UNKNOWN is not silently promoted to TRUE.
        invalid |= sufficient not in (FALSE, UNKNOWN) or necessary not in (TRUE, UNKNOWN)
        invalid |= states['probe_discriminating'] != TRUE or states['probe_feasible'] != TRUE
    if mode in ('NO_START', 'FULL_START', 'LIMITED_PROBE'):
        invalid |= any(states[k] != TRUE for k in ('response_contract_valid', 'quotes_grounded', 'j_scope_supported'))
    if mode in ('FULL_START', 'LIMITED_PROBE'):
        invalid |= states['candidate_specific'] != TRUE
    return ['GATE_DECISION_EVALUATION_MISMATCH'] if invalid else []
