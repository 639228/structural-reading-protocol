"""Child of the pinned e0c4225a acceptance runner. No application imports before the loader."""
import hashlib
import importlib.abc
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import sysconfig
import unittest
from unittest.mock import _patch

HOME, OUTPUT, ORIGINAL = map(lambda p: Path(p).resolve(), sys.argv[1:])
PREFIX = "experiments/execution-observatory/"
ticket = json.loads((OUTPUT / "launch.json").read_bytes())
startup_guard = bool(getattr(sys.modules.get("sitecustomize"), "ARMED", False))
if os.environ.get("OBS_FORBIDDEN") and not startup_guard:
    raise RuntimeError("STRICT_STARTUP_GUARD_MISSING")
loaded = {}
exceptions = []
captures = {}
stage = "legacy103"
current_test = None
legacy_calls = {}
secondary_gate_calls = {}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname"}:
        raise RuntimeError("NETWORK_DISABLED")
    if event == "compile" and args[1] == "<fixed-baseline-controller>":
        raw = args[0]
        if not isinstance(raw, bytes) or digest(raw) != ticket["mixed_controller"]:
            raise ValueError("Unexpected mixed controller bytes")
        exceptions.append({"stage": stage, "test": current_test, "action": "mixed-controller-compile", "sha256": digest(raw)})


class PinnedLoader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self):
        self.modules = {}
        for key, expected in ticket["sources"].items():
            if not key.startswith(PREFIX) or not key.endswith(".py"):
                continue
            rel = Path(key.removeprefix(PREFIX))
            name = ".".join(rel.with_suffix("").parts).removesuffix(".__init__")
            if rel.parts[0] == "tests":
                name = rel.stem
            self.modules[name] = (HOME / rel, key, expected)

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.modules:
            if fullname.startswith("obs."):
                raise ImportError("Unlisted pinned module")
            return None
        source, _, _ = self.modules[fullname]
        return importlib.util.spec_from_file_location(fullname, source, loader=self,
            submodule_search_locations=[str(source.parent)] if source.name == "__init__.py" else None)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        source, key, expected = self.modules[module.__name__]
        data = source.read_bytes()
        if digest(data) != expected or Path(module.__spec__.origin) != source:
            raise ImportError("Pinned source mismatch: " + key)
        code = compile(data, str(source), "exec", dont_inherit=True)
        exec(code, module.__dict__)
        loaded[module.__name__] = {"path": key, "sha256": expected, "origin": str(source)}


sys.addaudithook(guard)
# Keep startup security hooks active, then restrict import lookup to the snapshot and stdlib.
stdlib = Path(sysconfig.get_path("stdlib")).resolve()
sys.path[:] = [str(HOME), str(HOME / "tests")] + [
    p for p in sys.path if p and (Path(p).resolve() == stdlib
    or Path(p).name in {"DLLs", "lib-dynload"} and Path(p).resolve().is_relative_to(Path(sys.base_prefix)))]
finder = PinnedLoader()
if set(finder.modules).intersection(sys.modules):
    raise ImportError("Preloaded project module")
sys.meta_path.insert(0, finder)
from obs.controller import Controller
from obs import controller, gate
from obs.source_loader import SourceLoader
from obs.events import read_json

run_code = Controller.run.__code__
gate_code = gate.external_gate.__code__
if controller.external_gate is not gate.external_gate:
    raise RuntimeError("Initial gate binding differs")


def profile(frame, event, value):
    code = frame.f_code
    if stage == "legacy103":
        if event == "call" and code in (run_code, gate_code):
            counts = legacy_calls.setdefault(current_test or "class-fixture", {"controller": 0, "gate": 0})
            counts["controller" if code is run_code else "gate"] += 1
        if event == "return" and code is _patch.__enter__.__code__:
            patcher = frame.f_locals["self"]
            exceptions.append({"stage": stage, "test": current_test, "action": "patch", "attribute": str(patcher.attribute)})
        if event == "call" and code.co_filename == "<fixed-baseline-controller>" and code.co_name == "run":
            exceptions.append({"stage": stage, "test": current_test, "action": "mixed-controller-run"})
        return
    if code is gate_code and frame.f_back.f_code is not run_code:
        if event == "call":
            caller = frame.f_back
            secondary_gate_calls.setdefault(stage, []).append([caller.f_globals["__name__"], caller.f_code.co_name])
        return
    if code is run_code or code is gate_code:
        name = "controller" if code is run_code else "gate"
        if event == "call":
            captures[stage].append([name, "call"])
        elif event == "return":
            if name == "gate" and isinstance(value, dict):
                captures[stage].append([name, "returned", digest(encoded(value))])
            elif name == "controller" and isinstance(value, Path):
                captures[stage].append([name, "returned", str(value.resolve())])


class LegacyResult(unittest.TextTestResult):
    def startTest(self, test):
        global current_test
        current_test = test.id()
        super().startTest(test)

    def stopTest(self, test):
        global current_test
        current_test = None
        super().stopTest(test)


suite = unittest.defaultTestLoader.discover(str(HOME / "tests"))
stream = io.StringIO()
sys.setprofile(profile)
try:
    result = unittest.TextTestRunner(stream=stream, verbosity=2, resultclass=LegacyResult).run(suite)
finally:
    sys.setprofile(None)
(OUTPUT / "historical-tests.txt").write_text(stream.getvalue(), encoding="utf-8")
summary = {"run": result.testsRun, "success": result.testsRun - len(result.errors) - len(result.failures) - len(result.skipped),
           "successful": result.wasSuccessful(), "errors": len(result.errors), "failures": len(result.failures),
           "skipped": len(result.skipped)}
(OUTPUT / "historical-result.json").write_bytes(encoded(summary))
if result.wasSuccessful():
    for stage, fixture in (("frozen-A", "r8_start"), ("frozen-B", "r8_no_start")):
        if Controller.run.__code__ is not run_code or controller.external_gate.__code__ is not gate_code:
            raise RuntimeError("Post-test binding differs")
        captures[stage] = []
        worker = Controller(OUTPUT / "historical-runs", SourceLoader(root=ORIGINAL))
        sys.setprofile(profile)
        try:
            target = worker.run(read_json(HOME / "fixtures" / (fixture + ".json")), run_id=stage)
        finally:
            sys.setprofile(None)
        captures[stage].append(["saved", digest((target / "manifest.json").read_bytes())])
record = {"execution_id": ticket["execution_id"], "revision": ticket["revision"], "loaded": loaded,
          "startup_guard": startup_guard, "git_dir": os.environ.get("GIT_DIR"),
          "git_work_tree": os.environ.get("GIT_WORK_TREE"),
          "entry_sha256": digest(Path(__file__).read_bytes()), "executable": sys.executable, "python": sys.version,
          "platform": sys.platform, "argv": sys.argv, "cwd": os.getcwd(),
          "executable_sha256": digest(Path(sys.executable).read_bytes()), "legacy_calls": legacy_calls,
          "secondary_gate_calls": secondary_gate_calls, "sys_path": sys.path, "legacy_exceptions": exceptions, "runs": captures}
(OUTPUT / "child-observations.json").write_bytes(encoded(record))
sys.exit(0 if result.wasSuccessful() else 1)
