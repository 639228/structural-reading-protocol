"""Wire encoding and bounded, point-in-time physical admission for R13."""
import hashlib
import json
import re
from pathlib import Path

STATE = "何がまだ決まっていないか"
PROCESS = "この件は本文上どんな処理を必要とするか"
WAIT = "この場面の待ちに効くのは何か"
KNOWN = ("既知の事実を記述せよ", "既知の期待を記述せよ", "既知の原因を記述せよ")
SIDE = ("原因側の拘束も示せ", "予測可能性も示せ", "読者の願望も示せ")
LANES = ("発話", "状態", "手続", "徴候", "引用")
OPEN, BLANK, DEFER = "返答欄を設けた", "返答欄は白紙だった", "決定を次会に延ばした"
HOLD, BYPASS = "返答を待って採決を中断した", "返答欄を使わず採決を終えた"
BEAT, PROMISE = "前回の通り三拍鳴った", "署名済みの約束状を示した"
WRITE, SILENT = "答えを記入した", "返答しないと告げて審議を閉じた"
VOTES = ("提案を受け入れた", "提案を拒んだ", "提案を取り下げた")
ENDS = (WRITE, SILENT, *VOTES)
WORDS = (OPEN, BLANK, DEFER, HOLD, BYPASS, BEAT, PROMISE, *ENDS)
ASK = "AかBか"
PROPOSE = "案を採決にかけたい"
OTHERS = ("返してほしい", "異議を申し立てる", "和解したい")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf8")


def unique(pairs):
    result = dict(pairs)
    need(len(pairs) == len(result), "duplicate-key")
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def write(path, value):
    with Path(path).open("xb") as stream:
        stream.write(encode(value))


def load(path):
    return parse(Path(path).read_bytes())


def identifier(x):
    return isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9]{1,16}", x) is not None


def positions(values, t):
    return (isinstance(values, list) and all(type(n) is int and 1 <= n <= t for n in values)
            and len(values) == len(set(values)))


def decoded(packet):
    return bytes.fromhex(packet["raw"]).decode("utf8").removesuffix("\n").split("｜")


def admit(folder):
    folder = Path(folder)
    q, cat = load(folder/"request.json"), load(folder/"catalog.json")
    need(set(q) == set("contract version scene u t main side focus known note".split()), "request")
    need(q["contract"] == "R13_LOCAL_1" and all(identifier(q[k]) for k in ("version","scene","u")), "scope")
    t = q["t"]
    need(type(t) is int and 1 <= t <= 16, "time")
    need(q["main"] in (STATE, PROCESS, q["u"]+"は本文上どんな処理を必要とするか", WAIT, *KNOWN,
                       "全件が処理されたか"), "main")
    side = q["side"]
    need(isinstance(side,list) and len(side) <= 2 and len(side) == len(set(side))
         and all(s in SIDE for s in side), "side")
    need(isinstance(q["note"],str) and len(q["note"].encode()) <= 512, "note")
    need(isinstance(q["known"],list) and len(q["known"]) <= 4, "known")
    for k in q["known"]:
        need(set(k) == {"kind","source","u","t","quote"} and k["u"] == q["u"] and k["t"] == t
             and type(k["t"]) is int and k["kind"] in ("fact","prediction","cause","desire")
             and all(isinstance(k[f],str) and 0 < len(k[f]) <= 256 for f in ("source","quote")), "known-fact")
    need(set(cat) == {"rows","links","complete"} and type(cat["complete"]) is bool, "catalog")
    need(positions(q["focus"],t) and len(q["focus"]) <= 2 and positions(cat["links"],t), "positions")
    rows = cat["rows"]
    need(isinstance(rows,list) and len(rows) == t, "manifest-time")
    offset, packets = 0, {}
    for n,row in enumerate(rows,1):
        need(set(row) == {"n","offset","size","sha","u","lane"} and identifier(row["u"])
             and row["lane"] in LANES and all(type(row[k]) is int for k in ("n","offset","size"))
             and row["n"] == n and row["offset"] == offset and row["size"] > 0
             and re.fullmatch("[0-9a-f]{64}",row["sha"]), "coordinates")
        offset += row["size"]
        file = folder/"rows"/(str(n)+".bin")
        if not file.exists():
            continue
        raw = file.read_bytes()
        need(len(raw) == row["size"] and digest(raw) == row["sha"] and raw.endswith(b"\n")
             and raw.count(b"\n") == 1 and b"\r" not in raw, "line-bytes")
        pkt = dict(row,version=q["version"],scene=q["scene"],raw=raw.hex())
        cols = decoded(pkt)
        need(len(cols)==5 and cols[:3]==[str(n),q["scene"],row["u"]] and identifier(cols[3])
             and bool(cols[4]), "line-identity")
        actor, word = cols[3:]
        if actor == "Q":
            expected = "引用"
        elif actor != "N":
            expected = "発話"
        elif word in (BEAT,PROMISE):
            expected = "徴候"
        elif word in (HOLD,BYPASS):
            expected = "手続"
        else:
            expected = "状態"
        need(row["lane"] == expected, "physical-section")
        packets[n] = pkt
    need(offset <= 4096 and len({r["u"] for r in rows}) <= 2, "capacity")
    need(all(rows[n-1]["u"] == q["u"] for n in q["focus"]+cat["links"]), "foreign-reference")
    allowed = {str(n)+".bin" for n in range(1,t+1)}
    need(all(f.name in allowed for f in (folder/"rows").iterdir()), "future-file")
    return q, cat, packets
