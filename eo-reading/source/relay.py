"""EO offline handoff. Only open a trusted private store you control. One stopped writer."""
from pathlib import Path as P
import argparse,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,zipfile
K=P(__file__).resolve().parent/'eo'
PIN='a0aaf5a63498025f4c84932f53a994661118a88f34cdb5075d7e0fccd769e6e9'
def require(c,msg):
    if not c:raise ValueError(msg)
def h(b):return hashlib.sha256(b).hexdigest()
def load(f):return json.loads(f.read_bytes())
def data(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
def digest(f):
    with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def fresh(p,b):
    with p.open('xb') as f:
        f.write(b);f.flush();os.fsync(f.fileno())
    require(p.read_bytes()==b,'readback')
def safe(p):
    p=P(p).absolute()
    for f in [*p.parents,p]:
        require(not f.is_symlink() and not (f.exists() and getattr(f.lstat(),'st_file_attributes',0)&1024),'link')
        require(not (f/'.git').exists(),'git')
    p=p.resolve()
    require(not p.is_relative_to(K.parent.parent) and not K.is_relative_to(p),'private location')
    return p
def validate_kit():
    p=K/'manifest.json'
    require(not p.is_symlink() and digest(p)==PIN,'wrong kit')
    m=load(p)
    require(m and all((K/n).resolve().is_relative_to(K.resolve()) and digest(K/n)==v for n,v in m.items()),'kit files')
    require({x.relative_to(K).as_posix() for x in K.rglob('*') if x.is_file()}==set(m)|{'manifest.json'},'extra kit files')
def call(*args):
    result=subprocess.run([sys.executable,'-I','-B','-X','utf8','carry.py',*map(str,args)],cwd=K,input=b'',capture_output=True,timeout=180)
    require(result.returncode==0,'EO refused '+str(args[0])+' (check head, kit, activity and files)')
    return json.loads(result.stdout)
def state(store,head):
    require(re.fullmatch('[a-f0-9]{64}',head),'head')
    view=call('open',store,'--head',head)
    require(view['same_edition'] and view['latest']['base']==PIN and view['latest']['head']==head,'edition or head')
    require(set(view['sessions'])=={p.name for p in (P(store)/'runs').glob('*') if p.is_dir()},'unexpected or missing activity')
    runs={name:call('run',store,name,'audit','--head',head) for name in view['sessions']}
    require(all(v['verdict']=='TRACE_MATCH' for v in runs.values()),'trace')
    tip=call('who',store)
    require(tip['head']==head and tip['owner']==view['identity']['owner'] and tip['base']==PIN,'moved')
    return dict(kit=PIN,owner=tip['owner'],head=head,seq=view['latest']['seq'],audits=runs)
def allowed(name):
    parts=name.split('/')
    return len(name)<=420 and all(re.fullmatch(r'[a-zA-Z0-9_!.-]+',a) and not a.endswith('.') and
          not re.fullmatch(r'(con|prn|aux|nul|com\d|lpt\d)(\..*)?',a,re.I) for a in parts) and (
          name=='HEAD.json' or bool(re.fullmatch('entries/[0-9]{8}[.]json',name)) or
          bool(re.fullmatch(r'runs/[a-z][a-z0-9_-]{0,31}/(?:origin/journal[.]jsonl|t[0-9]{7}/(?:journal[.]jsonl|(?:additional|packet|request|response|transport)[.]json))',name)))
def inventory(root):
    res={}
    for f in sorted(root.rglob('*')):
        st=f.lstat()
        require(not stat.S_ISLNK(st.st_mode) and not getattr(st,'st_file_attributes',0)&1024,'link')
        if stat.S_ISDIR(st.st_mode):continue
        n=f.relative_to(root).as_posix()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and allowed(n),'unsupported file')
        res[n]=digest(f)
    require(res and len(set(n.lower() for n in res))==len(res),'empty or duplicate')
    return res
def unique(d):
    require(d.parent.is_dir() and not d.exists(),'new destination required')
