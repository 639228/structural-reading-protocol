"""Text evidence contract. Raw text, observations and the reader's role assignments stay distinct."""
from pathlib import Path
from .events import encoded
from .material_contract import parse, require
from .source_loader import sha
from .full_record import Journal

def stamp(value):
    return sha(encoded(value))


def quote(source, text, start=0, end=None):
    raw=text.encode()
    if end is None:end=len(raw)
    return dict(source=source,edition=sha(raw),begin=start,end=end,text=raw[start:end].decode())


def bind(sources,ref):
    data=sources[ref["source"]].encode()
    a,b=ref["begin"],ref["end"]
    require(type(a)==type(b)==int and 0<=a<b<=len(data) and sha(data)==ref["edition"]
            and data[a:b].decode()==ref["text"],"SOURCE_BINDING")
    return data[a:b]


def checked(q):
    require(q["question"].strip() and q["scope"] and type(q["sources"]) is dict,"J_SCOPE")
    seen=set()
    for observation in q["interpretations"]:
        require(observation["id"] not in seen,"DUPLICATE_OBSERVATION")
        seen.add(observation["id"])
        bind(q["sources"],observation["quote"])
    return q["interpretations"]


def record(directory,unit,q,execute,audit):
    """Structural receipt only. Each owner supplies its own decision and its own audit."""
    root=Path(directory)
    before=stamp(q)
    ledger=Journal(root)
    ledger.append("REQUEST",q)
    ledger.append("REGISTER",dict(unit=unit,request=before))
    try:
        checked(q)
        answer=execute(parse(encoded(q)))
        require(stamp(q)==before,"PRE_MUTATION")
        ledger.append("RESULT",answer)
        audit(parse(encoded(q)),parse(encoded(answer)))
    except Exception as exc:
        ledger.append("INCOMPLETE",dict(kind=type(exc).__name__,detail=str(exc)[:200]))
        raise
    seal=ledger.append("AUDIT_RECEIVED",dict(unit=unit,body=stamp(answer),meaning="NOT_CERTIFIED"))
    return dict(unit=unit,root=str(root.resolve()),request=before,result=stamp(answer),head=seal)


def receive(ticket,owner,audit):
    from .full_audit import read_journal
    chain=read_journal(Path(ticket["root"]))
    require([e[0]for e in chain]==["REQUEST","REGISTER","RESULT","AUDIT_RECEIVED"]
            and ticket["unit"]==owner and ticket["head"]==chain[-1][2],"WRONG_RECEIPT")
    q,ans=chain[0][1],chain[2][1]
    require(stamp(q)==ticket["request"] and stamp(ans)==ticket["result"] and
            chain[1][1]==dict(unit=owner,request=stamp(q)) and
            chain[3][1]==dict(unit=owner,body=stamp(ans),meaning="NOT_CERTIFIED"),"UNBOUND")
    checked(q)
    audit(q,ans)
    return ans
