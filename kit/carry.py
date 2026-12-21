"""Offline bridge to R23. The bundle is immutable. Keep the selected home private."""
import argparse,datetime,hashlib,json,os,re,sys,uuid,unicodedata
from pathlib import Path as P
ROOT=P(__file__).resolve().parent
EO=ROOT/'experiments/execution-observatory'
sys.dont_write_bytecode=True
def need(ok,m):
    if not ok:raise ValueError(m)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def data(o):return (json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()
def read(p):return json.loads(p.read_bytes())
def emit(o):print(data(o).decode().rstrip())
def text(p):return p.read_text('utf-8-sig')
def redirect(p):return p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&1024
def verify():
    pins=read(ROOT/'manifest.json')
    need({p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()}==set(pins)|{'manifest.json'},'missing or unexpected files')
    for k,v in pins.items():
        p=ROOT/k
        need(p.is_file() and p.resolve()==p and p.is_relative_to(ROOT) and digest(p.read_bytes())==v,'missing or changed '+k)
    return digest((ROOT/'manifest.json').read_bytes()),pins
def catalog():
    result={}
    source=read(ROOT/'heritage/sources.json')
    for k,v in source.items():
        p=ROOT/'heritage'/k
        lines=p.read_bytes().decode().splitlines()
        need(digest(p.read_bytes())==v['sha256'] and len(lines)==v['lines'],k)
        for a,b,_ in v['omissions']:
            need(1<=a<=b<=len(lines) and all(x.startswith('〔非収録') for x in lines[a-1:b]),k)
        for i in v.get('follow',[]):
            need(('cp/%03d.txt'%int(i)) in source,k)
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file() or p.suffix not in ('.md','.txt','.py') or p.name=='carry.py':continue
        k=p.relative_to(ROOT).as_posix()
        v=source.get(k.removeprefix('heritage/'),{})
        name=(('CP'+p.stem) if '/cp/' in k else p.stem if ('/dh/' in k or '/reports/' in k or '/study/' in k) else 'E01' if k=='heritage/essay.txt' else k)
        need(name not in result,name)
        result[name]=dict(path=k,sha256=digest(p.read_bytes()),lines=len(text(p).splitlines()),title=v.get('title',''),edition=v.get('edition','file'),prior=['CP%03d'%int(i) for i in v.get('prior',[])],related=['CP%03d'%int(i) for i in v.get('follow',[])],hints=v.get('hints',[]))
    return result
def norm(s):return unicodedata.normalize('NFKC',s).casefold()
def find(q,scope,limit,rows):
    words=set(norm(q).split())
    need(words and 1<=limit<=100,'query / limit')
    parts={w for w in words if len(w)>1}
    for w in words:
        if len(w)>2:parts.update(w[i:i+2] for i in range(len(w)-1))
    groups=['同文 同じ文 同版 同一本文 写し 受領 初回 提示 いつ','順番 順序 選択列 受付 登録 追加 整列 辞書','再現 監査 再監査 履歴 検証 移設','起動 不要 必要性 足りる 明記 余分 検査','申告 実際 配送 事後 記録 引用','変化 取り消 更新 訂正 撤回 棄却 修正','止め 停止 見送り 保留 再開 条件','分岐 合流 並行 両枝','成立 成立条件 根拠 証拠','主体 目的 友人 願い 動機 来歴']
    more={x for g in groups if any(y in norm(q) for y in g.split()) for x in g.split()}
    result=[]
    for name,head,lines in rows:
        if scope and norm(scope) not in norm(name):continue
        best=[]
        for i,line in enumerate(lines,1):
            if not line.strip() or '〔非収録' in line:continue
            t=norm(line)
            score=sum(10+len(w) for w in words if w in t)+sum(w in t for w in parts)+sum(w in t for w in more)
            if score:best.append((-score,i,line[:230]))
        for score,i,l in sorted(best)[:2]:result.append((score,name,i,l,head))
    for _,n,i,l,h in sorted(result)[:limit]:emit(dict(id=n,line=i,text=l,pin=h))
    if not result:emit(dict(matches=0,limit='No matching passage here. Absence not established.'))
def passage(ref):
    name,sep,rng=ref.partition(':')
    v=idx[name]
    lines=text(ROOT/v['path']).splitlines()
    if sep:
        a,_,b=rng.partition('-'); a=int(a);b=int(b or a)
    else:a,b=1,len(lines)
    need(1<=a<=b<=len(lines),'line bounds')
    return dict(id=name,edition=version,sha256=v['sha256'],start=a,end=b,body='\n'.join(lines[a-1:b]))
def new(p,v):
    with p.open('xb') as f:
        f.write(data(v));f.flush();os.fsync(f.fileno())
    need(p.read_bytes()==data(v),'readback')
def home(path):
    raw=P(path).absolute()
    p=P(os.path.abspath(raw))
    need(raw.resolve()==p,'link or junction')
    need(p.resolve()==p and not p.is_relative_to(ROOT) and not ROOT.is_relative_to(p),'separate private folder')
    for a in [p,*p.parents]:
        if a.exists():need(not redirect(a) and not (a/'.git').exists(),'no links / version control')
    return p
def safe(folder):
    for p in folder.rglob('*'):need(not redirect(p),'link or junction')
def history(folder):
    safe(folder)
    log=folder/'entries'
    need(log.is_dir(),'choose initialized home')
    stack=[]
    prev='start'
    for i,p in enumerate(sorted(log.iterdir()),1):
        need(p.name=='%08d.json'%i,'gap or extra branch')
        entry=read(p)
        need(entry['previous']==prev and entry['seq']==i and (i==1 or entry['owner']==stack[0]['owner']),'chain')
        prev=digest(p.read_bytes());stack.append(dict(entry,head=prev))
    need(stack and read(folder/'HEAD.json')['head']==prev,'head mismatch or interrupted write, preserve both copies')
    return stack
def append(folder,stack,expected,kind,value):
    prev=stack[-1]['head'] if stack else 'start'
    need(prev==expected,'stale head')
    seq=len(stack)+1
    rec=dict(seq=seq,previous=prev,owner=stack[0]['owner'] if stack else uuid.uuid4().hex,base=version,kind=kind,at=datetime.datetime.now(datetime.timezone.utc).isoformat(),value=value)
    new(folder/'entries'/('%08d.json'%seq),rec)
    tmp=folder/('next-'+uuid.uuid4().hex)
    new(tmp,dict(head=digest(data(rec))));os.replace(tmp,folder/'HEAD.json')
    return history(folder)[-1]['head']
def engine():
    sys.path.insert(0,str(EO))
    from obs.reading import Index,Session,document
    from obs.reading_review import examine
    from obs.full_audit import evidence_at
    return Index,Session,document,examine,evidence_at
def runpath(folder,name):
    need(re.fullmatch('[a-z][a-z0-9_-]{0,31}',name) and not re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]',name),'session name')
    return folder/'runs'/name
def summary(a):
    return {k:a[k] for k in ('turns','finished','head','verdict','semantic_use')}
def inspect(folder,name,stack):
    _,Session,_,examine,at=engine()
    path=runpath(folder,name)
    known=[x['value'] for x in stack if x['kind']=='session' and x['value']['name']==name]
    need(known and path.is_dir(),'session not registered')
    from contextlib import nullcontext
    roots=list(dict.fromkeys(v['origin'] for v in known if v['origin']!=str(path)))
    with at(path,roots) if roots else nullcontext():
        s=Session(path)
        report=summary(examine(s))
        need(report==known[-1]['audit'],'different run or interrupted session')
        return report

def session(folder,stack,args):
    name,op,*params=args
    path=runpath(folder,name)
    _,Session,document,examine,at=engine()
    if op=='audit':return emit(inspect(folder,name,stack))
    start=stack[-1]['head']
    known=[x for x in stack if x['kind']=='session' and x['value']['name']==name]
    if op=='begin':need(not known and not path.exists(),'used session name')
    else:
        need(known and known[-1]['base']==version,'use the matching bundle')
        inspect(folder,name,stack)
    from contextlib import nullcontext
    roots=list(dict.fromkeys(v['value']['origin'] for v in known if v['value']['origin']!=str(path)))
    with at(path,roots) if roots else nullcontext():
        item={}
        if op!='begin':s=Session(path)
        if op=='see':
            view=s.context()
            return emit({key:view[key] for key in params} if params else view)
        need(params and params[0]==start,'stale or missing head')
        params=params[1:]
        if op in ['begin','add']:
            request=params[0]
            docs={}
            for ref in params[1:]:
                past=ref.startswith('~')
                ref=ref.removeprefix('~')
                key=ref.partition(':')[0]
                if ref.startswith('@'):need(not docs or all(v.get('origin')!='local authorized input' for v in docs.values()),'one stdin source')
                need(key not in docs,'duplicate source')
                if ref.startswith('@'):
                    key=ref[1:]
                    need(key and key not in docs,'duplicate')
                    body=sys.stdin.read()
                    origin='local authorized input'
                elif ref.startswith('#'):
                    j=int(ref[1:]);need(1<=j<=len(stack),'unknown experience')
                    body=data(stack[j-1]).decode();origin=stack[j-1]['head']
                else:
                    src=passage(ref);body=src.pop('body');origin=data(src).decode().strip()
                    # passage joins rows with LF. Terminate a final empty row for the reader.
                    if body=='' or body.endswith('\n'):body+='\n'
                docs[key]=document(body,'archive' if past else 'current',origin=origin,channel='local')
            if op=='begin':s=Session.start(path,request,docs)
            else:s.add(docs,request)
            item=dict(request=request,documents={k:v['origin'] for k,v in docs.items()})
        elif op=='send':
            ans=json.load(sys.stdin)
            need(ans.get('ack')==s.context()['receipt'],'wrong receipt')
            tx=s.response(ans)
            item=dict(outcome=tx['kind'],error=tx.get('error'),public_summary=tx.get('output',{}).get('thought'))
        else:raise ValueError('begin add see send audit')
        report=summary(examine(Session(path)))
        item.update(name=name,origin=str(path),audit=report)
        head=append(folder,stack,start,'session',item)
        emit(dict(head=head,record=item))
def main():
    global idx,version
    ap=argparse.ArgumentParser(description=__doc__,epilog='verify | rebuild | find QUERY | show ID[:N-M] | init DIR LABEL | who DIR | open DIR | note DIR HEAD TEXT [REF ...] | log DIR | run DIR NAME begin|add|see|send|audit ... | update DIR HEAD REASON | feedback')
    ap.add_argument('cmd',choices='verify rebuild find show init who open note log run update feedback'.split())
    ap.add_argument('args',nargs='*')
    ap.add_argument('--scope',default='')
    ap.add_argument('--limit',type=int,default=8)
    ap.add_argument('--private')
    ap.add_argument('--until',type=int)
    ap.add_argument('--head')
    a=ap.parse_args()
    k=a.cmd;v=a.args
    version,pins=verify()
    idx=read(ROOT/'catalog.json')
    if k in ['verify','rebuild']:
        fresh=catalog()
        need(data(fresh)==(ROOT/'catalog.json').read_bytes(),'index mismatch')
        if k=='rebuild':return sys.stdout.buffer.write(data(fresh))
        need({p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()}==set(pins)|{'manifest.json'},'unexpected files')
        return emit(dict(version=version,files=len(pins),catalog=len(idx),engine=engine()[0]().editions))
    if k=='feedback':
        return print('Local draft only / 未送信\\nEdition '+version+'\\n判断・期待した行為 / goal\\n再現可能な最小の架空例 / example\\n観測・限界 / observation\\n差支えのない根拠 / selected evidence\\n後日の公開回答ID / follow-up'.replace('\\n','\n'))
    if k=='show':
        part=passage(v[0]);lines=part.pop('body').split('\n')
        emit(dict(part,info=idx[part['id']]))
        for i,l in enumerate(lines,part['start']):print(i,l,sep='\t')
        return
    if k=='find' and not a.private:
        need(a.until is None and not a.head,'private filters only')
        return find(' '.join(v),a.scope,a.limit,((n,f['sha256'][:16],text(ROOT/f['path']).splitlines()) for n,f in idx.items() if not a.scope or norm(a.scope) in norm(n)))
    folder=home(a.private if k=='find' else v.pop(0))
    if k=='init':
        need(len(v)==1 and v[0].strip(),'identity / partner / purpose')
        folder.mkdir(mode=0o700);(folder/'entries').mkdir()
        return emit(dict(head=append(folder,[],'start','scope',v[0]),identity=history(folder)[0]))
    stack=history(folder)
    latest=stack[-1]
    if a.head:need(a.head==latest['head'],'other history or branch')
    if k=='who':return emit(dict(owner=stack[0]['owner'],scope=stack[0]['value'],base=latest['base'],head=latest['head']))
    if k=='update':
        need(latest['base']!=version and len(v)==2 and v[1].strip(),'new edition and reason required')
        return emit(dict(head=append(folder,stack,v[0],'edition',dict(reason=v[1],old=latest['base']))))
    if k in ['note','run']:need(version==latest['base'],'edition differs, inspect first')
    if a.until is not None:
        need(k in ['log','find'] and 1<=a.until<=len(stack),'time outside log')
        stack=stack[:a.until]
    if k=='open':
        return emit(dict(identity=stack[0],latest=latest,same_edition=latest['base']==version,last_note=next((x for x in reversed(stack) if x['kind']=='note'),None),sessions=sorted(set(x['value']['name'] for x in stack if x['kind']=='session'))))
    if k=='note':
        expected,words,*refs=v
        need(words.strip(),'empty')
        sources=[]
        for x in refs:
            if x.startswith('#'):
                n=int(x[1:]);need(1<=n<=len(stack),'unknown note')
                sources.append(dict(seq=n,head=stack[n-1]['head']))
            elif x.startswith('!'):
                name=x[1:];report=inspect(folder,name,stack)
                sources.append(dict(name=name,audit=report))
            else:sources.append(passage(x))
        return emit(dict(head=append(folder,stack,expected,'note',dict(observation=words,sources=sources))))
    if k=='log':
        if v:
            j=int(v[0]);need(1<=j<=len(stack),'bad sequence');return emit(stack[j-1])
        for it in stack:emit(it)
    if k=='find':return find(' '.join(v),a.scope,a.limit,(('#'+str(x['seq']),x['head'][:16],json.dumps(x['value'],indent=2,ensure_ascii=False).splitlines()) for x in stack))
    if k=='run':return session(folder,stack,v)
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,IndexError,RuntimeError,TypeError) as e:
        sys.exit('STOP '+type(e).__name__+' '+str(e))

