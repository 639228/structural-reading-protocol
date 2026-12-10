"""Pinned ROW 11 source navigation and byte-level verification."""
import re
from .source_loader import NORM_HASHES, RULE_HASH, RULE_RANGE, rule_section, sha

NAMES = {
    "Trigger_Index_candidate_v0.2.txt": "6c20f6919f323bdf25f3aaf298a5fb62da93f94d4839aaedbba849ddf341614b",
    "Artifact_Retrieval_Index_candidate_v1.10.txt": "761bba15ebdc787c4bb12640ce56b5f164338e3c43bc03ffa783d1f688528f80",
    "Coverage_Map_candidate_v0.9.txt": "bd35974a35735b2f2fbc1b6e07235d0670f3595b092356b90dca22938d982d86",
    "Materialization_Source_Manifest_v0.9.txt": "8139b28e1392903a4f4c84be15d8380863be7d480b3000e6e8d29a17ec32de37",
}
FULL, INDEX, COVER, MANIFEST = NAMES
VERSION = "v8.3.21"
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
        entries = index.decode().splitlines()
        def entry(prefix):
            return next(e for e in entries if e.startswith(prefix))
        norm_entry = entry("NORM_SOURCE\t")
        rule = entry("COMMON_RULE\t0-19\t")
        entrance = entry("COMMON_ENTRANCE\t0-19\t")
        lookup = entry("ROW_OR_FIELD_LOOKUP\t")
        if "companion=COMMON_ENTRANCE 0-19" not in lookup or "source=NORM_SOURCE" not in rule:
            raise ValueError("index-chain")
        def coords(record):
            return tuple(map(int,re.search(r"line=(\d+)\.\.<(\d+)\s+byte=(\d+)\.\.<(\d+)",record).groups()))
        a,b,lo,hi = coords(entrance)
        lines = trigger.splitlines(True)
        common = trigger[lo:hi]
        if common != b"".join(lines[a-1:b-1]) or (a,b)!=(16,18):
            raise ValueError("entrance-range")
        pos = entries.index(entry("TRIGGER_ROW\t11\t"))
        row = entries[pos+1:pos+10]
        first,stop,start,end = coords(row[0])
        field = int(re.search(r"line=(\d+)",row[5]).group(1))
        next_field = int(re.search(r"line=(\d+)",row[6]).group(1))
        manifest_line = int(re.search(r"line=(\d+)",row[1]).group(1))
        payload = trigger[start:end]
        if (payload != b"".join(lines[first-1:stop-1]) or
                "ROW: 0-13 問い更新" != manifest.decode().splitlines()[manifest_line-1] or
                "TARGET: 0-13 問い更新" not in coverage.decode().splitlines()):
            raise ValueError("owner-binding")
        owner = {"full":trigger,"row11":payload,"field3":b"".join(lines[field-1:next_field-1])}[mode]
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
    section = rule_section(raw,norm,VERSION,coords(rule))
    if not norm_entry.endswith(digest) or not rule.endswith(section["sha256"]):
        raise ValueError("source-binding")
    return dict(section=section,mode=mode,owner=owner.decode(),common=common.decode(),
                route=[lookup,entrance,rule,norm_entry] if mode!="full" else ["Trigger L16–17",rule,norm_entry],
                assets=NAMES)


OWNER_HASH = dict(full=NAMES[FULL],row11="aae3a4404149deafb31f2e0d5770d46f7dec97eecd39a56797df48e0c43e43a9",
                  field3="49fb61807a7ead38425b6c5a7f574e6262aa3a0ab2c540be4ecf3f8f189d85fb")
COMMON_HASH = "23700a9aef89f6bcb08d0e5ee056e8b037eb8d1d2683bcff97d4d6c33f0b40b7"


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
    if (a,b)==(7709,7713): return "summary-only"
    if (a,b)==(3306,3327): return "end-plus-one"
    if (a,b)==(3306,3331): return "next-layer-included"
    if ((a,b+1,sec["byte_start"],sec["byte_end"])!=RULE_RANGE or len(content)!=1308
            or sha(content)!=RULE_HASH or sec["sha256"]!=RULE_HASH
            or content.splitlines()[0].decode()!=COMMON):
        return "body-range-or-digest"
    return None
