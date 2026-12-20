"""Pinned ROW 11 source navigation and byte-level verification."""
import re
from .source_loader import NORM_HASHES, RULE_HASH, RULE_RANGE, rule_section, sha

import json
from .edition import NAMES, VERSION
FULL, INDEX, COVER, MANIFEST = NAMES
COMMON = "0-19　関係的成立と射程"


def fetch(norm, directory, mode):
    try:
        assets = {}
        for name, digest in NAMES.items():
            data = (directory/name).read_bytes()
            if sha(data) != digest:
                return {"fault": "old-trigger" if name == FULL and sha(data) ==
                        "78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146" else "candidate-digest"}
            assets[name] = data
        trigger, index, coverage, manifest = (assets[k] for k in NAMES)
        idx,cov,meta=map(json.loads,(index,coverage,manifest))
        rec=idx["rows"]["11"]
        body=idx["rule019"]
        if not (meta["version"]==VERSION and meta["norm"]==idx["protocol"]==cov["protocol"]==NORM_HASHES[VERSION]
                and idx["trigger"]==cov["trigger"]==meta["trigger"]==sha(trigger)
                and meta["ari"]==sha(index) and meta["coverage"]==sha(coverage)
                and rec["owner"]=="0-13" and rec["common"]=="0-19"
                and 11 in cov["mapping"]["0-13"]["direct"]):
            raise ValueError("owner-binding")
        lines=trigger.splitlines(True)
        def segment(v):
            a,b=v["lines"]
            part=trigger[slice(*v["bytes"])]
            if part!=b"".join(lines[a-1:b-1]) or sha(part)!=v["sha256"]:
                raise ValueError("index-range")
            return part
        common=segment(idx["entrance"])
        owner={"full":trigger,"row11":segment(rec),"field3":segment(rec["fields"][2])}[mode]
        lookup="ROW_OR_FIELD_LOOKUP\t11\t"+mode+"\t"+sha(index)
        entrance="COMMON_ENTRANCE\t0-19\t"+sha(common)
        rule="COMMON_RULE\t0-19\t"+body["sha256"]
        norm_entry="NORM_SOURCE\t"+VERSION+"\t"+idx["protocol"]
    except OSError:
        return {"fault":"candidate-unavailable"}
    try:
        raw = norm.read_bytes()
    except OSError:
        return {"fault":"norm-unavailable"}
    digest = sha(raw)
    if digest != NORM_HASHES[VERSION]:
        old = next((v for v,h in NORM_HASHES.items() if h==digest),None)
        fragments={
            "c107e32234c02dec814f53c8f7a36d93657f83b5c5d243add7f20d6362b68a06":"summary-only",
            "4b33bab90bdf0eca88411b395a1a5af7fe5df9c86493c3270ac49445c8fcb81a":"end-plus-one",
            "b963cb60d6d7fb4702ea392b00d92b0977e60becc567b84f9eddd3095c9c99a2":"next-layer-included",
        }
        return {"fault":"wrong-"+old if old else fragments.get(digest,"norm-digest"),"observed_sha256":digest}
    section = rule_section(raw,norm,VERSION,tuple(body["lines"]+body["bytes"]))
    if not norm_entry.endswith(digest) or not rule.endswith(section["sha256"]):
        raise ValueError("source-binding")
    return dict(section=section,mode=mode,owner=owner.decode(),common=common.decode(),
                route=[lookup,entrance,rule,norm_entry] if mode!="full" else ["Trigger L16–17",rule,norm_entry],
                assets=NAMES)


OWNER_HASH = dict(full=NAMES[FULL],row11="aae3a4404149deafb31f2e0d5770d46f7dec97eecd39a56797df48e0c43e43a9",
                  field3="49fb61807a7ead38425b6c5a7f574e6262aa3a0ab2c540be4ecf3f8f189d85fb")
COMMON_HASH = "358ede89ec57c0b9dc1f5750ececc8732b0a134419190ce93b6bab252dc3de7a"


def inspect(packet):
    if not isinstance(packet,dict) or not packet:
        return "empty-delivery"
    if "fault" in packet:
        return packet["fault"]
    sec = packet.get("section",{})
    content = sec.get("text","").encode()
    if not packet.get("common") or COMMON not in packet["common"]:
        return "entrance-missing"
    if sha(packet["common"].encode())!=COMMON_HASH: return "entrance-digest"
    mode=packet.get("mode")
    if mode not in OWNER_HASH or sha(packet.get("owner","").encode())!=OWNER_HASH[mode]:
        return "owner-entrance"
    if packet.get("assets")!=NAMES: return "candidate-navigation"
    if mode=="full":
        if sha(packet["owner"].encode())!=NAMES[FULL] or packet["common"] not in packet["owner"]:
            return "full-entrance"
    elif packet["mode"] in ("row11","field3"):
        if not packet["owner"].startswith("===== ROW 11 |" if packet["mode"]=="row11" else "3. 識別対象"):
            return "owner-entrance"
    if sec.get("version")!=VERSION or sec.get("source_sha256")!=NORM_HASHES[VERSION]:
        return "source-version"
    if not all(type(sec.get(k)) is int for k in ("line_start","line_end","byte_start","byte_end")):
        return "body-range-or-digest"
    a,b=sec["line_start"],sec["line_end"]
    if (a,b)==(7705,7709): return "summary-only"
    if (a,b)==(3306,3327): return "end-plus-one"
    if (a,b)==(3306,3331): return "next-layer-included"
    if ((a,b+1,sec["byte_start"],sec["byte_end"])!=RULE_RANGE or len(content)!=1308
            or sha(content)!=RULE_HASH or sec["sha256"]!=RULE_HASH
            or content.splitlines()[0].decode()!=COMMON):
        return "body-range-or-digest"
    return None
