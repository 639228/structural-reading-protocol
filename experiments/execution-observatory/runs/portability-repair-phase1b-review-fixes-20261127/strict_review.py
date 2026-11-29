"""Offline issuer and review-environment preparation. Run from the development checkout."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,time,uuid
from pathlib import Path
ROOT=Path.cwd()
PREFIX=Path("experiments/execution-observatory")
HOME=ROOT/PREFIX
OUT=Path(__file__).resolve().parent
PHASE=HOME/"runs/portability-repair-phase1-resumed-20261126"
HEAD="1913291d0197929a0b9657a066ef7358f7d69fde"
def digest(data):return hashlib.sha256(data).hexdigest()
def save(path,value):path.write_bytes(json.dumps(value,ensure_ascii=False,indent=2).encode())
def load(p):return json.loads(p.read_bytes())
def git(*a):return subprocess.check_output(["git","-c","core.autocrlf=false","-c","core.longpaths=true",*map(str,a)])
def inventory(root):
    return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()}
def long(path):
    return Path(chr(92)*2+"?"+chr(92)+str(path.resolve())) if os.name=="nt" else path

def start():
    base=Path(tempfile.mkdtemp(prefix="b1-"))
    trial=base.name
    review=OUT/trial
    review.mkdir()
    repo=base/"r"
    git("clone","--no-local","--single-branch","--branch","feature/execution-observatory-mvp","--no-checkout",ROOT,repo)
    git("-C",repo,"checkout","--detach",HEAD)
    overlay=[Path(p).relative_to(PREFIX) for p in load(PHASE/"file-sha256.json")]
    overlay.extend(map(Path,["obs/legacy_profile.py","obs/persisted.py","tests_portability/test_phase1b.py","tests_portability/test_review_fixes.py"]))
    for n in overlay:
        target=repo/PREFIX/n
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(HOME/n,target)
    # Clone contains only tracked fixtures. Selected historical untracked variants are supplied explicitly.
    catalog=load(OUT/"legacy-inventory.json")
    for i,row in enumerate(catalog):
        src=ROOT/Path(row["source"]).parent
        parent=base/"fixtures"/str(i)
        run=parent/"group"/src.name
        shutil.copytree(long(src),long(run))
        record="historical-result.json" if row["role"]!="case-A" else "preflight.json"
        # All 23 pre-existing combinations came from paths matched by the inventory.
        original=src.parent/"preflight.json" if record=="preflight.json" else src.parent.parent/record
        dest=run.parent/record if record=="preflight.json" else parent/record
        shutil.copyfile(original,dest)
        row["provided"]=str(run)
    save(base/"catalog.json",catalog)
    guard=base/"guard";guard.mkdir()
    shutil.copyfile(PHASE/"strict_guard.py",guard/"phase1_guard.py")
    shutil.copyfile(OUT/"review_guard.py",guard/"sitecustomize.py")
    shutil.copyfile(OUT/"issuer_checks.py",guard/"issuer_probe.py")
    env={k:v for k,v in os.environ.items() if not any(w in k.upper() for w in ("TOKEN","KEY","SECRET","PASSWORD","CREDENTIAL","PYTHONPATH","PYTHONHOME","GIT_WORK_TREE","GIT_DIR"))}
    env.update(PYTHONPATH=str(guard),PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8",
               OBS_GUARD_LOG=str(base/"access.log"),OBS_FORBIDDEN=str(ROOT),GIT_OPTIONAL_LOCKS="0",
               GIT_CONFIG_COUNT="2",GIT_CONFIG_KEY_0="core.longpaths",GIT_CONFIG_VALUE_0="true",
               GIT_CONFIG_KEY_1="core.autocrlf",GIT_CONFIG_VALUE_1="false")
    issuer=base/"producer";issuer.mkdir()
    custodian=base/"custodian";custodian.mkdir()
    receipt=custodian/"receipt.json"
    measured=issuer/"o"
    tracked=load(HOME/"runs/publication-audit-20261126/tracked-inventory.json")
    hashes={x["path"]:digest((repo/x["path"]).read_bytes()) for x in tracked}
    assert all(hashes[x["path"]]==x["sha256"] or Path(x["path"]) in {PREFIX/n for n in overlay} for x in tracked)
    used={p.relative_to(repo/PREFIX).as_posix():digest(p.read_bytes()) for folder in ["obs","tests","tests_unit1","tests_portability"] for p in (repo/PREFIX/folder).rglob("*.py")}
    used.update({p.name:digest(p.read_bytes()) for p in (repo/PREFIX).glob("*.py")})
    meta=dict(trial=trial,base=str(base),checkout=HEAD,used=used,driver=digest(Path(__file__).read_bytes()),
              guard=inventory(guard),overlay=[str(n) for n in overlay])
    save(review/"environment.json",meta)
    command=[sys.executable,"-B","-c","import sys,sitecustomize;assert sitecustomize.ARMED;import issuer_probe;issuer_probe.install();from unit1_check import run;sys.exit(run(sys.argv[1],proof_receipt=sys.argv[2],trial=sys.argv[3])['status']!='PASS')",str(measured),str(receipt),trial]
    with (review/"issuer.stdout").open("xb") as out,(review/"issuer.stderr").open("xb") as err:
        proc=subprocess.Popen(command,env=env,cwd=repo/PREFIX,stdout=out,stderr=err)
        code=proc.wait()
    meta.update(issuer_pid=proc.pid,issuer_exit=code,issuer_finished_ns=time.time_ns())
    save(review/"environment.json",meta)
    for p in measured.glob("*"):
        if p.is_file():shutil.copyfile(p,review/p.name)
    if (measured/"evaluations").exists():shutil.copytree(measured/"evaluations",review/"evaluations")
    if code or not receipt.exists():raise RuntimeError("issuer incomplete")
    shutil.copyfile(receipt,review/"custodian-receipt.json")
    assert load(receipt)["issuer_pid"]==proc.pid
    work=base/"moved";work.mkdir()
    orig=work/"originals";orig.mkdir()
    target=work/"targets";target.mkdir()
    docs=work/"records";docs.mkdir()
    final=load(measured/"final-proof.json")
    loc=[]
    def locate(key,root,path):loc.append(dict(id=key,root=root,relative=path.name))
    for n,key in [("execution-ledger.json","ledger"),("launch.json","launch.json"),("child-observations.json","child-observations.json"),("historical-result.json","historical-result.json"),("final-proof.json",None)]:
        shutil.copyfile(measured/n,docs/n)
        if key:locate(key,"records",docs/n)
    for key,row in final["members"].items():
        src=Path(row["at_generation"])
        is_synthetic=key.startswith("synthetic/")
        dst=(target if is_synthetic else orig)/key.split("/")[1]
        shutil.copytree(src,dst);locate(key,"targets" if is_synthetic else "originals",dst)
        if is_synthetic:
            name="derivation-"+digest(str(src).encode())+".json"
            shutil.copyfile(measured/name,docs/name);locate("derivation/"+key,"records",docs/name)
    save(work/"map.json",{"roots":{k:str(v) for k,v in (("records",docs),("originals",orig),("targets",target))},"locations":loc})
    copy=long(review/"transferred");shutil.copytree(work,copy)
    assert inventory(copy)==inventory(work)
    save(review/"COPY_SHA256.json",inventory(copy))
    shutil.copytree(repo/"runtime",base/"relocated-runtime")
    env.update(OBS_PHASE1_HISTORY=str(measured),OBS_PHASE1_REGRESSION=str(base/"reg18"))
    with (review/"phase1-18.txt").open("xb") as log:
        rc=subprocess.run([sys.executable,"-B","-m","unittest","discover","-v","-s","tests_portability","-p","test_phase1.py"],cwd=repo/PREFIX,env=env,stdout=log,stderr=log).returncode
    for n in ("first","A","C"):
        src=base/"reg18/test_B1_relocated_saved_runs"/n/"assessment.json"
        if src.exists():shutil.copyfile(src,review/("saved-"+n+".json"))
    meta.update(regression18_exit=rc,tracked_drift=[n for n,d in hashes.items() if digest((repo/n).read_bytes())!=d])
    save(review/"environment.json",meta)
    used_now={n:digest((repo/PREFIX/n).read_bytes()) for n in used}
    assert used_now==used
    print(trial,code,rc,flush=True)
    if rc or meta["tracked_drift"]:raise RuntimeError("regression")
    from verify_suite import verify_suite
    verify_suite(OUT,review,base,repo,HOME,env)
if __name__=="__main__":start()
