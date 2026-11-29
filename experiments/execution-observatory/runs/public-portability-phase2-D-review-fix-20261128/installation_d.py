"""Exercise the documented externally trusted launcher and ordinary checkout defaults."""
from fixture_d import *
T=Path(tempfile.gettempdir())/sys.argv[1]
dest=I/"LOCAL_ONLY"/T.name/"installation";dest.mkdir()
b=Path(tempfile.mkdtemp(prefix="di-"))
cfg=b/"user.gitconfig";cfg.write_bytes(b"[core]\n autocrlf = true\n")
env={k:v for k,v in os.environ.items() if not k.upper().startswith(("GIT_","GCM_","PYTHON","OPENAI_"))}
env.update(GIT_CONFIG_GLOBAL=str(cfg),GIT_CONFIG_NOSYSTEM="1",GIT_ATTR_NOSYSTEM="1",
           GIT_ALLOW_PROTOCOL="file",GIT_NO_LAZY_FETCH="1",GIT_NO_REPLACE_OBJECTS="1")
repo=b/"ordinary"
def call(argv,cwd):
    return subprocess.run(argv,env=env,cwd=cwd,capture_output=True)
p=call(["git","clone","--no-local",str(T/"origin"),str(repo)],b);p.check_returncode()
catalog=load(T/"release.json");anchor=load(T/"custody.json")
sha_map={n:sha((repo/n).read_bytes()) for n in catalog["files"]}
assert all(v==catalog["files"][n]["sha256"] for n,v in sha_map.items())
config=call(["git","config","--get","core.autocrlf"],repo);assert config.stdout.strip()==b"true"
extra=call(["git","check-attr","text","--",prefix+"runs/existing/result.json"],repo)
assert extra.stdout.rstrip().endswith(b"text: unspecified")
out=b/"out";work=b/"work";out.mkdir();work.mkdir()
trusted=T/"trusted"
args=[sys.executable,"-I","-B",str(trusted/"bootstrap.py"),str(trusted/"entry.py"),anchor["entry"],
      "--trusted-supplier",str(trusted/"fixed_supply.py"),"--supplier-sha256",anchor["supplier"],
      "--source",str(repo),"--workspace",str(work),"--output",str(out),"--manifest",str(T/"release.json"),
      "--release-anchor",anchor["release"],"--material-anchor",anchor["material"],"--bundle",str(b/"missing")]
p=call(args,b);record=load(out/"release-view-result.json")
assert p.returncode==7 and record["diagnostic"]=="SUPPLY_UNAVAILABLE" and not record["consumer_started"] and not (out/"unit1").exists()
assert not list(work.iterdir())
save(dest/"results.json",dict(trial=b.name,default_autocrlf=config.stdout.decode().strip(),raw_checkout=sha_map,
     unrelated_attribute=extra.stdout.decode().strip(),consumer_exit=p.returncode,entry_result=record,
     unit1_output_exists=False,workspace_empty=True,api_calls=0))
