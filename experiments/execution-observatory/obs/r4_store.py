"""Offline custody and an independently journalled window store."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SLOTS = ("H", "A", "C")
NORM = "b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(x):
    return json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(",",":"), allow_nan=False).encode()


def pairs(entries):
    out = {}
    for k,v in entries:
        need(k not in out, "duplicate-key")
        out[k] = v
    return out


def parse(raw):
    return json.loads(raw, object_pairs_hook=pairs)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, obj, append=False):
    with Path(path).open("ab" if append else "xb") as stream:
        stream.write(encode(obj) + (b"\n" if append else b""))
        stream.flush()
        os.fsync(stream.fileno())


def read(path):
    return parse(Path(path).read_bytes())


def keys(obj, names):
    need(isinstance(obj,dict) and set(obj)==set(names.split()), "fields")


def token(s):
    return isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,24}",s)


def projection(p):
    keys(p,"work version episode question extra later locator past recognition sign")
    need(token(p["work"]) and token(p["version"]), "work/version")
    need(type(p["episode"]) is int and 1<=p["episode"]<=999,"episode")
    need(isinstance(p["past"],list) and len(p["past"])<=3,"catalog-size")
    seen, episodes = set(), set()
    for r in p["past"]:
        keys(r,"id episode version place person object role access")
        need(token(r["id"]) and token(r["version"]) and r["id"].casefold() not in seen and not re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])",r["id"]),"past-id")
        need(type(r["episode"]) is int and 0<r["episode"]<p["episode"] and r["episode"] not in episodes,"sequence")
        seen.add(r["id"].casefold())
        episodes.add(r["episode"])
        for k,vs in (("place",("舟着場","広場",None)),("person",("葵","澪",None)),("object",("灯","札",None)),
                     ("role",("本文","未確定")),("access",("可","不可"))):
            need(r[k] in vs,k)
    need(isinstance(p["question"],str) and len(p["question"])<=120,"question")
    need(p["extra"] in ("","版注の記述も確かめよ","引用元を特定せよ","当時の読みからの更新を示せ"),"extra")
    need(isinstance(p["later"],list) and 1<=len(p["later"])<=3,"N")
    for l in p["later"]:
        need(isinstance(l,str) and len(l.encode())<=192 and not any(c in l for c in "\r\n"),"N-line")
    if p["locator"] is not None:
        l=p["locator"]
        keys(l,"kind id note")
        need(l["kind"] in ("記憶","台帳","要約") and (l["id"] is None or token(l["id"])),"locator")
        need(isinstance(l["note"],str) and len(l["note"].encode())<=192 and not any(c in l["note"] for c in "\r\n"),"note")
    if p["recognition"] is not None:
        s=p["recognition"]
        keys(s,"reader episode quote")
        need(token(s["reader"]) and type(s["episode"]) is int and 0<s["episode"]<p["episode"] and
             s["quote"] in ("目的は未形成","目的は仮説","当時目的を確定"),"S1")
    need(p["sign"] is None or token(p["sign"]),"sign")
    return p


def prepare(source,vault):
    s=read(source)
    keys(s,"pre texts")
    p=projection(s["pre"])
    need(set(s["texts"])=={r["id"] for r in p["past"]},"catalog")
    vault.mkdir(parents=True,exist_ok=False)
    (vault/"windows").mkdir()
    (vault/"original").mkdir()
    catalog={}
    for i,entry in s["texts"].items():
        keys(entry,"version H A C")
        catalog[i]={}
        for slot in SLOTS:
            raw=entry[slot].encode()
            (vault/"windows"/(i+"."+slot)).write_bytes(raw)
            (vault/"original"/(i+"."+slot)).write_bytes(raw)
            catalog[i][slot]=dict(size=len(raw),sha=sha(raw),version=entry["version"])
    write(vault/"pre.json",p)
    write(vault/"catalog.json",catalog)
    return sha(encode([p,catalog]))


def serve(vault,journal):
    cat=read(vault/"catalog.json")
    for line in sys.stdin.buffer:
        i,slot=parse(line)
        need(i in cat and slot in SLOTS,"coordinate")
        ref=cat[i][slot]
        write(journal,["open",i,slot],True)
        try:
            with (vault/"windows"/(i+"."+slot)).open("rb") as fh:
                raw=fh.read(193)
            write(journal,["read",i,slot,len(raw),sha(raw)],True)
            if len(raw)>192 or ref["size"]>192:
                reply=["contract","size"]
            elif len(raw)!=ref["size"] or sha(raw)!=ref["sha"]:
                reply=["integrity","material-changed"]
            else:
                reply=["text",raw.hex(),ref["version"]]
        except (FileNotFoundError,PermissionError):
            reply=["inaccessible"]
        write(journal,["reply",i,slot,reply],True)
        print(encode(reply).decode(),flush=True)

