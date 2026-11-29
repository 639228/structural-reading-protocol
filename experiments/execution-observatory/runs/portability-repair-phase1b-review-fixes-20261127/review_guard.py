"""Load the retained guard, optionally also denying the issuer root. Observe the actual fixed gate frame."""
import atexit,json,os,sys,time,runpy
from pathlib import Path
exe=Path(__file__).with_name("phase1_guard.py")
runpy.run_path(str(exe))
for variable in ("PROOF_DENY","PROOF_OLD_RUNTIME","PROOF_FIRST_LOCATION"):
    if not os.environ.get(variable): continue
    previous=os.environ["OBS_FORBIDDEN"]
    os.environ["OBS_FORBIDDEN"]=os.environ[variable]
    try:runpy.run_path(str(exe))
    finally:os.environ["OBS_FORBIDDEN"]=previous
ARMED=True
if os.environ.get("COMPARE_TRACE"):
    paths=[]
    calls=[]
    returns = []
    import hashlib
    def profile(frame,event,arg):
        if (event == "return" and frame.f_code.co_name == "external_gate"
                and frame.f_code.co_filename == "<pinned-historical-gate>"
                and frame.f_back.f_code.co_name == "_compare"
                and frame.f_globals["external_gate"].__code__ is frame.f_code and isinstance(arg, dict)):
            raw = json.dumps(arg,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
            returns.append(hashlib.sha256(raw).hexdigest())
        if event!="call": return
        if frame.f_code.co_name=="external_gate" and frame.f_code.co_filename=="<pinned-historical-gate>":
            binding=frame.f_globals.get("external_gate")
            if binding and binding.__code__ is frame.f_code and frame.f_back.f_code.co_name=="_compare":
                calls.append({"code":frame.f_code.co_filename,"function":binding.__name__,"caller":"_compare"})
        if frame.f_code.co_name in ("historical_code_identity","required_identity","resolve_run","identity"):
            if frame.f_globals.get("__name__","") in ("obs.cli","obs.legacy_profile","obs.provenance","obs.evaluation"):
                paths.append(frame.f_code.co_name)
    started=time.time_ns()
    sys.setprofile(profile)
    def finish():
        sys.setprofile(None)
        Path(os.environ["COMPARE_TRACE"]).write_text(json.dumps({"pid":os.getpid(),"started_ns":started,"ended_ns":time.time_ns(),"calls":calls,"normal_returns":returns,"routes":paths}),encoding="utf8")
    atexit.register(finish)
