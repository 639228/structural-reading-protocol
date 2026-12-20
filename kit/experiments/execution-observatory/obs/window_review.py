"""Offline receipt inspector. Never asks a model to grade its own answer."""
from pathlib import Path
from .events import encoded, safe_evidence
from .material_contract import parse, require
from .material_audit import audit, checked_chain
from .source_loader import sha, ROOT


EXPECTED="7269ad9e74cb84bec3c49776ebbbed1b8015d3013483c048e52095e7502617ae"


def check_sources(pre, trigger, *, archived=False):
    """Verify bytes and coordinates independently of the proposal and the gate."""
    from .edition import PROTOCOL, TRIGGER, NAMES
    protocol=(ROOT/"runtime"/("構造的読解プロトコル v8.3.21.txt" if archived else PROTOCOL[0])).read_bytes()
    if not archived:require(sha(protocol)==PROTOCOL[1] and sha(trigger)==NAMES[TRIGGER],"ACTIVE_EDITION")
    refs=pre["refs"]
    require(sha(encoded(refs))==("a279e30a4fe03bbbfcc56c8112b1cce0a6e77fd96f19b7a39c9bdcb3398f8be1" if archived else "23c03483d676c9249988f4bd7c53db2690a4a3552d207bc521c5628ab22c7aad"),"REFERENCE_SET")
    pages={}
    for name,ref in refs.items():
        data=trigger if name.startswith("Row") else protocol
        pages[name]=data.splitlines(keepends=True)
        require(sha(data)==ref["source_sha256"] and
                sha(b"".join(pages[name][ref["line_start"]-1:ref["line_end"]]))==ref["sha256"],"RULE_SECTION")
    for row in pre["policy"].values():
        ref=refs[row["section"]]
        at=row["line"]
        require(row["confirmed"] is True and ref["line_start"]<=at<=ref["line_end"] and
                ref["source_sha256"]==row["source_sha256"] and row["quote"] and
                row["quote"].encode() in pages[row["section"]][at-1],"RULE_QUOTE")
    require(sha(encoded(pre["policy"]))==("d0aac0651e0542324f123c72e8eaf9bdcdf09738b6e3b09d9aad34f73ad38e49" if archived else "ecc88f72dcbbb369e3ee9e78909ef8bafe5fd197f090b2e6837c3f0cf45c8a44"),"POLICY_SET")


