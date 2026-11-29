"""Three independent offline trials. Only setup reads the accepted development checkout."""
from fixture_d import *
import concurrent.futures, traceback, types
def measure(T,mode):
    authority=load(T/"custody.json");local=I/"LOCAL_ONLY"/T.name
    entry=T/"trusted/entry.py";raw=entry.read_bytes()
    assert sha(raw)==authority["entry"] and not entry.is_relative_to(T/"public")
    rv=types.ModuleType("trusted_release_view");rv.__file__=str(entry)
    exec(compile(raw,str(entry),"exec"),rv.__dict__)
    f=rv.trusted_supply(T/"trusted/fixed_supply.py",authority["supplier"])
    source=T/"public";base=T/mode;base.mkdir(exist_ok=True)
    evidence=local/mode;evidence.mkdir()
    workspace=base/"w";workspace.mkdir()
    output=base/"out";output.mkdir()
    rec={}
    en=f.clean_env()
    for k in list(en):
        if any(x in k.upper() for x in ("TOKEN","SECRET","PASSWORD","API_KEY","CREDENTIAL","PYTHONPATH","PYTHONHOME")):en.pop(k)
    en.update(PYTHONIOENCODING="utf8",PYTHONDONTWRITEBYTECODE="1")
    def supplied(repo):
        if mode=="development":tree(base/"owner-stage/runs",repo/prefix/"runs")
        tree(repo/"runtime",base/"relocated-runtime")
    def work(repo,scoped):
        supplied_env=dict(en)
        supplied_env.update({k:v for k,v in scoped.items() if k.startswith("GIT_")})
        args=[sys.executable,"-B",str(T/"trusted/worker.py"),str(T),mode,str(repo)]
        with (evidence/"worker.out").open("xb") as o,(evidence/"worker.err").open("xb") as e:
            return rv.joined(args,repo/prefix,supplied_env,rec,o,e)
    def proc(label,cmd,cwd,env):
        p=subprocess.run(cmd,cwd=cwd,env=env,capture_output=True)
        (evidence/(label+".out")).write_bytes(p.stdout);(evidence/(label+".err")).write_bytes(p.stderr)
        return p
    try:
        if mode=="development":
            repo=base/"r";supplied(repo)
            with f.supply(repo,mode=mode,record=rec) as env:rec["consumer_exit"]=work(repo,env)
            return rec["consumer_exit"]
        if mode=="explicit":
            return rv.dispatch(source,workspace,output,T/"release.json",authority["release"],T/"owner",authority["material"],f,work,rec,supplied,saved_runs=base/"owner-stage/runs")
        if mode=="D-controls":
            code=source/prefix
            en.update(D_FIXTURE=str(T),D_LOG=str(evidence/"observations.jsonl"))
            return proc("unittest",[sys.executable,"-B","-m","unittest","discover","-s","tests_portability","-p","test_release_view.py","-v"],code,en).returncode
        assert mode=="public_only"
        pub=clone(base,T/"origin","clone","true");home=pub/prefix
        f.unavailable(pub,en)
        en.update(OBS_UNIT1_OUTPUT=str(output/"u01"),OBS_FORBIDDEN=str(R),OBS_GUARD_LOG=str(base/"access.log"),PYTHONPATH=str(T/"development/guard"))
        def cli(label,*args):
            p=proc(label,[sys.executable,"-B","-m","obs.cli","--runs-dir",str(output/"runs"),*args],home,en)
            assert p.returncode==0
            return json.loads(p.stdout)
        rec["smoke"]=cli("smoke","smoke","--prefix","public-D")
        unit="tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation"
        p=proc("u01",[sys.executable,"-B","-m","unittest","-v",unit],home,en)
        assert p.returncode==0 and b"Ran 1 test" in p.stderr
        rec["u01"]=unit;rec["mock"]=cli("mock","run","--fixture","fixtures/r8_start.json","--provider","mock","--run-id","fresh")
        rec["evaluate"]=cli("evaluate","evaluate",str(output/"runs/fresh"),"--source-root",str(pub/"runtime"),"--output",str(output/"assessment"))
        missing={}
        try:
            rv.dispatch(pub,workspace,output,T/"release.json",authority["release"],base/"missing",authority["material"],f,
                        lambda *_:(_ for _ in ()).throw(AssertionError("consumer")),missing)
        except f.SupplyError as exc:
            assert str(exc)=="SUPPLY_UNAVAILABLE" and not missing["consumer_started"]
            rec["missing"]=dict(missing,reason=str(exc))
        else:raise AssertionError("missing bundle accepted")
        assert not (base/"access.log").exists()
        return 0
    finally:
        save(evidence/"operation.json",rec)
if __name__=="__main__":
    if sys.argv[1]=="setup":
        print(prepare_trial())
    else:
        T=Path(tempfile.gettempdir())/sys.argv[1]
        sys.exit(measure(T,sys.argv[2]))
