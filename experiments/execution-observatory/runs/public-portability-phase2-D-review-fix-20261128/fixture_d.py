"""Offline fixture authority. Dev Git is read only in this preparation process."""
import hashlib, io, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
I=Path(__file__).resolve().parent;E=I.parents[1];R=E.parents[1];U=E/"runs"
C=U/"public-portability-phase2-C-implementation-20261127"
Q=U/"public-portability-phase2-C-review-fix-20261127/submission"
sys.path.insert(0,str(C))
from strict_c import sha, load, save, copy, tree, public_db, prepare, owner_inputs, POC, REVIEW
H="65e169cc8401397d5bccb71c0233cfb81ed55312";M="f041049d804e8f26f93be5f5991a957df0be48e9"
prefix="experiments/execution-observatory/"
def git(repo,*args,data=None,cfg=None):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("GIT_","GCM_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_ATTR_NOSYSTEM="1",
               GIT_NO_REPLACE_OBJECTS="1",GIT_ALLOW_PROTOCOL="file",GIT_TERMINAL_PROMPT="0",
               GIT_CONFIG_COUNT="1",GIT_CONFIG_KEY_0="core.longpaths",GIT_CONFIG_VALUE_0="true",
               GIT_AUTHOR_NAME="Offline authority",GIT_COMMITTER_NAME="Offline authority",
               GIT_AUTHOR_EMAIL="fixture@example.invalid",GIT_COMMITTER_EMAIL="fixture@example.invalid")
    return subprocess.run(["git","--no-optional-locks","-C",str(repo),*args],input=data,env=env,capture_output=True,check=True).stdout
def text(repo,*args):return git(repo,*args).decode().strip()
def clone(T,origin,name,setting):
    repo=T/name
    git(T,"clone","--no-local","--no-checkout",str(origin),str(repo))
    git(repo,"-c","core.autocrlf="+setting,"checkout","--force","HEAD")
    return repo
def overlay_names():
    return [".gitattributes"]+[prefix+n for n in sorted(set(load(POC/"OBJECT_INVENTORY.json")["overlay"])|
           {"fixed_supply.py","tests_portability/test_fixed_supply.py","fixed_v_sources.json",".gitattributes",
            "release_view.py","tests_portability/test_release_view.py"})]
def child(repo,parent,names):
    git(repo,"read-tree",parent)
    entries=[]
    for n in names:
        oid=git(repo,"hash-object","-w","--stdin",data=(R/n).read_bytes()).strip()
        entries.append(b"100644 "+oid+b"\t"+n.encode()+b"\0")
    git(repo,"update-index","--index-info",data=b"".join(entries).replace(b"\0",b"\n"))
    tr=text(repo,"write-tree")
    rev=text(repo,"commit-tree",tr,"-p",parent,"-m","Disposable Task D technical candidate")
    assert text(repo,"rev-parse",rev+"^")==parent
    return rev,tr
