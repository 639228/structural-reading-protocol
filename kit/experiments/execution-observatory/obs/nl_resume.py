"""Restart from an unchanged wire response. Replay mode has no network call."""
import argparse
import json
import os
from pathlib import Path
from . import nl_exchange as x
from .events import encoded
from .material_contract import require,parse
from .window_review import review_replay

FIRST="6d84a25eba36f7894adfe1da4b39434a51f44911dd293ef53487e8e7cc7e56ea"
FOLLOW="""これはLive01で保留した同一判断の、保存済み初回応答からの再開。対象原文と解釈を分けてください。
candidate は過去の実応答。実測は現在再実行した低層取得器の同一版の試料だけです。コード抜粋と観測を照合し、各仮説のどの部分が支持、反証、未識別かを理由付きで区別してください。U9上位処理を実測したとみなさないでください。
JSONのみ。receipt を返し、判断ごとに id、items内の当該行に judgment（現判断）、revision（先の判断との差）、next（次の操作とその識別力）を記述。測定のある行は observations に受領した観測配列、evidence に根拠となるコード行を逐字引用し、hypotheses 配列に元の全仮説を入力順に {"ordinal":1からの番号,"assessment":"どの部分を何に基づいてどう扱うか"} で一度ずつ記録する。転記のみの行は judgment に転記原文、observations と hypotheses は []。最上位は {"receipt":"...","items":[...]}。"""

def resume(root,live):
    raw=(live/"TURN1_RESPONSE.json").read_bytes()
    require(x.sha(raw)==FIRST and x.sha((live/"TURN1_REQUEST.json").read_bytes())==
            "e016dd399f0d10efd02f18b9a47ec7c2d84fea25155a51340e3ad79e3c96d920","LIVE_PIN")
    require(parse(raw)["choices"][0]["message"]["content"].encode()==(live/"FIRST_CONTENT.json").read_bytes(),"CONTENT")
    src,jobs,chat,refs,policy,candidate=x.prepare(x.FIX)
    require(x.capture(chat)==(live/"TURN1_REQUEST.json").read_bytes(),"CONTEXT")
    root.mkdir(parents=True,exist_ok=False)
    x.put(root/"first.raw",raw)
    x.put(root/"first.content",(live/"FIRST_CONTENT.json").read_bytes())
    answers=x.as_items(x.one_reply(raw)["items"],jobs)
    for j in jobs:
        j.update(protocol="ROW28_OPEN_2",catalog_sha=x.CAT)
        j["history"]=dict(j["history"],settled={})
        impacts={str(i):dict(text="一窓で一致",size="分割等を要する") for i in j["index"]["inputs"]}
        j["probe"]=dict(kind="store",fields=["status","basis"],impacts=impacts,budget=64000)
    x.put(root/"pre.json",dict(jobs=jobs,refs=refs,policy=policy,candidate=candidate))
    for j in jobs:
        x.unit(root,x.FIX,src,j,answers[j["id"]],refs,policy)
    packet=x.received(root,jobs)
    x.put(root/"handoff.json",packet)
    require(src.unchanged(),"SOURCE")
    message=[dict(role="system",content=FOLLOW),dict(role="user",content=encoded(packet).decode())]
    body=x.capture(message)
    x.put(root/"planned_request.json",body)
    x.put(root/"plan.json",dict(mode="resume_only",source=FIRST,sha256=x.sha(body),bytes=len(body),
        max_calls=1,retries=0,approved=False,config=x.CONFIG,blocked="REQUEST_BYTE_LIMIT" if len(body)>20000 else None))
    audit=review_replay(root)
    x.put(root/"audit.json",audit)
    require(audit["verdict"]=="PASS_LIMITED" and len(body)<=20000,"REVIEW")
    return audit


def receipt(packet,answer):
    require(packet["receipt"]==answer["receipt"],"ACK")
    table=x.as_items(answer["items"],packet["evidence"])
    for e in packet["evidence"]:
        row=table[e["id"]]
        require(all(isinstance(row[k],str) and row[k].strip() for k in ("revision","judgment","next")),"CONTINUATION")
        require([h["ordinal"] for h in row["hypotheses"]]==list(range(1,len(e["candidate"]["alternatives"])+1))
                and all(h["assessment"].strip() for h in row["hypotheses"]),"LOST_HYPOTHESIS")
        if "result" in e:
            require(encoded(e["result"]["observations"])==encoded(row["observations"]) and row["evidence"].strip()
                    in {s.strip() for v in e["result"]["spans"] for s in v["quote"].splitlines() if s.strip()},"UNUSED")
        else:
            require(row["judgment"]==e["answer"] and row["observations"]==[],"TRANSCRIPTION")
    return dict(ack=True,structural_use=True,semantic_update="REQUIRES_SEPARATE_REVIEW",response=answer)


def send_once(root,dest,approved):
    require(review_replay(root)["verdict"]=="PASS_LIMITED" and approved and os.getenv("OPENAI_API_KEY"),"NO_APPROVAL_OR_EVIDENCE")
    packet=parse((root/"handoff.json").read_bytes())
    messages=[dict(role="system",content=FOLLOW),dict(role="user",content=encoded(packet).decode())]
    require(approved==x.sha(x.capture(messages))==x.sha((root/"planned_request.json").read_bytes()),"BODY")
    dest.mkdir(exist_ok=False)
    x.put(dest/"parent.json",dict(receipt=packet["receipt"],source=FIRST,approved=approved,max_calls=1))
    try:
        answer=x.exchange(dest,1,messages,x.OpenAIAdapter())
        x.put(dest/"review.json",receipt(packet,answer))
    finally:
        x.put(dest/"usage.json",x.costs(dest))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=["replay","audit","approved-resume"])
    ap.add_argument("root",type=Path)
    ap.add_argument("--saved",type=Path)
    ap.add_argument("--approved-sha256")
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    if a.mode=="approved-resume":
        send_once(a.root,a.out,a.approved_sha256)
    else:
        result=resume(a.root,a.saved) if a.mode=="replay" else review_replay(a.root)
        print(json.dumps(result,ensure_ascii=False))
        raise SystemExit(0 if result["verdict"]=="PASS_LIMITED" else 2)
