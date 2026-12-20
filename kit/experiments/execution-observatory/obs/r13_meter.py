"""Isolated launch wrapper. stderr carries measurements, stdout carries RPC."""
import sys
from pathlib import Path
from . import r13_match as rules, r13_worker
from .r13_data import digest, encode, load


def launch(model, entry=None):
    funcs = [rules.F,rules.S,rules.R]
    source = Path(rules.__file__).resolve()
    if digest(source.read_bytes()) != model["sha256"]:
        raise ValueError("unrecognized matcher source")
    for name, expected in model["support_sha256"].items():
        if digest((source.parent/name).read_bytes()) != expected:
            raise ValueError("measurement dependency differs from pinned source")
    targets = {fn.__code__:fn.__name__ for fn in funcs}
    if sys.implementation.cache_tag != model["runtime"]:
        raise ValueError("unsupported measurement runtime")
    for fn in funcs:
        code = fn.__code__
        identity = [code.co_code.hex(), repr(code.co_consts), list(code.co_names), list(code.co_varnames),
                    code.co_firstlineno, code.co_linetable.hex()]
        if digest(encode(identity)) != model["functions"][fn.__name__]["code_identity"]:
            raise ValueError("loaded comparison code differs from model")
    def emit(event):
        sys.stderr.buffer.write(encode(event)+b"\n")
        sys.stderr.buffer.flush()
    rpc_code = r13_worker.rpc.__code__
    def observe(frame, event, val):
        if event == "call" and frame.f_code is rpc_code:
            emit(["rpc",frame.f_locals["op"]])
        if event == "call" and frame.f_code in targets:
            code = frame.f_code
            name = targets[code]
            emit(["call",name,[frame.f_locals[k] for k in code.co_varnames[:code.co_argcount]]])
            return local
    def local(frame, event, val):
        if event == "line":
            emit(["line",frame.f_lineno])
        elif event == "return":
            emit(["return",val])
        elif event == "exception":
            emit(["exception",val[0].__name__])
        return local
    emit(["start",model["sha256"],sys.implementation.cache_tag,
          {f.__name__:digest(f.__code__.co_code) for f in funcs}])
    sys.settrace(observe)
    try:
        (entry or r13_worker.run)()
    finally:
        sys.settrace(None)
        emit(["end",model["sha256"]])
