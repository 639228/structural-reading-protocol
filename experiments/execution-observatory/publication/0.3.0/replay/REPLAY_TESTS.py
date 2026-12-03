"""Replay one public acceptance series from the Execution Observatory 0.3.0 source."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
MVP = HERE.parents[2]
REPOSITORY = MVP.parents[1]
VERSION = "0.3.0"
NORM_SHA = "b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07"
CATALOGS = {
    "FINAL_ORDER.json": "f47cbbd6d04cf395e0c966d796d939d65e988dac36a5fb6a5ba17d363cbb7077",
    "REGRESSION_ORDER.json": "37e224dfd20f626c780672bff23995609db5b4a3a793b6711cdd2494670d834d",
    "UNIT1_5_IDS.json": "eac0bac90498f127cd2bea9216d35e819a23fdacefe43a40dad099e1a5fb4775"
}
UNIT6_FILES = {
    "obs/r13_audit.py": "6c73284d9bcd585165c161549dc2456e664d04eab06d7a755084529a8b723a2f",
    "obs/r13_data.py": "cb92a203aaf4d718453495d156429fbe0bd6fbae66504c8695dab31d7402ef49",
    "obs/r13_match.py": "75d1f6a4689abc23d162e18901ed1fdf27320d86687b08839ab7e41db3313374",
    "obs/r13_meter.py": "bf77a3b62f70b07a8b61ae19fb72e9d1f617eaa4695ff8b39881b57ec1f0c2af",
    "obs/r13_model.json": "74a3c9620e101c47f219e13c452f3a7541b7af9dbda9e217f1cf2b0861f5c198",
    "obs/r13_oracle.py": "1a4dd6140a8406449f510edee1152be7ce16012bab7bdf5ad12f49a41762896f",
    "obs/r13_start.py": "fefe69989e580f9010ee1de740a3d52eb7abd2d985402e40e01c8658330b517f",
    "obs/r13_worker.py": "e3133c79b4f225bc0ff31a1fe49bd74e5c362cc27112d3c2f10c4421cc76499d",
    "tests_unit6/r13_cases.json": "668ad2564637a7cddb461b238aef7946290cd21fd492c5d4eec5d7b9c5061ca6",
    "tests_unit6/r13_r1_cases.json": "96b37d356b6051205ad4547608272311d641fa4b6a4d91deb55440252ef57763",
    "tests_unit6/r13_repair_cases.json": "2740c2a52f7d8edd51aa00af0fe1e1026881b6785e20a463abb19354c7991dcb",
    "tests_unit6/test_r13.py": "fe09b4f0cf3172a68cccbc7addf749ac3f7a05fa3404be5272d95f775f00bad5",
    "tests_unit6/test_r13_r1.py": "f83f42c9a76e8fa19b14767750fd5d79e8e487f3837aea0b9e63f271c233ed86",
    "tests_unit6/test_r13_repair.py": "5c17ef2131937052de41e23d469d6bf5bb7be221c4b384d90cb7e6b8c90635b1",
    "tests_unit6/test_r13_seal.py": "93c8e975f1ff6650398165fdcf7edfa5c1c947ccd36d93defb13d5dbc05feb5f"
}
SIZES = {"unit1": 278, "unit2": 23, "unit3-full": 19, "unit3-repair": 5,
         "unit4": 68, "unit4-regression": 11, "unit5": 82, "unit5-regression": 9, "unit6": 191}
BEAT = "tests_unit6.test_r13.R13Tests.test_beat_wait"
HISTORY = "tests_unit6.test_r13.R13Tests.test_history_end"
SEEDS = {BEAT: "test_beat_wait/run", HISTORY: "test_history_end/t2"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected, label, inputs, size=None):
    raw = path.read_bytes()
    actual = digest(raw)
    inputs[label] = {"sha256": actual, "bytes": len(raw), "match": actual == expected}
    if actual != expected or (size is not None and len(raw) != size):
        raise ValueError("input identity mismatch: " + label)
    return raw


def selected_ids(group, inputs):
    def catalog(name):
        return json.loads(checked(HERE / name, CATALOGS[name], name, inputs))
    if group == "unit6":
        ordered = catalog("FINAL_ORDER.json")
        prior = catalog("REGRESSION_ORDER.json")
        if len(prior) != 166 or ordered[:166] != prior:
            raise ValueError("166-case prefix differs")
        ids = [name for category, name in ordered]
    else:
        ids = catalog("UNIT1_5_IDS.json")["public"][group]
    if len(ids) != SIZES[group] or len(set(ids)) != len(ids):
        raise ValueError("case membership differs")
    return ids


def runtime_info():
    return {"implementation": sys.implementation.name, "version": list(sys.version_info[:3]),
            "platform": sys.platform, "cache_tag": sys.implementation.cache_tag}


def require_runtime(group, runtime):
    if group == "unit6" and (runtime["platform"], runtime["implementation"],
                            runtime["version"], runtime["cache_tag"]) != (
                                "win32", "cpython", [3, 12, 14], "cpython-312"):
        raise ValueError("original model requires the accepted Windows CPython 3.12.14 runtime")


def seed_consumers(ids):
    data = json.loads((MVP / "tests_unit6/r13_repair_cases.json").read_bytes())["evidence"]
    mapping = {}
    for name in ids:
        method = name.rsplit(".", 1)[-1]
        if ".test_r13_r1." in name and method.startswith("test_r1_archive_"):
            mapping[name] = HISTORY
        elif ".test_r13_seal." in name:
            mapping[name] = BEAT
        elif ".test_r13_repair." in name and method.startswith("test_evidence_"):
            change = data[method.removeprefix("test_evidence_")][1]
            mapping[name] = HISTORY if change in ("null-with-previous", "absent-with-previous") else BEAT
    for consumer, producer in mapping.items():
        if ids.index(producer) >= ids.index(consumer):
            raise ValueError("seed producer must precede " + consumer)
    return mapping


def seed_fingerprint(path):
    if not (path / "seal.json").is_file():
        raise ValueError("missing seed seal: " + path.name)
    files = {p.relative_to(path).as_posix(): digest(p.read_bytes())
             for p in sorted(path.rglob("*")) if p.is_file()}
    return digest(json.dumps(files, ensure_ascii=False, sort_keys=True).encode("utf8"))


class Observations(unittest.TestResult):
    def __init__(self, runs, dependencies):
        super().__init__()
        self.runs = runs
        self.dependencies = dependencies
        self.started = []
        self.finished = []
        self.outcomes = []
        self.produced = {}
        self.consumed = []
        self.diagnostics = []

    def startTest(self, test):
        name = test.id()
        if name in SEEDS and (self.runs / SEEDS[name]).exists():
            raise ValueError("seed already exists before producer: " + name)
        if name in self.dependencies:
            producer = self.dependencies[name]
            if producer not in self.produced:
                raise ValueError("no successful producer for " + name)
            identity = seed_fingerprint(self.runs / SEEDS[producer])
            if identity != self.produced[producer]["sha256"]:
                raise ValueError("seed changed before " + name)
            self.consumed.append({"consumer": name, "producer": producer, "sha256": identity})
        super().startTest(test)
        self.started.append(name)

    def stopTest(self, test):
        name = test.id()
        self.finished.append(name)
        if name in SEEDS:
            outcomes = [r["status"] for r in self.outcomes if r["id"] == name]
            if outcomes == ["PASS"]:
                path = self.runs / SEEDS[name]
                try:
                    self.produced[name] = {"path": SEEDS[name], "sha256": seed_fingerprint(path),
                                           "producer": name, "outcome": "PASS"}
                except (OSError, ValueError) as exc:
                    self.diagnostics.append(str(exc))
                    self.stop()
            else:
                self.diagnostics.append("seed producer did not pass: " + name)
                self.stop()
        super().stopTest(test)

    def observe(self, test, status, detail=None):
        row = {"id": test.id(), "status": status}
        if detail:
            row["detail"] = detail
        self.outcomes.append(row)

    def addSuccess(self, test):
        self.observe(test, "PASS")

    def addFailure(self, test, err):
        self.observe(test, "FAIL", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        self.observe(test, "ERROR", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        self.observe(test, "SKIP", reason)

    def addUnexpectedSuccess(self, test):
        self.observe(test, "UNEXPECTED_SUCCESS")

    def addExpectedFailure(self, test, err):
        self.observe(test, "EXPECTED_FAILURE", self._exc_info_to_string(err, test))

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.observe(test, "FAIL" if issubclass(err[0], test.failureException) else "ERROR",
                         str(subtest) + "\n" + self._exc_info_to_string(err, test))

    def report(self, expected):
        completed = set(self.finished)
        starts = Counter(self.started)
        statuses = Counter(r["status"] for r in self.outcomes)
        exact_success = self.outcomes == [{"id": n, "status": "PASS"} for n in expected]
        seed_ok = (not self.dependencies or
                   set(self.produced) == set(self.dependencies.values()) and
                   [r["consumer"] for r in self.consumed] == [n for n in expected if n in self.dependencies])
        return {"started": self.started, "finished": self.finished, "outcomes": self.outcomes,
                "counts": dict(statuses), "not_started": [n for n in expected if not starts[n]],
                "not_finished": [n for n in expected if n not in completed],
                "duplicate_starts": [n for n, count in starts.items() if count > 1],
                "unexpected_ids": sorted((set(starts) | completed) - set(expected)),
                "seed_producers": self.produced, "seed_consumers": self.consumed,
                "diagnostics": self.diagnostics, "order_matches": self.started == self.finished == expected,
                "complete": bool(expected) and self.started == self.finished == expected
                and exact_success and seed_ok and not self.diagnostics}


def configure(group, output, norm, inputs):
    if group != "unit1":
        if norm is None:
            raise ValueError("--norm is required for " + group)
        checked(norm, NORM_SHA, "protocol v8.3.20", inputs, 234925)
        os.environ["OBS_UNIT2_NORM"] = str(norm)
    for i in range(1, 6):
        os.environ["OBS_UNIT%d_OUTPUT" % i] = str(output / ("unit%d" % i))
    if group == "unit6":
        for name, expected in UNIT6_FILES.items():
            checked(MVP / name, expected, name, inputs)
        cases = "tests_unit6/r13_repair_cases.json"
        override = os.environ.get("R13_REPAIR_CASES")
        if override:
            checked(Path(override), UNIT6_FILES[cases], "R13_REPAIR_CASES override", inputs)
        os.environ["R13_REPAIR_CASES"] = str(MVP / cases)
        for name in ("R13_TEST_OUTPUT", "R13_REPAIR_SEEDS", "R13_R1_SEEDS"):
            os.environ[name] = str(output / "runs")
    os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    sys.dont_write_bytecode = True
    os.chdir(MVP)
    sys.path.insert(0, str(MVP))


def one_test(name, loader):
    suite = loader.loadTestsFromName(name)
    tests = list(suite)
    if (loader.errors or len(tests) != 1 or not isinstance(tests[0], unittest.TestCase)
            or tests[0].id() != name):
        raise ValueError("could not load exactly the named test: " + name + "\n" + "\n".join(loader.errors))
    return tests[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=SIZES)
    parser.add_argument("--output", required=True, type=Path, help="new directory outside the source tree")
    parser.add_argument("--norm", type=Path, help="external v8.3.20 protocol")
    args = parser.parse_args(argv)
    output = args.output.resolve()
    norm = args.norm.resolve() if args.norm is not None else None
    if output.is_relative_to(REPOSITORY):
        parser.error("output must be outside the source tree")
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.exit(2, "cannot create fresh output: " + str(exc) + "\n")
    expected = []
    inputs = {}
    runtime = runtime_info()
    result = Observations(output / "runs", {})
    try:
        expected = selected_ids(args.group, inputs)
        require_runtime(args.group, runtime)
        configure(args.group, output, norm, inputs)
        if args.group == "unit6":
            result.dependencies = seed_consumers(expected)
        loader = unittest.TestLoader()
        suite = unittest.TestSuite(one_test(n, loader) for n in expected)
        suite.run(result)
    except (Exception, KeyboardInterrupt) as exc:
        result.diagnostics.append(type(exc).__name__ + ": " + str(exc))
    report = dict(source_release=VERSION, group=args.group, runtime=runtime, expected=expected,
                  planned_count=SIZES[args.group], inputs=inputs, **result.report(expected))
    reportfile = output / "result.json"
    with reportfile.open("x", encoding="utf8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(("PASS" if report["complete"] else "INCOMPLETE"), reportfile)
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
