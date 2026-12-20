import sys
sys.dont_write_bytecode = True

from pathlib import Path
from .update_format import fingerprint, check
import json

ANCHOR="b01de23c79b03d8abfa1822b7060e5cfdc95b304b9a474cdd6d38dfaa03c6d70"
ROOT=Path(__file__).with_name("update_rules")
def authority():
    b=(ROOT/"adopted.json").read_bytes()
    check(fingerprint(b)==ANCHOR,"external expectations")
    return json.loads(b)
def fetch(part):
    fixed=authority()
    packet=json.loads((ROOT/"packet.json").read_bytes())
    try:
        b=(ROOT/(part+".txt")).read_bytes()
        entry=packet["parts"][part]
    except (FileNotFoundError,KeyError):
        return {"error":"missing","part":part}
    return dict(part=part,data=b.hex(),entry=entry,edges=packet["edges"])
def verify(wire,expected):
    if wire.get("error"): return wire["error"]
    r=expected["parts"][wire["part"]]
    x=wire["entry"]
    if x["asset"]!=r["asset"]: return "wrong_version"
    if x["range"]!=r["bytes_0based_half_open"] or wire["edges"]!=expected["edges"]: return "wrong_structure"
    b=bytes.fromhex(wire["data"])
    if len(b)!=r["size"] or fingerprint(b)!=r["sha256"] or x["size"]!=len(b) or x["sha256"]!=fingerprint(b): return "fingerprint"
    return "received"
