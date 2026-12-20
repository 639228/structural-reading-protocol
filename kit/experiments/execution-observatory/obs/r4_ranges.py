"""Variable UTF-8 ranges over the unmodified R4 store and the U9 window broker."""
from pathlib import Path
from .r4_store import write, sha, read
from .material_contract import require
from .update_broker import window
from .text_evidence import bind

def retrieve(q,root):
    """One version and arbitrary named ranges. The store's 192-byte contract still applies."""
    root=Path(root)
    root.mkdir(exist_ok=False)
    trace={"stores":[]}
    results=[]
    used=0
    for i,row in enumerate(q["interpretations"]):
        ref=row["quote"]
        origin=dict(id=row["id"],role=row["role"],subject=row["subject"],edition=ref["edition"],
                    source=ref["source"],begin=ref["begin"],end=ref["end"])
        if row["subject"]!=q["scope"]:
            results.append(dict(**origin,state="OUT_OF_SCOPE"))
            continue
        if ref["source"] not in q["allowed"]:
            results.append(dict(**origin,state="INACCESSIBLE"))
            continue
        value=bind(q["sources"],ref)
        if used+len(value)>q["byte_budget"]:
            results.append(dict(**origin,state="BYTE_BUDGET",needed=len(value)))
            continue
        used+=len(value)
        found=bytearray()
        chunks=[]
        while len(found)<len(value):
            start=len(found)
            end=min(start+192,len(value))
            while end<len(value) and value[end]&192==128:end-=1
            data=value[start:end]
            data.decode()
            folder=root/str(len(trace["stores"]))
            (folder/"windows").mkdir(parents=True)
            write(folder/"catalog.json",{"record":{"H":{"size":len(data),"version":ref["edition"],"sha":sha(data)}}})
            with (folder/"windows/record.H").open("xb") as f:f.write(data)
            reply=window(folder,folder,"H",trace)
            require(reply==["text",data.hex(),ref["edition"]],"LOWER_WINDOW")
            found.extend(bytes.fromhex(reply[1]))
            chunks.append([ref["begin"]+start,ref["begin"]+end,sha(data)])
        require(bytes(found)==value,"RANGE_MISMATCH")
        results.append(dict(**origin,state="RETURNED",text=found.decode(),chunks=chunks))
    write(root/"trace.json",trace)
    return dict(question=q["question"],ranges=results,bytes_used=used,root=str(root.resolve()))


def compare(q,result):
    supported={}
    for ref in result["ranges"]:
        if ref["state"]=="RETURNED" and ref["role"] in q["prior"]:
            supported.setdefault(ref["role"],[]).append(ref["text"]==q["prior"][ref["role"]])
    result["history"]={k:("UNRESOLVED" if k not in supported else "CONFLICT" if len(set(supported[k]))>1
                            else "EXACT" if supported[k][0] else "DIFFERS") for k in q["prior"]}
    return result


def historical_support(q):
    """R4 after retrieval. Interpretations refer to the inspected part, never to the ledger alone."""
    from .text_evidence import receive
    from .r4_range_audit import validate
    seen=receive(q["ticket"],"U7",validate)
    entries={r["id"]:r for r in seen["ranges"]}
    labels={}
    for v in q["interpretations"]:
        e=entries[v.get("range",v["id"])]
        ref=v["quote"]
        require(e["state"]=="RETURNED" and e["subject"]==q["scope"] and
                all(e[k]==ref[k] for k in ("source","edition")) and
                e["begin"]<=ref["begin"]<ref["end"]<=e["end"],"NO_HISTORICAL_WITNESS")
        require(v["relation"] in ("support","oppose","unknown") and v["reason"].strip(),"R4_ROLE")
        labels.setdefault(e["role"],set()).add(v["relation"])
    states={}
    for e in entries.values():
        roles=labels.get(e["role"],set())
        clash={"support","oppose"}<=roles
        states[e["role"]]="COMPETING" if clash else ("UNCONFIRMED" if not roles or "unknown" in roles else
                 "SUPPORTED" if "support" in roles else "OPPOSED")
    return dict(then=q["then"],current=q["now"],assessed_now=states,unexamined=sorted(set(entries)-
                {v.get("range",v["id"]) for v in q["interpretations"]}),basis=q["interpretations"],meaning="INTERPRETATION")
