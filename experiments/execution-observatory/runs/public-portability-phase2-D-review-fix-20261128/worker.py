"""Trusted strict consumer in the isolated workspace. All subprocesses join before return."""
from pathlib import Path
import json, os, subprocess, sys, time
from strict_c import transfer,load,save,copy,sha,snapshot
T=Path(sys.argv[1]);mode=sys.argv[2];repo=Path(sys.argv[3]);base=T/mode;code=repo/"experiments/execution-observatory"
meta=load(T/"driver-meta.json");custody=load(T/"custody.json")
logs=base/"logs";logs.mkdir()
guard=base/"guard";issuer_handles=[]
env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ("API_KEY","TOKEN","SECRET","PASSWORD","PYTHONHOME","PYTHONPATH","CREDENTIAL"))}
env.update(OBS_FORBIDDEN=meta["forbidden"],PYTHONIOENCODING="utf8",PYTHONDONTWRITEBYTECODE="1",PYTHONPATH=str(guard),
           OBS_GUARD_LOG=str(base/"access.log"),GIT_TRACE2_EVENT=(base/"git.trace").as_posix())
def process(label,args,en):
    with (logs/(label+".out")).open("xb") as stdout,(logs/(label+".err")).open("xb") as stderr:
        proc=subprocess.Popen([sys.executable,"-B",*map(str,args)],cwd=code,env=en,stdout=stdout,stderr=stderr)
        status=proc.wait()
        if label=="issuer":issuer_handles.append(proc)
    save(logs/(label+".json"),dict(argv=list(map(str,args)),pid=proc.pid,returncode=status,finished_ns=time.time_ns()))
    if status:raise RuntimeError(label+" failed: "+str(status))
    return proc.pid
measured=base/"producer/o";measured.parent.mkdir()
receipt=base/"custodian/receipt.json";receipt.parent.mkdir()
used={n:sha((repo/n).read_bytes()) for n in meta["names"]};save(logs/"used.json",used)
pid=process("issuer",["-c","import sys,sitecustomize;assert sitecustomize.ARMED;import issuer_probe;issuer_probe.install();from unit1_check import run;sys.exit(run(sys.argv[1],proof_receipt=sys.argv[2],trial=sys.argv[3])['status']!='PASS')",measured,receipt,base.name],env)
assert load(receipt)["issuer_pid"]==pid
save(logs/"COPY_SHA256.json",transfer(measured,base))
v=base/"verifier-logs";v.mkdir()
save(v/"environment.json",dict(issuer_pid=pid,issuer_finished_ns=time.time_ns(),checkout=meta["devrev"] if mode=="development" else "f041049d804e8f26f93be5f5991a957df0be48e9"))
env.update(OBS_PHASE1_HISTORY=str(measured),OBS_PHASE1_REGRESSION=str(base/"reg18"),B1_BASE=str(base),B1_LOGS=str(v))
for label,file in [("phase1","test_phase1.py"),("phase1b","test_phase1b.py"),("fixes","test_review_fixes.py")]:
    process(label,["-m","unittest","discover","-v","-s","tests_portability","-p",file],env)
env.update(C_PUBLIC=str(base/"c-public" if mode=="development" else repo),C_BUNDLE=str(T/"owner"),C_EXPECTED=custody["material"],
           C_MODE=mode,C_TEST_LOG=str(base/"c-observations.jsonl"))
env["PYTHONPATH"]+=os.pathsep+str(code/"tests_portability")
process("taskC",["-m","unittest","-v","test_fixed_supply.FixedMaterials"],env)
# The CF1 fixture contains independent commit bodies; clear the supply environment.
cfenv={k:v for k,v in env.items() if k!="GIT_ALTERNATE_OBJECT_DIRECTORIES"}
cfenv["CF1_FIXTURE"]=str(base/"cf1-controls")
process("cf1",["-m","unittest","-v","test_fixed_supply.DevelopmentHead"],cfenv)
assert used=={n:sha((repo/n).read_bytes()) for n in used}
assert not (base/"access.log").exists()