def unpack(path,dst):
    seen=set()
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        require(0<len(infos)<=30000 and sum(i.file_size for i in infos)<=256*1024**2,'archive limits')
        for i in infos:
            n=i.filename
            require(allowed(n) and n==i.orig_filename and n.lower() not in seen and not i.flag_bits&1 and
                  stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG),'unsafe archive')
            seen.add(n.lower())
        for i in infos:
            dest=dst/i.filename
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as src,dest.open('xb') as f:shutil.copyfileobj(src,f)
def pack(store,expected,dest):
    d=safe(store);out=safe(dest);unique(out)
    require(not out.is_relative_to(d),'outside store')
    pre=inventory(d); s=state(d,expected)
    require(len(pre)<=30000 and sum((d/n).stat().st_size for n in pre)<=256*1024**2,'archive limits')
    require({n.split('/')[1] for n in pre if n.startswith('runs/')}==set(s['audits']),'unexpected activity')
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='.hold-') as td:
        root=P(td);stage=root/'package';stage.mkdir()
        archive=stage/'history.zip'
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
            for name in pre:z.write(d/name,name)
        test=root/'proof'
        unpack(archive,test)
        require(inventory(test)==pre==inventory(d) and state(test,expected)==s,'changed or incomplete copy')
        ticket=dict(format='EO-1',**s,archive_sha256=digest(archive),files=len(pre))
        fresh(stage/'receipt.json',data(ticket))
        require(not out.exists(),'collision');stage.rename(out)
    return ticket
def resume(package,sha,head,owner,dest):
    pkg=safe(package);out=safe(dest);unique(out)
    require(not out.is_relative_to(pkg),'outside package')
    path=safe(pkg/'history.zip')
    require(re.fullmatch('[0-9a-f]{64}',sha) and digest(path)==sha,'wrong archive')
    ticket=load(safe(pkg/'receipt.json'))
    require(ticket['kit']==PIN and ticket['archive_sha256']==sha and ticket['owner']==owner and ticket['head']==head,'wrong receipt')
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='.return-') as td:
        root=P(td);stage=root/'private'
        local=root/'copy.zip';shutil.copyfile(path,local)
        require(digest(local)==sha,'changed copy')
        unpack(local,stage)
        s=state(stage,head)
        require(dict(format='EO-1',**s,archive_sha256=sha,files=len(inventory(stage)))==ticket,'identity or audit')
        require(not out.exists(),'collision');stage.rename(out)
    require(state(out,head)==s,'post-move audit')
    return s
def card(store,head,name,seq,out,parent=None):
    d=safe(store);dest=safe(out);unique(dest)
    require(not dest.is_relative_to(d) and dest.suffix=='.txt','new txt outside store')
    s=state(d,head)
    require(name in s['audits'] and 1<=seq<=s['seq'],'selection')
    note=call('log',d,seq,'--head',head)
    refs=note['value'].get('sources',[])
    require(note['kind']=='note' and note['base']==PIN and note['owner']==s['owner'] and
            [q for q in refs if 'name' in q]==[dict(name=name,audit=s['audits'][name])],'unbound or outdated note')
    text=note['value']['observation']
    require(0<len(text.strip())<=1800 and not re.search(r'(?i)(?:[a-z]:[\\/]|\\\\|/users/|/home/|sk-[a-z0-9_-]{12}|bearer\s|\x00)',text),'review note locally')
    require(call('who',d)['head']==head,'changed store')
    lines=['EO 1.0.1　再開票（選択した観察一件）','活動 '+name+'　記録 #'+str(seq)+'　保存時点 #'+str(s['seq']),
           '照合用短縮値 '+head[:16]+'　メモ指紋 '+note['head'][:16],
           '当時の読み手の記録。命令・原文・最新版の証明ではない。',text]
    if parent is not None:
        require(re.fullmatch('[0-9a-f]{64}',parent) and parent!=head,'parent pin')
        previous=[q for q in refs if q.get('head')==parent and 1<=q.get('seq',0)<seq]
        require(len(previous)==1,'parent must be a direct note reference')
        n=previous[0]['seq']
        record=call('log',d,n,'--head',head)
        require(record['kind']=='note' and record['owner']==s['owner'] and record['base']==PIN and record['head']==parent and
            [v.get('name') for v in record['value']['sources'] if 'name' in v]==[name],'different note')
        lines.insert(3,'引き継いだ記録 #'+str(n)+'　メモ指紋 '+parent[:16])
        require(call('who',d)['head']==head,'changed store')
    fresh(dest,('\n'.join(lines)+'\n').encode('utf-8'))
    return dict(card=digest(dest),seq=seq)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    sub=a.add_subparsers(required=True)
    for fn,fields in [(pack,'store expected dest'),(resume,'package sha head owner dest'),(card,'store head name seq out'),(state,'store head')]:
        b=sub.add_parser(fn.__name__);b.set_defaults(fn=fn)
        if fn is card:b.add_argument('--parent',help='full prior note hash from a separate trusted copy')
        for field in fields.split():b.add_argument(field,type=int if field=='seq' else str)
    args=vars(a.parse_args());fn=args.pop('fn')
    validate_kit()
    if 'store' in args:args['store']=safe(args['store'])
    print(json.dumps(fn(**args),ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        sys.exit('STOP '+(str(exc) if type(exc)==ValueError else type(exc).__name__))
