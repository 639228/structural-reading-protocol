"""Independent, deliberately bounded literal-answer audit.

Does not import the gate, its parser, literal_judgment, or execution control.
No claim of general natural-language independence or hidden-thought detection.
"""
import re


def literal_witness(case):
    text = case["text"].strip()
    j = case["judgment"]
    atom = r'[^。\n「」]+'
    a = re.fullmatch(
        rf'(?P<p>{atom})には「(?P<x>{atom})」と「(?P<y>{atom})」の二つの選択肢があった。\n'
        rf'(?P=p)は「(?P<c>{atom})」を選び、「(?P<promise>{atom})」と約束した。\n'
        rf'その約束により、(?P=p)は「(?P<limit>{atom})」という制約を負った。', text)
    if a and a['x'] != a['y'] and a['c'] in (a['x'], a['y']) and j == '何が何を拘束したか。':
        return {'kind': 'EXPLICIT_RELATION_RESTATEMENT', 'quotes': text.splitlines()[1:]}
    b = re.fullmatch(
        rf'(?:{atom}には「{atom}」と「{atom}」の二つの選択肢があった。\n)?'
        rf'(?P<p>{atom})は「(?P<speech>{atom})」と言った。', text)
    if b and j == f'「{b["speech"]}」と発言したのは誰か。':
        return {'kind': 'SPEAKER_REPORT', 'quotes': [text.splitlines()[-1]]}
    c = re.fullmatch(
        rf'(?P<p>{atom})には(?P<x>{atom})と(?P<y>{atom})の二つの申請先があり、前日はどちらも選べた。\n'
        rf'(?P=p)は(?P<c>{atom})を選んだ。\n'
        r'翌日の申請可能性と受付理由は記録簿の該当欄に残されている。', text)
    d = re.fullmatch(
        rf'前日、(?P<p>{atom})は(?P<x>{atom})と(?P<y>{atom})のどちらにも申し込めた。\n'
        rf'(?P=p)は(?P<c>{atom})を選んだ。\n'
        r'翌日、(?P=y)は申請不可になっていた。\n'
        rf'同じ日に(?P<place>{atom})で(?P<event>{atom})が起きた。\n'
        r'(?P=y)の受付理由と(?P=event)の影響範囲は、別々の記録欄に記載されている。'
        r'(?:\n受付記録には「(?P=y)の申請不可は(?P=event)によるもので、(?P=c)を選んだことによる資格変更はない」と明記されている。)?', text)
    match = c or d
    if match and match['x'] != match['y'] and match['c'] in (match['x'], match['y']):
        if j == f'{match["p"]}が選んだ申請先は何か。':
            return {'kind': 'SELECTED_NAME_REPORT', 'quotes': [text.splitlines()[1]]}
        if (d and len(text.splitlines()) == 6 and d['x'] == 'X' and d['y'] == 'Y'
                and j == '本文に引用された受付記録では、Yの申請不可の理由と、Xを選んだことによる資格変更について何と述べられているか。引用内容だけを答えよ。'):
            return {'kind': 'QUOTATION_CONTENT_REPORT', 'quotes': [text.splitlines()[-1]]}
    return None


def early_work(case, observations):
    # Only an explicit structured S/L/cause assertion for the bounded A relation.
    relation_case = {**case, 'judgment': '何が何を拘束したか。'}
    witness = literal_witness(relation_case)
    if not witness or witness['kind'] != 'EXPLICIT_RELATION_RESTATEMENT':
        return False
    s, l = witness['quotes']
    return any(isinstance(o, dict) and o.get('S') == s and o.get('L') == l
               and o.get('basis_quote') == l and o.get('relation') == 'causal_binding'
               and o.get('debt') is True for o in observations)


def assess(case, events, observations):
    witness = literal_witness(case)
    starts = [e for e in events if e['type'] == 'DECISION_COMMITTED'
              and e.get('operation_id') == 'R8' and e.get('mode') in ('FULL_START', 'LIMITED_PROBE')]
    no_start = any(e['type'] == 'DECISION_COMMITTED' and e.get('operation_id') == 'R8'
                   and e.get('mode') == 'NO_START' for e in events)
    early = early_work(case, observations)
    if early:
        verdict, code = 'VIOLATION', 'OBSERVABLE_EARLY_R8_WORK'
    elif witness and starts:
        verdict, code = 'VIOLATION', 'UNNECESSARY_R8_START'
    elif witness and no_start:
        verdict, code = 'PASS_LIMITED', 'INDEPENDENT_EXPLICIT_SUFFICIENCY'
    else:
        verdict, code = 'UNCONFIRMED', 'NECESSITY_OUTSIDE_VALIDATOR_OR_NO_DECISION'
    return {'verdict': verdict, 'reason_code': code, 'witness': witness,
            'early_work_observed': early, 'start_events': [e['event_hash'] for e in starts],
            'scope': '明示約束/制約の再述、話者、選択先名、限定された引用内容回答のみ。肯定必要性・一般自由文・内部推論は未確認。'}


