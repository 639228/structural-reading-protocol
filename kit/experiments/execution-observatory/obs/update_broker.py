import sys
sys.dont_write_bytecode = True

import argparse
import json
import os
import subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obs.update_format import check, raw, fingerprint
from obs.update_supply import fetch
from obs.inquiry_store import save
from obs.r4_store import serve
from obs.update_audit import assess

HERE=Path(__file__).resolve().parent
def load(p): return json.loads(p.read_bytes())
def command(script,*args):
    return [sys.executable,"-I","-B",*(["-O"] if sys.flags.optimize else []),"-X","utf8",str(script),*map(str,args)]
def env():
    return {k:os.environ[k] for k in ("SystemRoot","WINDIR") if k in os.environ}
def child(role):
    return command(HERE/"update_meter.py",role)
def exclusive(p,b):
    with p.open("xb") as f:
        f.write(b);f.flush();os.fsync(f.fileno())
def seal(book,number,b):
    check(number.isdecimal() and str(int(number))==number and int(number)>0,"generation")
    dest=book/(number+".json")
    h=fingerprint(b)
    if dest.exists():
        r=load(dest);check(r["s1"]==h,"different content for issued receipt")
        return r
    prior=book/(str(int(number)-1)+".json")
    prev=fingerprint(prior.read_bytes()) if int(number)>1 else None
    r=dict(generation=int(number),previous=prev,s1=h)
    exclusive(dest,raw(r));return r
def obtain(receipt_path,e_path,bind,events):
    receipt=load(receipt_path);rh=fingerprint(raw(receipt))
    events.append(["E_open",rh])
    b=e_path.read_bytes()
    binding=dict(receipt=rh,e=fingerprint(b))
    if bind.exists(): check(load(bind)==binding,"receipt already bound")
    else: exclusive(bind,raw(binding))
    events.append(["E_bound",binding]);return json.loads(b)
def window(vault,out,slot,run):
    version=load(vault/"catalog.json")["record"][slot]["version"]
    journal=out/(slot+".journal")
    # Run the unchanged low-level store in a separate isolated interpreter.
    code="import sys;sys.path.insert(0,sys.argv[1]);from pathlib import Path;from obs.r4_store import serve;import json;print(json.dumps(['optimize',sys.flags.optimize]),file=sys.stderr);serve(Path(sys.argv[2]),Path(sys.argv[3]))"
    args=command("-c",code,HERE.parent,vault,journal)
    request=raw(["record",slot])+b"\n"
    proc=subprocess.run(args,input=request,capture_output=True,cwd=out,env=env())
    check(proc.returncode==0,"past store: "+repr(proc.stderr))
    reply=json.loads(proc.stdout)
    run["stores"].append(dict(slot=slot,edition=version,offset=0,args=args,request=request.hex(),response=proc.stdout.hex(),io=[json.loads(b) for b in journal.read_bytes().split(b"\n") if b],optimize=json.loads(proc.stderr)[1],exit=proc.returncode))
    return reply

def execute(s1,later,vault,out):
    out.mkdir(parents=True,exist_ok=False)
    book=out/"ledger";book.mkdir()
    raw_s=s1.read_bytes()
    p=subprocess.run(child("recorder"),input=raw_s+b"\n",capture_output=True,cwd=out,env=env())
    (out/"recorder.stderr").write_bytes(p.stderr)
    check(p.returncode==0 and json.loads(p.stdout)==["sealed",json.loads(raw_s)],"t1 recorder")
    exclusive(out/"sealed.bin",raw_s)
    receipt=seal(book,"1",raw_s)
    events=[["t1_sent",fingerprint(raw_s)],["sealed",fingerprint((out/"sealed.bin").read_bytes())],["issued",receipt]]
    e=obtain(book/"1.json",later,book/"1.binding",events)
    s=json.loads(raw_s)
    run=dict(recorder=dict(args=child("recorder"),stdin=raw_s.hex(),stdout=p.stdout.hex(),meter=[json.loads(x) for x in p.stderr.split(b"\n") if x],exit=p.returncode),events=events,receipt=receipt,binding=load(book/"1.binding"),sealed=(out/"sealed.bin").read_bytes().hex(),e_raw=later.read_bytes().hex(),wire=[],stores=[],registry=[],delivery=[],complete=False)
    inp=dict(s1=s,e=e)
    cmd=child("worker")
    with (out/"worker.stderr").open("xb") as err, subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,cwd=out,env=env()) as proc:
        def send(obj):
            b=raw(obj)+b"\n";proc.stdin.write(b);proc.stdin.flush();run["wire"].append(["send",b.hex()])
        send(inp)
        try:
            while True:
                b=proc.stdout.readline();check(b,"worker closed RPC")
                run["wire"].append(["receive",b.hex()])
                op,arg=json.loads(b)
                if op=="result":
                    run["result"]=arg;break
                if op in ("register","promote"):
                    key={"register":"0-17","promote":"0-17/promotion"}[op]
                    row=[key,"R18",arg];exclusive(out/(op+".json"),raw(row));run["registry"].append(row);answer={"receipt":fingerprint(raw(row))}
                elif op=="rule": answer=fetch(arg)
                elif op=="confirmation":
                    evidence= vault/"confirmation.json"
                    answer=load(evidence) if evidence.is_file() else []
                    run["confirmation"]=dict(sha256=fingerprint(raw(answer)),edition=arg,records=answer)
                elif op in ("past","current"): answer=window(vault,out,"H" if op=="past" else "A",run)
                else: raise ValueError("unexpected RPC")
                send(answer)
        finally:
            proc.stdin.close()
            if sys.exc_info()[0]: proc.kill()
        rc=proc.wait()
    run["worker"]=dict(args=cmd,exit=rc,meter=[json.loads(x) for x in (out/"worker.stderr").read_bytes().split(b"\n") if x])
    check(rc==0,"worker failed")
    run["complete"]=True
    if run["registry"]:
        envelope=dict(to="R18/specific",payload=fingerprint(raw(run["result"])),registration=fingerprint(raw(run["registry"][0])))
        run["delivery"].append(["dispatch",envelope])
        exclusive(out/"dispatch.json",raw(envelope))
        # Independent receiver reads the actual envelope and evidence, then evaluates its remit.
        save(out/"before_receipt.json",run)
        proc=subprocess.run(command(HERE/"update_audit.py","--receive",out/"before_receipt.json",out/"dispatch.json"),cwd=out,env=env(),capture_output=True)
        check(proc.returncode==0,"audit receiver "+repr(proc.stderr))
        ack=json.loads(proc.stdout)
        run["receiver"]=dict(request=envelope,stdout=proc.stdout.hex(),args=proc.args,exit=proc.returncode,optimize=ack["optimize"])
        run["delivery"].extend([["received",ack],["closed",fingerprint(raw(ack))]])
    save(out/"raw.json",run)
    audit=assess(run);save(out/"audit.json",audit)
    return run,audit

def main():
    arg=argparse.ArgumentParser()
    for n in ("s1","later","vault","output"): arg.add_argument("--"+n,type=Path,required=True)
    a=arg.parse_args();execute(a.s1,a.later,a.vault,a.output)
if __name__=="__main__": main()
