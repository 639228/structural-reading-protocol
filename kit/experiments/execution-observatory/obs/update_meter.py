import sys
sys.dont_write_bytecode = True

import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obs.update_format import raw, fingerprint, validate_s1
from obs.update_supply import authority
from obs.update_worker import admission, compare, inspect_rule, execute, retrospect

def emit(data):
    sys.stderr.buffer.write(raw(data)+b"\n")
    sys.stderr.buffer.flush()
def send(data):
    sys.stdout.buffer.write(raw(data)+b"\n")
    sys.stdout.buffer.flush()
def receive():
    return json.loads(sys.stdin.buffer.readline())
def rpc(op,arg):
    send([op,arg])
    return receive()

WATCH={f.__code__:f.__name__ for f in (admission,compare,inspect_rule,retrospect)}
def compact(value):
    if isinstance(value,bytes): return {"bytes":len(value),"sha":fingerprint(value)}
    return {"sha":fingerprint(raw(value))}
def profile(frame,event,result):
    name=WATCH.get(frame.f_code)
    if name and event=="call":
        args={k:compact(frame.f_locals[k]) for k in frame.f_code.co_varnames[:frame.f_code.co_argcount]}
        emit(["call",name,args])
    elif name and event=="return":
        emit(["return",name,result])
def boundary(event,args):
    if event in ("open","os.system","subprocess.Popen","os.listdir","os.scandir","os.chdir") or event.startswith(("socket.","ctypes.","os.spawn","os.exec","os.startfile","winreg.","os.remove","os.mkdir","os.rename","os.link","os.symlink")):
        emit(["refused",event]);raise PermissionError(event)

def main():
    role=sys.argv[1]
    fixed=authority() if role=="worker" else None
    emit(["start",role,sys.flags.optimize,sys.flags.isolated,sys.dont_write_bytecode])
    sys.addaudithook(boundary)
    data=receive()
    if role=="recorder":
        sealed=validate_s1(data)
        send(["sealed",sealed])
    elif role=="worker":
        sys.setprofile(profile)
        result=execute(data["s1"],data["e"],rpc,fixed)
        sys.setprofile(None)
        send(["result",result])
    else: raise ValueError("role")
    emit(["end",role])
if __name__=="__main__": main()
