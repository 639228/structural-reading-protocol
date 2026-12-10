"""Test-only child interpreter observation. Preserve the interpreter and frozen model."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time


def main(directory, kind, target, args):
    directory=Path(directory)
    mark=directory/(str(os.getpid())+"-"+str(time.time_ns()))
    def record(suffix, data):
        with mark.with_suffix(suffix).open("x",encoding="utf8") as f:
            json.dump(data,f,ensure_ascii=True)
    record(".json",dict(pid=os.getpid(),parent=os.getppid(),optimize=sys.flags.optimize,
                         executable=sys.executable,kind=kind,target=target))
    original_hook=sys.excepthook
    def diagnose(typ,error,tb):
        if "model mismatch" in str(error):
            entries=[]
            while tb:
                f=tb.tb_frame
                if f.f_globals.get("__file__","").endswith("inquiry_meter.py") and "model" in f.f_locals:
                    actual=f.f_locals["model"]
                    expected=json.loads((f.f_globals["HERE"]/"inquiry_model.json").read_bytes())
                    for k,v in expected.items():
                        if isinstance(v,dict):
                            entries.extend(dict(field=k+"."+sub,expected=h,observed=actual[k].get(sub))
                                           for sub,h in v.items() if actual[k].get(sub)!=h)
                        elif actual.get(k)!=v: entries.append(dict(field=k,expected=v,observed=actual.get(k)))
                tb=tb.tb_next
            record(".mismatch",dict(error=str(error),differences=entries))
    def report(typ,error,tb):
        try: diagnose(typ,error,tb)
        finally: original_hook(typ,error,tb)
    sys.excepthook=report
    popen=subprocess.Popen
    runner=str(Path(__file__).resolve())
    class ObservedProcess(popen):
        def __init__(self,command,*pos,**kwargs):
            if isinstance(command,(tuple,list)) and os.path.normcase(str(command[0]))==os.path.normcase(sys.executable):
                command=list(map(str,command))
                i=1
                while i<len(command) and command[i].startswith("-") and command[i] not in ("-c","-m"):
                    i+=2 if command[i] in ("-X","-W") else 1
                childkind=command[i] if command[i] in ("-m","-c") else "file"
                split=i+1 if childkind!="file" else i
                opts=command[1:i]
                if sys.flags.optimize and "-O" not in opts: opts=["-O",*opts]
                command=[command[0],*opts,runner,str(directory),childkind,*command[split:]]
            super().__init__(command,*pos,**kwargs)
    subprocess.Popen=ObservedProcess
    sys.argv=[target,*args]
    if not sys.flags.isolated:
        sys.path[0]=str(Path(target).resolve().parent) if kind=="file" else str(Path.cwd())
    if kind=="-m":
        runpy.run_module(target,run_name="__main__",alter_sys=True)
    elif kind=="-c":
        sys.argv[0]="-c"
        exec(compile(target,"<string>","exec"),{"__name__":"__main__"})
    else:
        runpy.run_path(target,run_name="__main__")


if __name__=="__main__": main(*sys.argv[1:4],sys.argv[4:])
