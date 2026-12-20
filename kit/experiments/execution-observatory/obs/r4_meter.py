"""Pinned Windows interpreter, actual instance provenance, and comparison trace."""
import itertools
import marshal
import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from . import r4_worker as reader
from .r4_store import NORM, encode, need, parse, read, sha, write

BASE=Path(__file__).resolve().parent


@dataclass(frozen=True,eq=False)
class Packet:
    raw: bytes


def identity():
    return dict(system=platform.system(),python=sys.version,cache=sys.implementation.cache_tag,
                machine=platform.machine(),executable=sha(Path(sys.executable).read_bytes()),
                code=sha(marshal.dumps(reader.observe.__code__.replace(co_filename="r4_worker.py"))),
                files={n:sha((BASE/n).read_bytes()) for n in
                       ("r4_worker.py","r4_store.py","r4_meter.py","r4_start.py","r4_audit.py")})


def tracer(oncall,emit,transactions=False):
    def watch(frame,event,arg):
        if transactions and event=="call" and frame.f_code is rpc.__code__:
            msg=frame.f_locals["msg"]
            emit(["rpc", *msg[:1]] if msg[0]=="stop" else ["rpc",*msg])
        if event=="call" and frame.f_code is reader.observe.__code__:
            oncall(frame.f_locals)
            return local
    def local(frame,event,arg):
        if event=="line":
            emit(["line",frame.f_lineno])
        elif event=="exception":
            emit(["exception",arg[0].__name__])
        elif event=="return":
            emit(["return",arg])
        return local
    return watch


def build(path):
    need(os.name=="nt","Windows model only")
    paths={}
    samples={"H":["……。","?","広場で、葵は灯に手を伸ばした。","舟着場で、その人は灯に手を伸ばした。",
                  "舟着場で、葵は灯に手を伸ばした。","舟着場で、澪は灯に手を伸ばした。"],
             "A":["……。","?","葵は灯を残した。","葵は灯を残さなかった。","澪は灯を残した。"],
             "C":["……。","?"]+["それは"+b+"のため"+v+"。" for b,v in itertools.product(("帰る人","番人"),("だった","ではなかった"))]}
    for slot,lines in samples.items():
        for line in lines:
            trace=[]
            sys.settrace(tracer(lambda args:None,trace.append))
            try:
                answer=reader.observe(Packet(line.encode()),slot,["舟着場","葵","灯","帰る人"])
            except reader.Contract:
                answer="contract"
            finally:
                sys.settrace(None)
            group=paths.setdefault(slot+"/"+answer,[])
            if trace not in group:
                group.append(trace)
    write(path,dict(runtime=identity(),paths=paths))


def rpc(*msg):
    print(encode(msg).decode(),flush=True)
    reply=parse(sys.stdin.buffer.readline())
    need(reply[0]=="ok","broker denied")
    return reply[1]


class Interface:
    def __init__(self,pre):
        self.issued={}
        self.seq=0
        self.versions={r["id"]:r["version"] for r in pre["past"]}
        self.proxy=None
        if pre["locator"]:
            self.proxy=self.issue(pre["locator"]["note"].encode(),["locator",pre["locator"]["kind"]])

    def issue(self,raw,origin):
        packet=Packet(raw)
        self.issued[packet]=origin
        return packet

    def register(self,phase,i):
        proc=rpc("register",phase,i)
        need(proc["source"]==NORM and "過去本文そのものへ戻ったか。" in proc["body"],"procedure")

    def get(self,i,slot):
        reply=rpc("get",i,slot)
        self.seq+=1
        if reply[0]=="inaccessible":
            raise OSError("inaccessible")
        if reply[0]=="contract":
            raise reader.Contract(reply[1])
        if reply[0]=="integrity":
            raise RuntimeError(reply[1])
        if reply[2]!=self.versions[i]:
            raise reader.Contract("version")
        return self.issue(bytes.fromhex(reply[1]),["window",self.seq,i,slot])


def launch(interface=Interface):
    model=read(BASE/"r4_model.json")
    need(model["runtime"]==identity(),"model mismatch")
    def emit(x):
        sys.stderr.buffer.write(encode(x)+b"\n")
        sys.stderr.buffer.flush()
    emit(["start",sha(encode(model))])
    pre,prior=rpc("pre")
    io=interface(pre)
    def called(args):
        packet=args["packet"]
        emit(["call",args["slot"],args["binding"],packet.raw.hex(),io.issued.get(packet,["unissued"])])
    sys.settrace(tracer(called,emit,transactions=True))
    try:
        try:
            result=reader.run(pre,prior,io)
        except reader.Contract as exc:
            result={"reason":"contract:"+str(exc),"contribution":"outside-contract"}
        rpc("stop",result)
    finally:
        sys.settrace(None)
    emit(["end"])