def prepare_trial():
    T=Path(tempfile.mkdtemp(prefix="ds-")).resolve()
    assert T.parent==Path(tempfile.gettempdir()).resolve() and not T.is_relative_to(R)
    local=I/"LOCAL_ONLY"/T.name;local.mkdir()
    save(local/"location.json",str(T));print(T.name,flush=True)
    (T/"trusted").mkdir()
    for name,src in [("entry.py",E/"release_view.py"),("fixed_supply.py",E/"fixed_supply.py"),
                     ("bootstrap.py",I/"bootstrap.py"),("worker.py",I/"worker.py"),("strict_c.py",C/"strict_c.py")]:
        copy(src,T/"trusted"/name)
    # Commit/closure authorization is issued from the independently built technical origin,
    # before the potentially untrusted consumer clone is made.
    o=T/"origin";public_db(o,M)
    (o/".git/refs/heads").mkdir(parents=True)
    (o/".git/HEAD").write_bytes(b"ref: refs/heads/main\n")
    (o/".git/config").write_bytes(b"[core]\nrepositoryformatversion=0\nbare=false\n")
    names=overlay_names()
    rev,tr=child(o,M,names)
    git(o,"update-ref","refs/heads/main",rev);git(o,"update-ref","refs/tags/technical",rev)
    refs={p:rev for p in ("refs/heads/main","refs/remotes/origin/HEAD","refs/remotes/origin/main","refs/tags/technical")}
    files={}
    for item in git(o,"ls-tree","-rz",rev).rstrip(b"\0").split(b"\0"):
        fields,name=item.split(b"\t",1);n=name.decode();mode,kind,oid=fields.decode().split()
        raw=git(o,"cat-file","blob",oid)
        files[n]=dict(mode=mode,blob=oid,sha256=sha(raw),role=("public-base" if n not in names else "checkout-attributes" if n.endswith(".gitattributes") else
                    "fixed-source-expectations" if n.endswith("/fixed_v_sources.json") else "test-source" if n.startswith(tuple(prefix+i for i in ("tests/","tests_unit1/","tests_portability/"))) else
                    "test-input" if n.startswith((prefix+"fixtures/",prefix+"design/")) else "execution-code"))
    doc=dict(schema="release-view/1",revision=rev,tree=tr,parents=[M],refs=refs,
             closure=sorted(text(o,"rev-list","--objects","--no-object-names",rev).splitlines()),files=files)
    save(T/"release.json",doc)
    custody=dict(release=sha((T/"release.json").read_bytes()),entry=sha((T/"trusted/entry.py").read_bytes()),
                 supplier=sha((T/"trusted/fixed_supply.py").read_bytes()),bootstrap=sha((I/"bootstrap.py").read_bytes()),
                 material=load(C/"LOCAL_ONLY/custody/materials.json")["sha256"])
    save(T/"custody.json",custody);copy(T/"custody.json",local/"external-receipt.json");copy(T/"release.json",local/"technical-manifest.json")
    archive=zipfile.ZipFile(io.BytesIO(git(o,"archive","--format=zip",rev)))
    evidence={}
    for setting,dest in [("true","public"),("false","false"),("input","input")]:
        p=clone(T,o,dest,setting)
        evidence[setting]={n:dict(blob=v["sha256"],checkout=sha((p/n).read_bytes()),archive=sha(archive.read(n)),
             crlf=(p/n).read_bytes().count(b"\r\n"),lf=(p/n).read_bytes().count(b"\n")-(p/n).read_bytes().count(b"\r\n")) for n,v in files.items()}
        assert all(x["blob"]==x["checkout"]==x["archive"] for x in evidence[setting].values())
    save(local/"attributes.json",evidence)
    tree(C/"LOCAL_ONLY/bundle",T/"owner")
    pc=T/"private-controls";pc.mkdir()
    for oid in (H,"db33fb366e2598b9dd6cf28317980384beb26b44"):
        (pc/oid).write_bytes(git(R,"cat-file","commit",oid))
    dev=T/"development";dev.mkdir()
    repo,code,used=prepare(dev,"development",load(POC/"OBJECT_INVENTORY.json"))
    for n in names:
        copy(R/n,repo/n)
    devrev,devtree=child(repo,H,names)
    (repo/".git/HEAD").write_bytes((devrev+"\n").encode())
    assert all(sha(git(repo,"show",devrev+":"+n))==sha((R/n).read_bytes()) for n in names)
    save(local/"child.json",dict(revision=devrev,parent=H,tree=devtree))
    for mode in ["development","explicit"]:
        b=T/mode;b.mkdir(exist_ok=True)
        guard=b/"guard";guard.mkdir()
        copy(U/"portability-repair-phase1-resumed-20261126/strict_guard.py",guard/"phase1_guard.py")
        copy(REVIEW/"review_guard.py",guard/"sitecustomize.py")
        copy(REVIEW/"issuer_checks.py",guard/"issuer_probe.py")
        # Stage owner evidence outside the execution checkout. Only the explicitly listed runs are installed later.
        owner_inputs(b,b/"owner-stage");tree(Q/"LOCAL_ONLY/commit-fixture",b/"cf1-controls")
        cr=b/"c-public";public_db(cr,M);(cr/".git/refs").mkdir()
        (cr/".git/HEAD").write_bytes((M+"\n").encode());(cr/".git/config").write_bytes(b"[core]\nrepositoryformatversion=0\nbare=false\n")
    save(T/"driver-meta.json",dict(forbidden=str(R),devrev=devrev,driver=sha((I/"strict_d.py").read_bytes()),names=names))
    return T
