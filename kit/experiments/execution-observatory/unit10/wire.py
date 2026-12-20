import sys
sys.dont_write_bytecode = True
import base64
import hashlib
import json
import os
from pathlib import Path


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(data):
    return base64.b64encode(data).decode("ascii")


def unpack(data):
    return base64.b64decode(data, validate=True)


def process(script):
    return dict(executable=sys.executable, optimize=sys.flags.optimize, isolated=sys.flags.isolated,
                dont_write_bytecode=sys.dont_write_bytecode, pid=os.getpid(), path=str(Path(script).resolve()))


def exclusive(path, data):
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


import subprocess
import time
import zlib
HERE=Path(__file__).resolve().parent

def compress(data):
    return pack(zlib.compress(data,2))

def restore(value):
    return zlib.decompress(unpack(value))

def command(module):
    return [sys.executable,"-I","-B","-X","utf8"]+(["-O"] if sys.flags.optimize else [])+[str(HERE/module)]

def launch(module,frame,cwd):
    data=encode(frame)
    cmd=command(module)
    t=time.time_ns()
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=cwd,
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",GIT_OPTIONAL_LOCKS="0"))
    stdout,stderr=p.communicate(data)
    end=time.time_ns()
    rec=dict(command=cmd,stdin=compress(data),stdout=compress(stdout),stderr=pack(stderr),
        input_sha=digest(data),output_sha=digest(stdout),start=t,end=end,pid=p.pid,exit=p.returncode)
    if p.returncode:
        raise ChildProcessError(rec)
    return decode(stdout),rec