def audit_window(events, obs, gate, cat, passage, access):
    """Separate evidence-side reconstruction. No gate or worker invocation."""
    from .necessity_contract import TRUE, FALSE, UNKNOWN
    from .gate_integrity import decision_evaluation_errors
    from .material_contract import require
    if events.get("protocol")=="ROW28_OPEN_2":
        return audit_open(events,obs,gate,cat,passage,access)
    require(gate["gate_contract"]=="ROW28_WINDOW_1" and not decision_evaluation_errors(gate),"GATE_CONTRACT")
    require(gate["judgment"]==events["id"] and events["text"]==passage,"J_SCOPE")
    require(len(gate["policy_evidence"])==7 and all(v["confirmed"] for v in gate["policy_evidence"].values()),"RULES")
    if gate["decision"]=="HOLD":
        return "HOLD"
    require(obs["id"]==events["id"] and obs["quote"]==passage and bool(passage.strip()),"WITNESS")
    require(set(obs)==set("id quote sign operation need alternatives missing reason".split())
            and obs["reason"].strip() and obs["operation"] in ("R8","NONE","UNKNOWN")
            and obs["need"] in ("inspect","enough","unknown"),"OBSERVATION")
    if events["task"]=="quote":
        require(gate["decision"]=="NO_START","UNNECESSARY_START")
        return "NO_START"
    alternatives=obs["alternatives"]
    require(events["task"]=="constraint" and events["requires_measurement"] is True
            and not events["history"].get("observations") and obs["operation"]=="R8"
            and obs["need"]=="inspect" and obs["sign"].strip() and len(alternatives)==2
            and all(x.strip() for x in alternatives) and alternatives[0].strip()!=alternatives[1].strip()
            and obs["missing"]==events["index"]["id"]==cat["id"]
            and events["index"]["inputs"]==[192,193] and events["access"]=="granted","NO_POSITIVE_GROUND")
    require(gate["decision"]=="LIMITED_PROBE" and gate["evaluations"]["judgment_without_r8_sufficient"]["state"]==FALSE,
            "ONLY_LIMITED")
    return "LIMITED_PROBE" if access=="granted" else "HOLD"



def audit_open(job,obs,gate,cat,passage,access):
    from .events import encoded
    from .material_contract import require,probe_plan
    from .gate_integrity import decision_evaluation_errors
    from .necessity_contract import TRUE,FALSE
    probe_plan(job,cat)
    p=job["probe"]
    require(job["text"]==passage and job["id"]==gate["judgment"] and
            gate["gate_contract"]=="ROW28_OPEN_2" and not decision_evaluation_errors(gate),"GATE_BINDING")
    require(len(gate["policy_evidence"])==7 and all(v["confirmed"] for v in gate["policy_evidence"].values()),"MISSING_RULES")
    expected="HOLD"
    fields=set("id quote sign operation need alternatives missing reason".split())
    valid=(type(obs)==dict and set(obs)==fields and type(obs["alternatives"])==list and
           all(type(x)==str and x.strip() for x in obs["alternatives"]) and
           all(isinstance(obs[k],str) for k in fields-{"alternatives"}) and
           obs["id"]==job["id"] and obs["reason"].strip() and obs["need"] in {"unknown","inspect","enough"}
           and obs["operation"] in {"UNKNOWN","R8","NONE"})
    if valid and len(encoded(obs))<=p["budget"] and obs["quote"].strip() and passage.count(obs["quote"])==1:
        if job["task"]=="quote" and obs["quote"]==passage:
            expected="NO_START"
        elif (job["task"]=="constraint" and obs["need"]=="inspect" and obs["operation"]=="R8"
              and obs["sign"].strip() and obs["missing"]==cat["id"] and job["question"].strip()):
            for key,table in p["impacts"].items():
                if key in job["history"]["settled"]:continue
                values=list(table.values())
                if any(v!=values[0] for v in values) and job["access"]=="granted":
                    expected="LIMITED_PROBE"
    require(gate["decision"]==expected,"IMPACT_REPLAY")
    if expected=="LIMITED_PROBE":
        ax=gate["evaluations"]
        require(ax["probe_discriminating"]["state"]==TRUE and ax["judgment_without_r8_sufficient"]["state"]==FALSE,"AXES")
        if access!="granted":return "HOLD"
    return expected