def assess(root):
    root=Path(root)
    def get(name):
        return parse((root/name).read_bytes())
    try:
        pre=get("pre.json")
        turns=[]
        live=[]
        for n in (1,2):
            folder=root/("turn"+str(n))
            req=(folder/"request.json").read_bytes()
            res=(folder/"response.json").read_bytes()
            receipt=get(folder/"receipt.json")
            require(sha(req)==receipt["request_sha"]==get(folder/"attempt.json")["request_sha"] and
                    sha(res)==receipt["response_sha"],"DELIVERY_HASH")
            require(len(req)<=20000 and get(folder/"attempt.json")["attempt"]==n,"ATTEMPT")
            if n==1:
                require(sha(req)=="02e589b0a41f5561468e3976e6826b3dd236d7f8aaded3121ee6740e241fd70d","FIRST_BODY")
            info=receipt["transport"]
            payload=parse(res)
            require(payload["model"]==receipt["model"] and payload.get("usage")==receipt["usage"],"MODEL_RECEIPT")
            require((info["kind"],info["network"]) in (("HTTP_RESPONSE",True),("MOCK",False)),"MODE")
            live.append(info["network"])
            choice=payload["choices"][0]
            require(choice["finish_reason"]=="stop","INCOMPLETE")
            turns.append((parse(req)["messages"],parse(choice["message"]["content"])))
        first,second=turns
        src=ROOT/"runtime"/"row11-v8.3.22"/"Trigger_Index_candidate_v0.4.txt"
        raw=src.read_bytes()
        check_sources(pre,raw)
        item=pre["candidate"]
        require(sha(raw)==item["source_sha256"]=="4f460fb4a58614c1c6eb45627250efadad10abce0328ee4c2891a2a533ef3d63"
                and raw[item["byte_start"]:item["byte_end"]].decode()==first[0][1]["content"]==item["text"]
                and item["fields"]==[1,2],"CANDIDATE_SUPPLY")
        require(len(first[0])==3 and len(second[0])==2,"MESSAGE_COUNT")
        msg=parse(first[0][-1]["content"])
        packet=get("handoff.json")
        require(packet==parse(second[0][-1]["content"]),"NOT_DELIVERED")
        state=get("state.json")
        require(len(set(live))==1 and state["live"] is live[0],"MODE_MIXED")
        require(state["previous"]==sha((root/"pre.json").read_bytes()),"PARENT")
        require(packet["receipt"]==sha(encoded(packet["evidence"]))==second[1]["receipt"]==state["receipt"],"ACK")
        questions=pre["jobs"]
        qdata=(Path(__file__).resolve().parents[1]/"nl_material/questions.json").read_bytes()
        require(sha(qdata)=="72f9ce681d1c177607308574f1588b7494a804367d252b0998cab29a01e8c4da","QUESTION_PIN")
        qdata=parse(qdata)
        require(msg["prior"]==qdata["history"] and msg["index"]==qdata["index"],"PRIOR_OR_INDEX")
        keys=[r["id"] for r in qdata["questions"]]
        require([r["id"] for r in questions]==keys and len(keys)==len(set(keys)),"J_SET")
        def index(rows):
            table={v["id"]:v for v in rows}
            require(len(table)==len(rows)==len(keys) and set(table)==set(keys),"J_COUNT")
            return table
        hypotheses=index(first[1]["items"])
        results=index(packet["evidence"])
        answers=index(second[1]["items"])
        links=index(state["links"])
        measured=False
        for job,spec in zip(questions,qdata["questions"]):
            key=job["id"]
            require(job==dict(**spec,history=qdata["history"],index=qdata["index"],access=msg["access"],text=msg["original"])
                    and dict(id=key,question=job["question"]) in msg["questions"],"J_CONTEXT")
            sub=root/key/"u2"
            events=checked_chain(sub,"events.jsonl")
            routes=checked_chain(sub,"audit_route.jsonl")
            def obj(kind):
                event=next(e for e in events if e["type"]==kind)
                return parse(safe_evidence(sub,event["evidence_refs"][0]).read_bytes())
            req=obj("REQUEST")
            require(req==get(sub.parent/"request.json") and req["gate"]["norm_refs"]==pre["refs"],"UNIT_REQUEST")
            require(req["job"]==job and req["observation"]==hypotheses[key] and
                    req["gate"]["policy_evidence"]==pre["policy"],"PROPOSAL_SUBSTITUTION")
            own=audit(sub,EXPECTED)
            e=results[key]
            saved=get(sub/"result.json")
            failure=next((r["reason"] for r in events if r["type"]=="FAILURE"),None)
            require(e["audit"]==own==saved["audit"] and own["verdict"]!="VIOLATION" and
                    saved["failure"]==failure and saved["decision"]==e["decision"],"OWNER")
            require(e["event_head"]==events[-1]["event_hash"]==links[key]["source"] and
                    e["route_head"]==(routes[-1]["event_hash"] if routes else None),"WRONG_CHAIN")
            require(e["id"]==key and e["question"]==job["question"] and e["before"]==job["history"] and
                    e["candidate"]==hypotheses[key] and e["decision"]==obj("DECISION_COMMITTED")["decision"],"RESULT_BINDING")
            ans=answers[key]
            require(links[key]["conclusion"]==ans and all(ans[x].strip() for x in ("judgment","revision","next")),"NO_REVIEW")
            if own["verdict"]!="PASS_LIMITED":
                require(e["pending"]==(failure or req["gate"]["reason_code"]) and "result" not in e and
                        "answer" not in e and ans["observations"]==[] and ans["evidence"]=="","FALSE_SUCCESS")
                expected="PENDING"
            elif e["decision"]=="NO_START":
                require(not routes and ans["judgment"]==ans["evidence"]==e["answer"]==obj("ANSWER")["answer"]
                        and not ans["observations"],"NO_START_DROPPED")
                expected="CONTINUED_WITHOUT_START"
            else:
                value=obj("RESULT_SAVED")
                require(e["result"]==value and routes[-1]["type"]=="DELIVERED" and
                        e["remaining"]==obj("STOP")["stop"],"INVALID_RESULT")
                for span in value["spans"]:
                    origin=Path(__file__).resolve().parents[1]/span["original"]
                    origin_bytes=origin.read_bytes()
                    require(sha(origin_bytes)==span["edition"] and
                            origin_bytes[slice(*span["origin_bytes"])].decode()==span["quote"],"ORIGINAL_COORDINATE")
                basis=value["spans"][1]["quote"].splitlines()
                require(any(line.strip()==ans["evidence"] and "192" in line for line in basis)
                        and encoded(ans["observations"])==encoded(value["observations"])
                        and all(str(n) in ans["judgment"] for n in (192,193)),"CITATION_OR_RESULT")
                measured=True
                expected="MEASUREMENT_AND_BASIS_CITED"
            require(links[key]["status"]==expected,"STATUS_MISMATCH")
        return dict(verdict="PASS_LIMITED",measured=measured,live=live[0],semantic_quality="NOT_EVALUATED",
                    scope="identity, bounded execution, delivery, receipt, citations and stored continuation only")
    except FileNotFoundError as exc:
        return dict(verdict="UNCONFIRMED",reason=Path(exc.filename).name)
    except (ValueError,IndexError,TypeError,KeyError,StopIteration,OSError,AttributeError) as exc:
        return dict(verdict="VIOLATION",reason=str(exc)[:140])



