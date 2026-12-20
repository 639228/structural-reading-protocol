import sys
sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from obs.source_loader import SourceLoader
from wire import decode, digest, pack


def supply(root):
    table = decode((HERE / "rule_parts.json").read_bytes())
    if digest((HERE / "rule_parts.json").read_bytes())!="52c3f2d00096b547b9f1a0c0c7d24569d97387a6f8108155fc28c96fbbd10761":
        raise ValueError("edition table digest")
    root = Path(root).resolve()
    parents = table["parents"]
    expected = {key: (parents[name]["name"], parents[name]["sha256"])
                for key, name in (("protocol","v22"),("trigger","trigger_v04"))}
    loader = SourceLoader(root / "runtime", expected)
    if not loader.verified:
        raise ValueError("fixed parent sources unavailable")
    loader.extract("0-19", version="v8.3.22")
    raw = {"v22": loader.data["protocol"], "trigger_v04": loader.data["trigger"]}
    packets = []
    for name in table["live"]+["0-13"]:
        r = table["parts"][name]
        parent = r["asset"]
        lo, hi = r["bytes_0based_halfopen"]
        data = raw[parent][lo:hi]
        lines=r["lines_1based_halfopen"]
        physical=raw[parent].split(b"\n")
        interval=b"\n".join(physical[lines[0]-1:lines[1]-1])+b"\n"
        if data!=(interval[:-1] if name=="payload38" else interval):
            raise ValueError("physical LF range")
        if digest(data) != r["sha256"] or len(data) != r["size"]:
            raise ValueError("fixed section: " + name)
        packets.append(dict(name=name, edition="v8.3.22" if parent=="v22" else "v0.4",
                            parent=parents[parent]["sha256"], interval=[lo,hi],
                            origin=r.get("origin"), data=pack(data)))
    return packets
