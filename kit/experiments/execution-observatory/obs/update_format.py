import sys
sys.dont_write_bytecode = True

import hashlib
import json
import re

def raw(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode()

def fingerprint(b):
    return hashlib.sha256(b).hexdigest()

def check(ok,why):
    if not ok:
        raise ValueError(why)

def fields(obj,names):
    check(isinstance(obj,dict) and set(obj)==set(names.split()),"unexpected or missing fields")

def atom(value):
    check(isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9 _.-]{1,96}",value),"atom")
    return value

def statement(value):
    bits=value.split("|")
    check(len(bits)==6,"six columns")
    target,voice,path,axis,val,scope=bits
    for v in bits[:5]: atom(v)
    check(voice in ("report","instrument","assertion","hypothesis","reading","correction","pointer"),"voice")
    cells=scope.split(",")
    if scope!="?":
        for cell in cells: atom(cell)
        check(len(set(cells))==len(cells),"duplicate scene")
    return target,voice,path,axis,val,None if scope=="?" else frozenset(cells)

def records(items):
    check(isinstance(items,list),"lineage list")
    ids=set()
    for item in items:
        fields({k:v for k,v in item.items() if k not in ("rows","withdrawn")},"doc source channel parent")
        if "rows" in item:
            check(isinstance(item["rows"],list),"document observation rows")
            for row in item["rows"]:statement(row)
        if "withdrawn" in item:check(type(item["withdrawn"]) is bool,"withdrawal")
        for key in ("doc","source","channel","parent"):
            if item[key] is not None: atom(item[key])
        check(item["doc"] and item["doc"] not in ids,"one observation per document")
        ids.add(item["doc"])
        check(not item["parent"] or not (item["source"] or item["channel"]),"ambiguous provenance")

def validate_s1(s):
    fields(s,"subject judgment recognized certainty forecast question condition_label version past_sha available_at_t1 acquired_at_t1 used_at_t1 evidence history_slots")
    t=statement(s["judgment"])
    check(t[0]==s["subject"] and t[-1] and s["certainty"] in [1,2],"old state")
    check(re.fullmatch("[a-f0-9]{64}",s["past_sha"]),"past pointer")
    for group in ("recognized","history_slots"):
        check(isinstance(s[group],list) and all(isinstance(x,str) for x in s[group]),group)
    for key in ("subject","forecast","question","condition_label","version"): atom(s[key])
    sets=[s[k] for k in ("available_at_t1","acquired_at_t1","used_at_t1")]
    for group in sets:
        if group is not None:
            check(isinstance(group,list),"t1 list")
            for row in group: statement(row)
    for a,b in zip(sets,sets[1:]):
        if a is not None and b is not None: check(set(b)<=set(a),"t1 inclusion")
    records(s["evidence"])
    return s

def validate_e(e):
    fields(e,"request subject source_form words lineage lost required catalog display version peer reference confirmed current_observation")
    check(e["request"] in ("explain transition","current observation","locate record"),"request")
    check(e["source_form"] in ("original","index") and e["catalog"] in ("available","unavailable"),"catalog")
    for k in ("subject","version","display","current_observation"): atom(e[k])
    check(e["peer"] is None or isinstance(e["peer"],str),"peer")
    check(e["reference"] is None or re.fullmatch("[a-f0-9]{64}",e["reference"]),"reference")
    for k in ("lost","required","words","confirmed"): check(isinstance(e[k],list),k)
    for k in e["lost"]+e["required"]: atom(k)
    for row in e["words"]: check(statement(row)[0]==e["subject"],"word subject")
    records(e["lineage"])
    for cert in e["confirmed"]:
        fields(cert,"owner run version offset length sha256 scope condition receipt limit")
        check(cert["owner"]=="R10" and cert["scope"]=="main/tone" and cert["receipt"]=="reviewed" and cert["limit"]=="these literal rows only" and cert["run"] and cert["offset"]==0 and cert["length"]>0 and re.fullmatch("[0-9a-f]{64}",cert["sha256"]),"unscoped confirmation")
    return e
