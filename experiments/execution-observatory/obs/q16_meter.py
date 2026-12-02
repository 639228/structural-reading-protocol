"""Trusted launch wrapper. Measurement goes to stderr, RPC to stdout."""
import json
import sys
from pathlib import Path

from . import q16_worker
from .full_record import digest


def launch(expected, entry=None):
    source = Path(q16_worker.__file__).read_bytes()
    if digest(source) != expected:
        raise ValueError("METER_SOURCE")
    target = q16_worker.match.__code__
    stream = sys.stderr

    def emit(item):
        print(json.dumps(item,ensure_ascii=True),file=stream,flush=True)

    def local(frame,event,arg):
        if event == "line":
            emit(["line",frame.f_lineno])
        elif event == "return":
            emit(["return",arg])
        elif event == "exception":
            emit(["exception",arg[0].__name__])
        return local

    def observe(frame,event,arg):
        if event == "call" and frame.f_code is target:
            args = [frame.f_locals[k] for k in ("unit","index","line","method")]
            emit(["call",args,digest(args[2].encode("utf8"))])
            return local
        return None

    emit(["start",expected])
    sys.settrace(observe)
    try:
        (entry or q16_worker.run)()
    finally:
        sys.settrace(None)
    emit(["end",expected])
