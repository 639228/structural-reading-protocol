"""Finite historical reading. Execution sees only PRE and granted packets."""
import re

PERSON="(葵|澪)"
OBJ="(灯|札)"
PLACE="(舟着場|広場)"
BEN="(帰る人|番人)"
SCOPE="(行為と目的|行為)"
UNKNOWN="……。"


class Contract(ValueError):
    pass


def observe(packet,slot,binding):
    t=packet.raw.decode("utf8").rstrip(" ")
    if t==UNKNOWN:
        return "unknown"
    place,person,obj,beneficiary=binding
    if slot=="H":
        m=re.fullmatch(PLACE+"で、(葵|澪|その人)は"+OBJ+"に手を伸ばした。",t)
        if not m:
            raise Contract("heading-grammar")
        if m[1]!=place or m[3]!=obj:
            return "different"
        if m[2]=="その人":
            return "antecedent"
        return "same" if m[2]==person else "different"
    if slot=="A":
        m=re.fullmatch(PERSON+"は"+OBJ+"を(残した|残さなかった)。",t)
        if not m:
            raise Contract("action-grammar")
        if (m[1],m[2])!=(person,obj):
            return "unknown"
        return "yes" if m[3]=="残した" else "no"
    m=re.fullmatch("それは"+BEN+"のため(だった|ではなかった)。",t)
    if not m:
        raise Contract("purpose-grammar")
    if m[1]!=beneficiary:
        return "other" if m[2]=="だった" else "unknown"
    return "yes" if m[2]=="だった" else "no"


def request(q):
    if q in ("","手掛かりの箇所を示せ"):
        return "idle",(),None
    m=re.fullmatch("今の回の"+SCOPE+"を述べよ",q)
    if m:
        return "now",(),m[1]
    m=re.fullmatch(r"第([1-9][0-9]{0,2})回の箇所([A-Za-z0-9_-]{1,24})に今の"+SCOPE+"の根拠はあるか",q)
    if m:
        return "named",(int(m[1]),m[2]),m[3]
    m=re.fullmatch("手掛かりが"+PLACE+"・"+PERSON+"・"+OBJ+"の場面なら、そこに今の"+SCOPE+"の根拠はあるか",q)
    if m:
        return "conditional",m.groups()[:3],m[4]
    if re.fullmatch("手掛かりは"+PLACE+"・"+PERSON+"・"+OBJ+"の場面か",q):
        return "scene",(),None
    raise Contract("question-grammar")


def later(lines):
    facts=[None,None,None]
    seen=set()
    for line in lines:
        t=line.rstrip(" ")
        if t==UNKNOWN:
            continue
        a=re.fullmatch(PERSON+"は"+OBJ+"を(残した|残さなかった)。",t)
        c=re.fullmatch("それは"+BEN+"のため(だった|ではなかった)。",t)
        h=re.fullmatch(PLACE+"で、(葵|澪|その人)は"+OBJ+"に手を伸ばした。",t)
        role="A" if a else "C" if c else "H" if h else None
        if not role or role in seen or (role=="H" and seen) or (role=="A" and "C" in seen):
            raise Contract("N-grammar")
        seen.add(role)
        if a and a[3]=="残した":
            facts[:2]=[a[1],a[2]]
        if c and c[2]=="だった" and facts[0]:
            facts[2]=c[1]
    return facts


def run(p,prior,io):
    mode,ref,scope=request(p["question"])
    facts=later(p["later"])
    out=dict(current=facts,past_reader=p["recognition"],scope=scope,contribution="not-tested",
             reason=None,components={},basis=[],handoffs=[],reused=None)
    extra={"版注の記述も確かめよ":"0-18","引用元を特定せよ":"R5","当時の読みからの更新を示せ":"R18"}
    if p["extra"]:
        out["handoffs"].append([extra[p["extra"]],p["extra"]])

    def end(reason,contribution="not-tested",owner=None):
        out.update(reason=reason,contribution=contribution)
        if p["question"]=="手掛かりの箇所を示せ":
            pointer=(p["locator"] or {}).get("id")
            out["location"]=next(([r["episode"],r["id"]] for r in p["past"] if r["id"]==pointer),None)
        if out["components"].get("C")=="other":
            out["purpose_detail"]={"requested_beneficiary":"unresolved","observed":"different-beneficiary"}
        if owner:
            out["handoffs"].append([owner,reason])
        return out

    if mode not in ("named","conditional"):
        return end({"scene":"scene-only","now":"current-only","idle":"no-history-demand"}[mode])
    if prior is not None:
        out["reused"]=prior
        return end("already-checked")
    if not facts[0] or (scope=="行為と目的" and not facts[2]):
        return end("meaning-unresolved",owner="R10")
    i=ref[1] if mode=="named" else (p["locator"] or {}).get("id")
    row=next((r for r in p["past"] if r["id"]==i),None)
    if not row or (mode=="named" and row["episode"]!=ref[0]):
        return end("reference-unfixed",owner="0-1")
    if row["role"]!="本文":
        return end("role-unresolved",owner="0-8")
    if row["access"]!="可":
        return end("inaccessible","unresolved","0-6")
    scene=list(ref) if mode=="conditional" else [row[k] for k in ("place","person","object")]
    if mode=="named" and (not all(scene) or scene[1:]!=facts[:2]):
        return end("binding-unfixed",owner="0-1")
    if mode=="conditional" and scene[1:]!=facts[:2]:
        return end("different-current-target")
    binding=scene+[facts[2]]

    def inspect(slot):
        packet=io.get(i,slot)
        value=observe(packet,slot,binding)
        out["basis"].append([i,row["version"],slot,packet.raw.hex(),value])
        return value

    try:
        if mode=="conditional":
            io.register("candidate",i)
            h=inspect("H")
            if h=="antecedent":
                return end("antecedent",owner="R1")
            if h!="same":
                return end("nonmaterial" if h=="different" else "candidate-unresolved")
        io.register("full",i)
        a=inspect("A")
        out["components"]["A"]=a
        if scope=="行為と目的":
            out["components"]["C"]="unexamined"
        if a!="yes":
            return end("action-"+a,"absent" if a=="no" else "unresolved")
        if scope=="行為":
            return end("action-sufficient","present")
        c=inspect("C")
        out["components"]["C"]=c
        return end("purpose-"+c,"present" if c=="yes" else "partial")
    except OSError:
        return end("inaccessible","partial" if out["components"].get("A")=="yes" else "unresolved","0-6")
    except (Contract,UnicodeError) as exc:
        return end("contract:"+str(exc),"outside-contract")
    except RuntimeError as exc:
        return end("integrity:"+str(exc),"unconfirmed")

