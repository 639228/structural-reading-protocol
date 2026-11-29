import os,sys
from pathlib import Path
ROOT=os.environ["OBS_FORBIDDEN"].lower().replace(chr(92),"/").rstrip("/")
def denied(p):
    if not isinstance(p,(bytes,str,os.PathLike)): return False
    value=os.fsdecode(p).lower().replace(chr(92),"/").removeprefix("//?/")
    return value==ROOT or value.startswith(ROOT+"/")
def log(kind):
    with open(os.environ["OBS_GUARD_LOG"],"a",encoding="utf-8") as f: f.write(kind+"\n")
def audit(event,args):
    if event in ("socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"):
        log("network-blocked"); raise RuntimeError("NETWORK_DISABLED")
    if event in ("open","os.listdir","os.scandir") and args and denied(args[0]):
        log(event); raise FileNotFoundError("ORIGINAL_BLOCKED")
sys.addaudithook(audit)
for name in ("stat","lstat"):
    original=getattr(os,name)
    def wrapped(path,*a,_original=original,**kw):
        if denied(path):
            log("original-stat"); raise FileNotFoundError("ORIGINAL_BLOCKED")
        return _original(path,*a,**kw)
    setattr(os,name,wrapped)
ARMED=True
