"""Independent R13 reconstruction of response obligations, not event frequency."""
from .r13_data import need,encode,digest
from .r13_oracle import Oracle

class TextOracle(Oracle):
    def reconstruct(self,q):
        rows=sorted([x for x in q["interpretations"] if x["subject"]==q["scope"]
                     and x["recipient"]==q["recipient"]],key=lambda x:x["at"])
        if q.get("response_frame"):
            need(rows and len(rows)==len(q["interpretations"]) and type(q["at"])==int,"RESPONSE_DOMAIN")
            origins={r["id"]:r["at"] for r in rows if r["role"]=="demand"}
            for r in rows:
                need(type(r["at"])==int and all(isinstance(r[k],str) and r[k].strip()
                    for k in ("target","response","remaining","note") if k in r),"RESPONSE_DATA")
                role=r["role"]
                if role=="demand":need({"target","response"}<=r.keys(),"RESPONSE_OBJECT")
                if role=="partial":need("remaining" in r,"RESPONSE_OPEN")
                if role=="undecided":need("note" in r,"RESPONSE_LIMIT")
                if r["parent"] is None:need(role in ("demand","pending","undecided","expect"),"NO_DEMAND")
                else:need(role in ("partial","undecided","answer","defer","withdraw","end") and
                          r["parent"] in origins and origins[r["parent"]]<r["at"],"RESPONSE_HISTORY")
        states={}
        links=set()
        for i,start in enumerate(rows):
            if start["role"]=="undecided" and start["parent"] is None:
                states[start["id"]]="UNDECIDED"
            if start["role"]=="pending":
                need(not any(x.get("parent")==start["id"] for x in rows),"NOT_A_DEMAND")
                states[start["id"]]="PENDING_ONLY"
                continue
            if start["role"]!="demand":continue
            self.call("origin",start["id"])
            later=[r for r in rows[i+1:] if r["role"] not in ("demand","expect","pending") and r["parent"]==start["id"]]
            links.update(x["id"] for x in later)
            times=[start["at"]]+[a["at"] for a in later]
            if not later:value="OPEN"
            elif len(times)!=len(set(times)) or any(a["role"] not in ("defer","partial","undecided") for a in later[:-1]):value="CONFLICT"
            else:value=dict(partial="PARTIAL",undecided="UNDECIDED",defer="DEFERRED",answer="FULFILLED",end="CLOSED_WITHOUT_ANSWER",withdraw="WITHDRAWN")[later[-1]["role"]]
            states[start["id"]]=value
        return dict(**({"record":rows} if q.get("response_frame") else {}),states=states,predictions=[x["id"]for x in rows if x["role"]=="expect"],
                    links=[r["id"] for r in rows if r["id"] in links])


def inspect(q,r):
    expected=TextOracle({"lines":{}}).reconstruct(q)
    header={k:q[k]for k in ("scope","at","recipient")}
    if q.get("response_frame"):
        from .text_evidence import checked
        checked(q)
        header["response_frame"]=1
        need(encode(expected)==encode(r["product"]),"RESPONSE_RECORD")
    need(all(x["at"]<=q["at"]for x in q["interpretations"]) and r["source"]==digest(encode(q["interpretations"])),"HISTORY")
    need(r["product"]==expected and r["wire"]==[["pre",None],["registered",digest(encode(header))],
                                             ["finish",expected]],"OBLIGATION")
