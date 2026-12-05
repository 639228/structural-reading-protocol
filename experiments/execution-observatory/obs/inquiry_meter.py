"""Frozen interpreter and call sites. Structured stderr is separate from the RPC channel."""
import hashlib
import json
import marshal
import os
import platform
import sys
from pathlib import Path
from . import inquiry_worker as worker

HERE = Path(__file__).resolve().parent
SITES = (worker.form,worker.revise,worker.choose,worker.compare,worker.question)
def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def portable_code(code):
    # Nested generators carry their own absolute co_filename.
    constants=tuple(portable_code(v) if isinstance(v,type(code)) else v for v in code.co_consts)
    return code.replace(co_filename="inquiry_worker.py",co_consts=constants)

def identity():
    return {"python":sys.version,"machine":platform.machine(),"os":platform.system(),
            "exe":digest(Path(sys.executable).read_bytes()),
            "sources":{name:digest((HERE/name).read_bytes()) for name in
                       ("inquiry_worker.py","inquiry_meter.py")},
            "sites":{f.__name__:digest(marshal.dumps(portable_code(f.__code__)))
                     for f in SITES}}

def emit(*record):
    sys.stderr.write(json.dumps(record,ensure_ascii=True)+"\n")
    sys.stderr.flush()

def rpc(kind, data):
    print(json.dumps([kind,data],ensure_ascii=True),flush=True)
    return json.loads(input())

def main():
    model = identity()
    if model!=json.loads((HERE/"inquiry_model.json").read_bytes()):
        raise ValueError("instrumentation model mismatch")
    emit("begin",model)
    def io(event,args):
        if event in ("open","subprocess.Popen"):
            emit("io",event,str(args[0]))
    sys.addaudithook(io)
    def trace(frame,event,arg):
        if frame.f_code in sites:
            if event=="call":
                emit("call",frame.f_code.co_name,dict(frame.f_locals))
            elif event=="return":
                emit("return",frame.f_code.co_name,arg)
    sites = {f.__code__ for f in SITES}
    p,draw=rpc("pre",None)
    def register(name):
        if rpc("register",name)!="registered":
            raise RuntimeError("registration denied")
        emit("registration",name)
    sys.setprofile(trace)
    try:
        result=worker.decide(p,draw,register)
    finally:
        sys.setprofile(None)
    rpc("stop",result)
    emit("end")

if __name__=="__main__":
    main()
