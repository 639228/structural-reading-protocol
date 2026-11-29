"""Run the verifier in independent child processes; copy exact observations back for review."""
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path

def verify_suite(out,review,base,repo,home,env):
    prefix=Path("experiments/execution-observatory")
    code=repo/prefix
    dst=base/"verifier-logs";dst.mkdir()
    shutil.copyfile(review/"environment.json",dst/"environment.json")
    tool=code/"tests_portability/test_phase1b.py"
    expected=json.loads((review/"environment.json").read_bytes())["used"]["tests_portability/test_phase1b.py"]
    assert hashlib.sha256(tool.read_bytes()).hexdigest()==expected
    env.update(B1_BASE=str(base),B1_LOGS=str(dst))
    with (review/"phase1b.txt").open("xb") as log:
        rc=subprocess.run([sys.executable,"-B","-m","unittest","discover","-v","-s","tests_portability","-p","test_phase1b.py"],
                          env=env,cwd=code,stdout=log,stderr=log).returncode
    with (review/"review-fixes.txt").open("xb") as log:
        repairs = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-v",
                                 "-s", "tests_portability", "-p", "test_review_fixes.py"],
                                env=env, cwd=code, stdout=log, stderr=log).returncode
    target=review/"cases"
    if (dst/"cases").exists():shutil.copytree(dst/"cases",target)
    result={"returncode":rc,"review_fixes_returncode":repairs,"source_sha256":expected,"completed_ns":time.time_ns(),
            "guard_attempts":(base/"access.log").read_text().splitlines() if (base/"access.log").exists() else []}
    (review/"verifier-result.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print("Phase 1b",rc,flush=True)
    if rc or repairs:raise RuntimeError("Phase 1b failed")
