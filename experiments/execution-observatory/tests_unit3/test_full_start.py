"""Unit 3 product acceptance and separately identified fault controls (offline)."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from obs import full_audit as independent, full_start as product, material_probe
from obs.events import encoded
from obs.full_record import (VERSION, Journal, digest, history_key, init_history, parse)
from obs.material_contract import INDEX_SHA, POLICY_SHA
from tests_unit2 import test_material_probe as unit2_cases


class FullTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(os.environ.get("OBS_UNIT3_OUTPUT", temp.name)) / self._testMethodName
        self.base.mkdir(parents=True)
        self.hist = self.base / "history"
        init_history(self.hist)
        self.norm = Path(os.environ["OBS_UNIT2_NORM"])
        self.counter = 0
        self.prior = None
        self.evidence = []

    def direct(self, who="凪", item="入場札", role="係", target="門", day="2026-01-15", start="2026-01-14", end="2026-01-19"):
        self.dir = self.base / ("input" + str(self.counter))
        self.dir.mkdir()
        self.case = self.dir / "case.json"
        self.body = self.dir / "material.txt"
        self.body.write_text(f"保管|{role}|{item}|{start}|{end}\n提示|{target}|{item}|{day}|原本のみ", encoding="utf8", newline="\n")
        self.doc = {"version": VERSION, "question": "condition", "scope": [who, target, day],
                    "premise": f"選択預託|{who}|{role}|{item}|{start}\n期間保管|{item}|{role}\n原本提示|{target}|{item}",
                    "format": "custody/1", "edition": "初版", "payload_sha": digest(self.body.read_bytes()),
                    "prediction": None, "prior_sha": None, "continuation": "new"}

    def issue(self, question="relation_and_exceptions"):
        # Real Unit 2 product run followed by a separate, pre-receipt custody step.
        fixture = unit2_cases.MaterialTests()
        fixture.base, fixture.count = self.base / "u2", 0
        fixture.base.mkdir()
        fixture.inputs(actor="凪", question=question)
        res = material_probe.run(fixture.request, fixture.catalog, fixture.anchor, self.norm, fixture.out)
        self.assertEqual(res["audit"]["verdict"], "PASS_LIMITED")
        self.prior = self.base / "custody"
        sealed = self.prior / "sealed"
        shutil.copytree(fixture.out, sealed / "run")
        (sealed / "inputs").mkdir()
        for n in ("request.json", "catalog.json", "entry.txt", "passage.txt"):
            shutil.copyfile(fixture.root / n, sealed / "inputs" / n)
        manifest = {"run": "run", "files": {p.relative_to(sealed).as_posix(): digest(p.read_bytes())
                    for p in sorted(sealed.rglob("*")) if p.is_file()}, "catalog_sha": fixture.anchor,
                    "norm": POLICY_SHA, "index": INDEX_SHA}
        (self.prior / "receipt.json").write_bytes(encoded(manifest))
        self.receipt = digest(encoded(manifest))
        (self.base / "external-receipt.sha256").write_text(self.receipt, encoding="ascii")
        return fixture

    def waiver(self, start="2026-01-14", forecast=False):
        self.direct(target="西")
        self.doc.update(format="waiver/1", question="relation_and_exceptions", premise="免除条項|凪|西",
                        prior_sha=self.receipt)
        self.set_body(f"排他免除|凪|西|{start}|2026-01-20")
        if forecast:
            self.doc["prediction"] = {"source": "prior_period_note", "basis": "前期免除|凪|西|2026-01-01",
                                      "scope": self.doc["scope"], "recorded": "2026-01-01", "hypothesis": "waiver_applies"}

    def set_body(self, text):
        self.body.write_bytes(text.encode())
        self.doc["payload_sha"] = digest(self.body.read_bytes())

    def execute(self, label, verdict=None):
        self.counter += 1
        self.out = self.base / ("r" + str(self.counter))
        self.case.write_bytes(encoded(self.doc))
        self.anchor = digest(encoded(self.doc))
        # Freeze exactly what this invocation used, including envelopes reused by a negative control.
        (self.base / (self.out.name + "-case.json")).write_bytes(encoded(self.doc))
        trace = []
        watch = {product.evaluate.__code__: "evaluate", product.decide.__code__: "gate",
                 Journal.append.__code__: "event", product.read_material.__code__: "read"} if all(
                     hasattr(fn, "__code__") for fn in (product.evaluate, product.decide, product.read_material)) else {Journal.append.__code__: "event"}
        def profile(frame, event, arg):
            if event not in ("call", "return"):
                return
            if frame.f_code is Path.read_bytes.__code__ and frame.f_locals.get("self") == self.body:
                trace.append([event, "material_bytes"])
            name = watch.get(frame.f_code)
            if name:
                trace.append([event, name, frame.f_locals.get("kind")])
        old = sys.getprofile()
        sys.setprofile(profile)
        try:
            self.result = product.run(self.case, self.anchor, self.prior, self.norm, self.hist, self.out)
        finally:
            sys.setprofile(old)
        (self.base / (self.out.name + "-calls.json")).write_bytes(encoded(trace))
        self.trace = trace
        self.rows = independent.read_journal(self.out)
        self.values = {k: v for k, v, h in self.rows}
        self.evidence.append({"label": label, "run": self.out.name, "result": self.result})
        (self.base / "controls.json").write_bytes(encoded(self.evidence))
        if verdict is not None:
            self.assertEqual(self.result["audit"]["verdict"], verdict, self.result)
            self.assertEqual(self.verify()["verdict"], verdict)
        return self.result

    def verify(self):
        return independent.verify_saved(self.out, self.case, self.anchor, self.prior, self.norm, history_dir=self.hist)

    def positive_order(self):
        events = [["return", "gate", None], ["return", "event", "REGISTERED"],
                  ["return", "event", "ROUTE_BOUND"], ["return", "event", "PROCEDURE"],
                  ["call", "material_bytes"], ["call", "evaluate", None], ["return", "evaluate", None],
                  ["return", "event", "SAVED"], ["return", "event", "DELIVERED"]]
        indices = [self.trace.index(e) for e in events]
        self.assertEqual(indices, sorted(indices))
        self.assertEqual(self.trace.count(["call", "material_bytes"]), 1)

    def mutate(self, label, change):
        # A separate copy, same audit-unit name. Rebuild the complete chain and its internal links.
        original = self.out
        dest = self.base / ("mut-" + label) / original.name
        shutil.copytree(original, dest)
        rows = [parse(l) for l in (dest / "journal.jsonl").read_bytes().splitlines()]
        change(rows, dest)
        remap, previous, rebuilt = {}, "0" * 64, []
        for i, e in enumerate(rows, 1):
            before = e.pop("hash")
            if e["kind"] == "REGISTERED":
                link = e["value"]["decision"]
                e["value"]["decision"] = remap.get(link, link)
            if e["kind"] == "ROUTE_BOUND":
                e["value"] = remap.get(e["value"], e["value"])
            e.update(seq=i, prev=previous)
            previous = digest(encoded(e))
            remap[before] = previous
            rebuilt.append(encoded({**e, "hash": previous}))
        (dest / "journal.jsonl").write_bytes(b"\n".join(rebuilt) + b"\n")
        assessment = independent.verify_saved(dest, self.case, self.anchor, self.prior, self.norm, history_dir=self.hist, origin=original)
        (dest.parent / "audit.json").write_bytes(encoded(assessment))
        self.assertEqual(assessment["integrity"], "PASS", assessment)
        self.assertEqual(assessment["verdict"], "VIOLATION", assessment)
        return assessment["reason"]

    def test_F01(self):
        for label, args in [("direct-1", {}), ("direct-2", dict(who="澪", item="通行証", role="役", target="船",
                                day="2028-03-02", start="2028-03-01", end="2028-03-31"))]:
            self.direct(**args)
            self.execute(label, "PASS_LIMITED")
            self.positive_order()
            self.assertEqual(self.values["RETURN"]["condition"], "return_path_constrained")
            self.assertIsNone(self.values["RETURN"]["old_prediction"])
            self.assertEqual(self.result["j"], "satisfied")
            self.assertTrue(all(self.values["DECISION"][2][n] == "CONFIRMED_TRUE" for n in ("candidate", "full_necessity", "full_feasibility")))

    def test_F02(self):
        self.issue()
        self.waiver(forecast=True)
        self.execute("transition", "PASS_LIMITED")
        self.positive_order()
        self.assertEqual(self.values["RETURN"]["condition"], "waiver_applies")
        self.assertIs(self.values["PRE"]["pre"]["prior"]["stop"]["update"]["next_candidate"]["authorized"], False)
        self.assertEqual(digest((self.prior / "receipt.json").read_bytes()), self.receipt)
        for name, d in parse((self.prior / "receipt.json").read_bytes())["files"].items():
            self.assertEqual(digest((self.prior / "sealed" / name).read_bytes()), d)

    def test_F03(self):
        self.issue()
        before = []
        for label, start, status in [("in-window", "2026-01-14", "SUPPORTED"), ("out-of-window", "2026-01-17", "REJECTED")]:
            self.waiver(start, forecast=True)
            self.execute(label, "PASS_LIMITED")
            before.append((self.values["PRE"]["pre"], self.anchor))
            self.assertEqual(self.values["RETURN"]["prediction_status"], status)
            self.assertEqual(self.values["RETURN"]["old_prediction"]["source"], "prior_period_note")
        self.assertEqual(before[0][0], before[1][0])
        self.assertNotEqual(before[0][1], before[1][1])

    def test_F04(self):
        self.direct()
        orig = product.register
        def revoke(j, d):
            result = orig(j, d)
            self.body.rename(self.dir / "withheld.txt")
            return result
        with patch.object(product, "register", revoke):
            self.execute("post-loss", "UNCONFIRMED")
        self.assertIn("DELIVERED", self.values)
        self.assertEqual(self.values["STOP"]["stage"], "supply")
        self.assertEqual(self.result["j"], "held")

    def test_F05(self):
        for q, label in [("relation", "prior-complete"), ("relation_and_exceptions", "reduced-J")]:
            if self.counter:
                self.base = self.base / "reduced"
                self.base.mkdir()
            self.issue(q)
            self.waiver()
            self.doc["question"] = "relation"
            self.execute(label, "PASS_LIMITED")
            self.assertNotIn("REGISTERED", self.values)
            self.assertEqual(self.result["remainder"]["original_j"], "satisfied" if q == "relation" else "still_pending")

    def test_F06(self):
        self.direct()
        self.doc["question"] = "item"
        self.execute("document-name", "PASS_LIMITED")
        self.assertEqual(self.result["explicit_answer"], "入場札")
        self.assertNotIn("READ_REQUEST", self.values)

    def test_F07(self):
        self.direct()
        self.doc.update(format="index/1", question="relation", premise="受付索引|凪|門")
        self.assertEqual(self.execute("indexed", "UNCONFIRMED")["mode"], "LIMITED_CANDIDATE")
        self.body.rename(self.dir / "not-supplied")
        self.assertEqual(self.execute("unindexed", "UNCONFIRMED")["mode"], "HOLD")
        self.assertNotIn("REGISTERED", self.values)

    def test_F08(self):
        self.direct()
        self.body.rename(self.dir / "not-supplied")
        self.assertEqual(self.execute("pre-loss", "UNCONFIRMED")["reason"], "inaccessible")
        self.assertNotIn("REGISTERED", self.values)

    def test_F09(self):
        self.direct()
        for label, word in [("expect", "予測"), ("request", "要求")]:
            self.doc.update(format="note/1", premise=f"{word}|凪|門")
            self.assertEqual(self.execute(label, "UNCONFIRMED")["mode"], "HOLD")
            self.assertNotIn("CALL", self.values)

    def test_F10(self):
        self.direct()
        self.execute("first", "PASS_LIMITED")
        first_key = self.result["key"]
        self.assertEqual(self.execute("repeat", "PASS_LIMITED")["reason"], "sufficient_history")
        self.assertNotIn("REGISTERED", self.values)
        self.direct(end="2026-01-14")
        self.doc["edition"] = "改訂版"
        self.execute("revised", "PASS_LIMITED")
        self.assertEqual([r["key"] for r in self.values["PRE"]["earlier_operations"]], [first_key])
        self.assertEqual(self.values["RETURN"]["condition"], "no_period_constraint")
        self.positive_order()

    def test_F11(self):
        self.direct()
        real = product.register
        def interleave(j, decision):
            second = product.run(self.case, self.anchor, None, self.norm, self.hist, self.base / "concurrent")
            self.assertEqual((second["mode"], second["reason"]), ("HOLD", "processing"))
            raise OSError("registration interrupted")
        with patch.object(product, "register", interleave):
            self.execute("in-flight", "UNCONFIRMED")
        self.assertEqual(self.execute("abnormal", "UNCONFIRMED")["reason"], "abnormal")
        for flag in ("carry", "reentry"):
            self.doc["continuation"] = flag
            self.assertEqual(self.execute(flag, "UNCONFIRMED")["reason"], flag)
        self.doc["continuation"] = "new"
        self.hist = self.base / "uninitialized"
        self.assertEqual(self.execute("missing-history", "UNCONFIRMED")["reason"], "unknown")

    def test_F12(self):
        self.issue()
        self.waiver()
        sealed = self.prior / "sealed" / "run"
        chain = sealed / "events.jsonl"
        baseline = chain.read_bytes()
        events = [parse(l) for l in baseline.splitlines()]
        stop = next(e for e in events if e["type"] == "STOP")
        path = sealed / stop["evidence_refs"][0]["path"]
        original = path.read_bytes()
        for label in ("actor", "day", "false-to-zero", "true", "extra", "rechain", "missing"):
            path.write_bytes(original)
            chain.write_bytes(baseline)
            value = parse(original)
            candidate = value["update"]["next_candidate"]
            if label == "actor":
                candidate["scope"][0] = "澪"
            elif label == "day":
                candidate["scope"][2] = "2028-01-01"
            elif label in ("false-to-zero", "true"):
                candidate["authorized"] = 0 if label == "false-to-zero" else True
            elif label == "extra":
                candidate["extra"] = "open"
            elif label == "rechain":
                # A valid, rehashed events chain. Final event hash is not a custody anchor.
                evs = deepcopy(events)
                evs[-1]["actor"] = "substitute"
                del evs[-1]["event_hash"]
                evs[-1]["event_hash"] = digest(encoded(evs[-1]))
                chain.write_bytes(b"\n".join(encoded(e) for e in evs) + b"\n")
                from obs.material_audit import checked_chain
                checked_chain(sealed, "events.jsonl")
            else:
                path.rename(sealed.parent.parent / "missing-stop")
            if label not in ("rechain", "missing"):
                path.write_bytes(encoded(value))
            r = self.execute(label, "UNCONFIRMED")
            self.assertIn(r["failure"]["reason"], ("ANCHOR_MISMATCH", "PRIOR_SET"))
            self.assertNotIn("DECISION", self.values)

    def test_F13(self):
        self.direct()
        self.execute("positive-order", "PASS_LIMITED")
        self.positive_order()
        premature = Journal(self.base / "early")
        premature.append("PRE", self.values["PRE"])
        with self.assertRaisesRegex(ValueError, "EARLY_MATERIAL"):
            product.read_material(self.body, self.doc["payload_sha"], premature)
        self.assertEqual(self.mutate("early-read", lambda r, d: r.insert(1, deepcopy(next(x for x in r if x["kind"] == "READ_RETURN")))), "PRE_ORDER")
        self.doc["outcome"] = "return_path_constrained"
        self.assertEqual(self.execute("future-input", "UNCONFIRMED")["failure"]["reason"], "UNRECOGNIZED_FIELDS")

    def test_F14(self):
        self.direct()
        for label, q, false_decision in [("false-negative", "condition", ("NO_START", "explicit_item")),
                                         ("false-positive", "item", ("FULL_START", "unperformed_condition_relation"))]:
            self.doc["question"] = q
            self.case.write_bytes(encoded(self.doc))
            with patch.object(product, "decide", return_value=false_decision):
                self.execute(label, "VIOLATION")
                self.assertEqual(self.result["audit"]["reason"], "INDEPENDENT_NECESSITY")

    def test_F15(self):
        self.direct()
        self.execute("normal", "PASS_LIMITED")
        reason = self.mutate("missing", lambda r, d: r.pop(2))
        self.assertEqual(reason, "OPERATION_ORDER")
        def foreign(rows, dest):
            rows[2]["value"]["decision"] = "Unit2-prior-registration"
        self.assertEqual(self.mutate("foreign", foreign), "REGISTRATION")

    def test_F16(self):
        self.direct()
        self.execute("normal", "PASS_LIMITED")
        for label in ("quote", "overclaim", "prediction", "stop-extra", "type", "order"):
            def change(rows, dest):
                v = next(x for x in rows if x["kind"] == "RETURN")["value"]
                if label == "quote":
                    v["quotes"][0] += "X"
                elif label == "overclaim":
                    v["actual_future"] = "乗船不能"
                elif label == "prediction":
                    v["old_prediction"] = {"hypothesis": "waiver_applies"}
                elif label == "stop-extra":
                    next(x for x in rows if x["kind"] == "STOP")["value"]["extra"] = False
                elif label == "type":
                    v["old_prediction"] = 0
                else:
                    v["scope"].reverse()
            self.assertEqual(self.mutate(label, change), "STOP" if label == "stop-extra" else "OUTCOME")

    def test_F17(self):
        self.direct()
        self.execute("normal", "PASS_LIMITED")
        def missing(rows, dest):
            rows.pop()
        def wrong(rows, dest):
            next(e for e in rows if e["kind"] == "HANDOFF")["value"][-1] = "R13"
        def fake(rows, dest):
            next(e for e in rows if e["kind"] == "DELIVERED")["value"]["reason"] = "self-certified"
        self.assertEqual(self.mutate("missing", missing), "DELIVERY_SEQUENCE")
        self.assertEqual(self.mutate("wrong-target", wrong), "SOLID_AUDIT_TARGET")
        self.assertEqual(self.mutate("fake-close", fake), "FAKE_DELIVERY")

    def test_F18(self):
        for label, name, stage, missing in [("register", "register", "registration", "PROCEDURE"),
                                            ("supply", "read_material", "supply", "CALL"),
                                            ("return", "evaluate", "execute", "RETURN"),
                                            ("save", "save_outcome", "save", "SAVED")]:
            self.direct()
            self.hist = self.base / ("fault-history-" + label)
            init_history(self.hist)
            with patch.object(product, name, side_effect=OSError(label)):
                self.execute(label, "UNCONFIRMED")
            self.assertEqual(self.result["failure"]["stage"], stage)
            self.assertNotIn(missing, self.values)
            self.assertEqual("RETURN" in self.values, label == "save")
            self.assertFalse(self.result["closure"])

    def test_F19(self):
        self.direct()
        self.doc["scope"][-1] = "翌朝"
        self.execute("bad-date", "UNCONFIRMED")
        self.assertNotIn("REGISTERED", self.values)
        self.direct()
        self.set_body("保管|係|入場札|2026-01-14|2026-01-14\n" + self.body.read_text(encoding="utf8"))
        self.execute("conflicting", "PASS_LIMITED")
        self.assertEqual(self.values["RETURN"]["condition"], "UNCONFIRMED")
        self.assertEqual(self.result["j"], "held")
        self.direct(end="2026-01-14")
        self.execute("expired", "PASS_LIMITED")
        self.assertEqual(self.values["RETURN"]["condition"], "no_period_constraint")