def review_replay(root):
    """No issuer invocation. Verify the original proposal, actual measurements and next body."""
    root=Path(root)
    def get(f):return parse((root/f).read_bytes())
    try:
        first=(root/"first.raw").read_bytes()
        require(sha(first)=="6d84a25eba36f7894adfe1da4b39434a51f44911dd293ef53487e8e7cc7e56ea","LIVE01")
        content=parse(first)["choices"][0]["message"]["content"]
        require(content.encode()==(root/"first.content").read_bytes(),"UNCHANGED")
        saved=parse(content)["items"]
        prior=get("pre.json")
        check_sources(prior,(ROOT/"runtime/row11-v8.3.21/Trigger_Index_candidate_v0.2.txt").read_bytes(),archived=True)
        packet=get("handoff.json")
        require(len(packet["evidence"])==len(saved)==len(prior["jobs"]),"COUNT")
        for o,j,e in zip(saved,prior["jobs"],packet["evidence"]):
            require(j["id"]==o["id"]==e["id"] and e["candidate"]==o and e["before"]==j["history"]
                    and e["question"]==j["question"],"CONTEXT")
            u=root/o["id"]/"u2"
            events=checked_chain(u,"events.jsonl")
            routes=checked_chain(u,"audit_route.jsonl")
            def obj(kind):
                event=next(x for x in events if x["type"]==kind)
                return parse(safe_evidence(u,event["evidence_refs"][0]).read_bytes())
            req=obj("REQUEST")
            require(req==get(u.parent/"request.json") and req["job"]==j and req["observation"]==o
                    and req["gate"]["norm_refs"]==prior["refs"] and req["gate"]["policy_evidence"]==prior["policy"],"PROPOSAL")
            result=audit(u,EXPECTED)
            require(result==get(u/"result.json")["audit"]==e["audit"] and result["verdict"]=="PASS_LIMITED","OWNER")
            require(e["event_head"]==events[-1]["event_hash"] and e["decision"]==obj("DECISION_COMMITTED")["decision"],"CHAIN")
            if j["task"]=="quote":
                require(not routes and e["decision"]=="NO_START" and e["answer"]==obj("ANSWER")["answer"]==o["quote"],"RECORD")
                continue
            require(e["decision"]=="LIMITED_PROBE" and routes[-1]["type"]=="DELIVERED" and
                    e["route_head"]==routes[-1]["event_hash"] and e["remaining"]==obj("STOP")["stop"] and
                    e["result"]==obj("RESULT_SAVED"),"MEASURED")
            for span in e["result"]["spans"]:
                data=(Path(__file__).resolve().parents[1]/span["original"]).read_bytes()
                require(sha(data)==span["edition"] and data[slice(*span["origin_bytes"])].decode()==span["quote"],"SOURCE")
        require(sha(encoded(packet["evidence"]))==packet["receipt"],"RECEIPT")
        nxt=get("planned_request.json")
        require(parse(nxt["messages"][-1]["content"])==packet and
                sha((root/"planned_request.json").read_bytes())==get("plan.json")["sha256"],"CONTINUATION")
        return dict(verdict="PASS_LIMITED",preserved=True,measured=True,delivered="offline_queue",llm_receipt=False,used=False)
    except (ValueError,KeyError,TypeError,StopIteration,IndexError,OSError) as err:
        return dict(verdict="VIOLATION",reason=str(err)[:100])
