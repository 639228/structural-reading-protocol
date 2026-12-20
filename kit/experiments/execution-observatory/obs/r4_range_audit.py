from pathlib import Path
from .r4_store import read, sha, parse
from .material_contract import require

def validate(q,result):
    from .full_audit import receipt_path
    root=receipt_path(result["root"])
    if "earlier_record" in q:
        require(result["earlier_record"]==q["earlier_record"] and result["current_hypothesis"]==q["now"]
                and result["then_reported"]==q["then"],"HISTORY_VERSION")
    traces=read(root/"trace.json")["stores"]
    consumed=0
    used=0
    history={}
    require(len(result["ranges"])==len(q["interpretations"]) and result["question"]==q["question"],"RANGE_COUNT")
    for obs,r in zip(q["interpretations"],result["ranges"]):
        f=obs["quote"]
        require(all(r[k]==obs[k] for k in ("id","role","subject")) and
                all(r[k]==f[k] for k in ("source","edition","begin","end")),"RANGE_KEY")
        origin=q["sources"][f["source"]].encode()
        a,b=f["begin"],f["end"]
        require(sha(origin)==f["edition"] and 0<=a<b<=len(origin) and origin[a:b].decode()==f["text"],"ORIGIN")
        denied=("OUT_OF_SCOPE" if r["subject"]!=q["scope"] else "INACCESSIBLE" if f["source"] not in q["allowed"]
                else "BYTE_BUDGET" if used+b-a>q["byte_budget"] else None)
        if denied:
            require(r["state"]==denied and "text" not in r and "chunks" not in r,"UNAUTHORIZED")
            continue
        used+=b-a
        require(r["state"]=="RETURNED" and r["text"].encode()==origin[a:b],"REASSEMBLY")
        for start,end,digest in r["chunks"]:
            require(start==a and start<end<=min(start+192,b),"NONCONTIGUOUS")
            data=origin[start:end]
            data.decode()
            require(sha(data)==digest and consumed<len(traces),"RANGE_SHA")
            base=root/str(consumed)
            tr=traces[consumed]
            consumed+=1
            resp=["text",data.hex(),f["edition"]]
            require((base/"windows/record.H").read_bytes()==data and tr["exit"]==0 and
                    read(base/"catalog.json")=={"record":{"H":{"version":f["edition"],"sha":digest,"size":len(data)}}} and
                    parse(bytes.fromhex(tr["request"]))==["record","H"] and parse(bytes.fromhex(tr["response"]))==resp and
                    tr["io"]==[parse(v)for v in (base/"H.journal").read_bytes().splitlines()]==[
                     ["open","record","H"],["read","record","H",len(data),digest],["reply","record","H",resp]],"CHILD_CHAIN")
            a=end
        require(a==b,"TRUNCATION")
        if r["role"] in q["prior"]:
            history.setdefault(r["role"],set()).add(q["prior"][r["role"]]==origin[f["begin"]:b].decode())
    states={k:{frozenset():"UNRESOLVED",frozenset([True]):"EXACT",frozenset([False]):"DIFFERS",
               frozenset([True,False]):"CONFLICT"}[frozenset(history.get(k,[]))] for k in q["prior"]}
    require(result["history"]==states and consumed==len(traces) and used==result["bytes_used"],"RANGE_AUDIT")


def audit_historical(q,r):
    from .text_evidence import receive
    from .full_audit import read_journal
    t=q["ticket"]
    result=receive(t,"U7",validate)
    original=read_journal(Path(t["root"]))[0][1]
    require(original["scope"]==q["scope"] and original["then"]==q["then"]==r["then"] and
            original["now"]==q["now"]==r["current"] and r["meaning"]=="INTERPRETATION","NO_RETROJECTION")
    groups={}
    seen=set()
    for seg in result["ranges"]:
        roles=groups.setdefault(seg["role"],[])
        for a in q["interpretations"]:
            if a.get("range",a["id"])!=seg["id"]:continue
            seen.add(seg["id"])
            b=a["quote"]
            start=b["begin"]-seg["begin"]
            end=b["end"]-seg["begin"]
            require(seg["state"]=="RETURNED" and b["edition"]==seg["edition"] and b["source"]==seg["source"]
                    and 0<=start<end<=len(seg["text"].encode()) and seg["text"].encode()[start:end]==b["text"].encode()
                    and a["reason"].strip() and a["relation"] in ("unknown","support","oppose"),"R4_RANGE")
            roles.append(a["relation"])
    expected={}
    for k,values in groups.items():
        value="UNCONFIRMED"
        if "support" in values and "oppose" in values:value="COMPETING"
        elif values and "unknown" not in values:value="SUPPORTED" if "support" in values else "OPPOSED"
        expected[k]=value
    require(expected==r["assessed_now"] and r["basis"]==q["interpretations"] and all(a.get("range",a["id"]) in seen for a in r["basis"]) and len({a["id"] for a in r["basis"]})==len(r["basis"]) and
            r["unexamined"]==sorted({x["id"]for x in result["ranges"]}-seen),"R4_SUPPORT")
