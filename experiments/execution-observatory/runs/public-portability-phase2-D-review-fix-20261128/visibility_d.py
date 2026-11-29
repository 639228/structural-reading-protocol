"""Record native answers around an additional scoped dispatch without changing its decisions."""
from fixture_d import *
import types
T=Path(tempfile.gettempdir())/sys.argv[1];b=Path(tempfile.mkdtemp(prefix="dv-"))
repo=clone(b,T/"origin","source","true")
w=b/"w";w.mkdir();o=b/"out";o.mkdir()
c=load(T/"custody.json");p=T/"trusted/entry.py";raw=p.read_bytes();assert sha(raw)==c["entry"]
rv=types.ModuleType("reviewed");exec(compile(raw,str(p),"exec"),rv.__dict__)
f=rv.trusted_supply(T/"trusted/fixed_supply.py",c["supplier"])
original=f.unavailable;rows=[];native={}
def observe(view,env):
    answer=rv.invoke(view,env,"cat-file","--batch-check=%(objectname) %(objecttype)",data=("\n".join(f.PRIVATE)+"\n").encode()).decode().splitlines()
    rows.append(dict(answers=answer,store_exists=native["store"].exists() if "store" in native else None))
    return answer
def boundary(view,env):
    original(view,env);observe(view,env)
def consume(view,env):
    native["store"]=Path(env["GIT_ALTERNATE_OBJECT_DIRECTORIES"])
    during=observe(view,env)
    assert sum(s.endswith(" commit") for s in during)==4
    return 0
f.unavailable=boundary
rec={}
rv.dispatch(repo,w,o,T/"release.json",c["release"],T/"owner",c["material"],f,consume,rec)
assert len(rows)==4
for i in (0,2,3):assert all(s.endswith(" missing") for s in rows[i]["answers"])
assert rows[1]["store_exists"] and rows[2]["store_exists"] and not rows[3]["store_exists"]
save(I/"LOCAL_ONLY"/T.name/"visibility.json",dict(phases=dict(zip(["before","during","unscoped_before_physical_removal","after_physical_removal"],rows)),record=rec))
