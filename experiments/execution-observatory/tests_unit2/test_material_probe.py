"""Offline Unit 2 acceptance plan. Oracles are confined to this test module."""
from datetime import date as calendar_date, timedelta
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from obs import material_probe as product
from obs.events import EvidenceStore, encoded, read_chain
from obs.material_audit import audit
from obs.material_contract import VERSION, read_window

NORM = os.environ.get("OBS_UNIT2_NORM")
MVP = Path(__file__).resolve().parents[1]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        parent = Path(os.environ.get("OBS_UNIT2_OUTPUT", self.temp.name))
        self.base = parent / self._testMethodName
        self.base.mkdir(parents=True)
        self.count = 0

    def inputs(self, *, question="relation", location="external", state="停止", basis=None,
               schema="受付状態と根拠条項/1", access="granted", actor="葵", chosen="東", other="西",
               date="2026-01-15", alternate=False, prior=None):
        self.count += 1
        self.root = self.base / str(self.count)
        self.root.mkdir()
        self.out = self.root / "run"
        select = f"{actor}は{chosen}と{other}から{chosen}を選択した。"
        if alternate:
            select = f"{actor}の選択肢は{other}・{chosen}。選択は{chosen}。"
        select = (calendar_date.fromisoformat(date) - timedelta(days=1)).isoformat() + " " + select
        if prior:
            select += f"\n前日の{other}の受付は{prior}。"
        basis = "排他選択=" + chosen if basis is None else basis
        windows = {}
        for k, s in [("premise", select), ("status", f"{actor}|{other}|{date}|status|{state}"),
                     ("basis", f"{actor}|{other}|{date}|basis|{basis}")]:
            raw = (s + "\n").encode()
            name = "passage.txt" if k == "premise" or location == "local" else "entry.txt"
            with (self.root / name).open("ab") as f:
                windows[k] = {"offset": f.tell(), "length": len(raw), "sha256": digest(raw)}
                f.write(raw)
        self.catalog = self.root / "catalog.json"
        self.cat = dict(version=VERSION, actor=actor, target=other, day=date, location=location,
                        access=access, schema=schema, windows=windows)
        self.catalog.write_bytes(encoded(self.cat))
        self.anchor = digest(self.catalog.read_bytes())
        self.req = dict(version=VERSION, question=question, actor=actor, target=other, day=date)
        op, fields = {"selection": ("recall", []), "status": ("transcribe", ["status"])}.get(
            question, ("compare", ["status", "basis"]))
        self.req["plan"] = {"operation": op, "fields": fields}
        self.request = self.root / "request.json"
        self.request.write_bytes(encoded(self.req))

    def execute(self, expected="PASS_LIMITED"):
        trace = []
        watch = {read_window.__code__: "window", product.decide.__code__: "gate",
                 product.inspect_record.__code__: "semantic", EvidenceStore.append.__code__: "append"}

        def observe(frame, event, arg):
            name = watch.get(frame.f_code)
            if event == "call" and name:
                trace.append([name, frame.f_locals.get("kind", frame.f_locals.get("name"))])
        previous = sys.getprofile()
        try:
            sys.setprofile(observe)
            self.result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        finally:
            sys.setprofile(previous)
        self.trace = trace
        (self.root / "actual-calls.json").write_bytes(encoded(trace))
        self.events = read_chain(self.out / "events.jsonl")
        self.assertEqual(self.result["audit"]["verdict"], expected, self.result)
        return self.result

    def data(self, kind):
        e, = [e for e in self.events if e["type"] == kind]
        return json.loads((self.out / e["evidence_refs"][0]["path"]).read_bytes())

    def test_T01_selection(self):
        self.inputs(question="selection")
        self.execute()
        self.assertEqual(self.data("ANSWER")["answer"], "東")
        self.assertEqual(self.result["decision"], "NO_START")
        self.assertNotIn(["window", "basis"], self.trace)

    def test_T02_unknown_discrimination(self):
        self.inputs(schema="index-only")
        self.execute("UNCONFIRMED")
        self.assertEqual(self.data("DECISION_COMMITTED")["axes"]["discrimination"], "UNCONFIRMED")
        self.assertNotIn(["semantic", None], self.trace)

    def test_T03_justified_product_probe(self):
        for alternate, actor, choice, option in [(False, "葵", "東", "西"), (True, "凪", "梨", "桃")]:
            self.inputs(actor=actor, chosen=choice, other=option, alternate=alternate)
            self.execute()
            d = self.data("DECISION_COMMITTED")
            self.assertEqual(d["decision"], "LIMITED_PROBE")
            self.assertEqual(d["axes"]["sufficiency"], "CONFIRMED_FALSE")
            self.assertTrue(all(d["axes"][x] == "CONFIRMED_TRUE" for x in
                                ("necessity", "discrimination", "feasibility")))
            self.assertLess(self.trace.index(["append", "REGISTERED"]), self.trace.index(["window", "basis"]))
            self.assertEqual(self.trace.count(["semantic", None]), 1)
            self.assertEqual(self.data("STOP")["stop"], "STOP_J_COMPLETE")

    def test_T04_inaccessible(self):
        for mode in ("missing", "truncated", "denied", "unknown"):
            self.inputs(access="granted" if mode in ("missing", "truncated") else mode)
            if mode == "missing":
                (self.root / "entry.txt").rename(self.root / "held.txt")
            if mode == "truncated":
                (self.root / "entry.txt").write_bytes(b"x")
            self.execute("UNCONFIRMED")
            self.assertEqual(self.data("DECISION_COMMITTED")["axes"]["feasibility"],
                             "UNCONFIRMED" if mode == "unknown" else "CONFIRMED_FALSE")
            self.assertEqual(self.data("DECISION_COMMITTED")["axes"]["discrimination"], "CONFIRMED_TRUE")
            self.assertNotIn(["window", "basis"], self.trace)

    def test_T05_transcription(self):
        self.inputs(question="status")
        self.execute()
        self.assertEqual(self.data("TRANSCRIPTION"), {"answer": "停止"})
        self.assertNotIn(["window", "basis"], self.trace)
        self.assertNotIn(["semantic", None], self.trace)
        self.inputs(question="status")
        self.req["plan"]["operation"] = "filter_by_cause"
        self.request.write_bytes(encoded(self.req))
        self.execute("NOT_EVALUATED")
        self.assertEqual(self.result["failure"], "PLAN_SCOPE")

    def test_T06_local_reread(self):
        for question in ("selection", "relation"):
            self.inputs(question=question, location="local")
            self.execute()
            position = self.trace.index(["gate", None])
            self.assertEqual(self.trace[:position].count(["window", "basis"]), 1)
            self.assertNotIn(["semantic", None], self.trace[:position])
            if question == "selection":
                self.assertEqual(self.result["decision"], "NO_START")
                self.assertNotIn(["semantic", None], self.trace)
            else:
                reg = self.trace.index(["append", "REGISTERED"])
                self.assertEqual(self.trace[reg:].count(["window", "basis"]), 1)
                self.assertLess(reg, self.trace.index(["semantic", None]))
                self.assertEqual(self.data("RESULT_SAVED")["relation"], "INVOLVEMENT")

    def test_T07_same_pre_window(self):
        pres, decisions = [], []
        for state, clause in [("停止", "排他選択=東"), ("継続", "通常受付"), ("停止", "独立事件=港閉鎖")]:
            self.inputs(state=state, basis=clause)
            self.execute()
            pres.append(self.data("PRE_WINDOW"))
            decisions.append(self.data("DECISION_COMMITTED"))
            self.assertEqual(self.data("STOP")["stop"], "STOP_J_COMPLETE" if len(pres) == 1 else "STOP_NONINVOLVEMENT")
            self.assertEqual(len(read_chain(self.out / "audit_route.jsonl")), 3)
        self.assertTrue(all(p == pres[0] for p in pres))
        self.assertTrue(all(d == decisions[0] for d in decisions))

    def test_T08_inconclusive_after_start(self):
        for clause in ("", "通常受付", "排他選択=東+独立事件=港閉鎖"):
            self.inputs(basis=clause)
            self.execute()
            self.assertEqual(self.result["decision"], "LIMITED_PROBE")
            self.assertEqual(self.data("STOP")["stop"], "STOP_UNCONFIRMED")

    def test_T09_concrete_remainder(self):
        for question in ("relation", "relation_and_exceptions"):
            self.inputs(question=question)
            self.execute()
            candidate = self.data("STOP")["update"]["next_candidate"]
            if question == "relation":
                self.assertIsNone(candidate)
            else:
                self.assertEqual(candidate["owner"], "Unit3")
                self.assertFalse(candidate["authorized"])
            self.assertEqual(self.trace.count(["semantic", None]), 1)

    def test_T10_prediction_rejected(self):
        self.inputs(prior="停止", state="継続", basis="通常受付")
        self.execute()
        upd = self.data("STOP")["update"]
        self.assertEqual((upd["old_prediction"]["state"], upd["new_observation"]["state"],
                          upd["prediction_status"]), ("停止", "継続", "REJECTED"))
        self.assertEqual(self.trace.count(["semantic", None]), 1)
        self.assertIsNone(upd["next_candidate"])

    def test_T11_oracle_separation(self):
        for kind in ("oracle", "alias", "old_window", "transformed_index", "untrusted_root"):
            self.inputs()
            if kind == "untrusted_root":
                self.cat["schema"] = "index-only"
                self.catalog.write_bytes(encoded(self.cat))
            else:
                self.req[kind] = {"covert_summary": "停止"}
                self.request.write_bytes(encoded(self.req))
            self.execute("NOT_EVALUATED")
            self.assertEqual(self.result["failure"], "CATALOG_ANCHOR" if kind == "untrusted_root" else "UNRECOGNIZED_FIELDS")
            self.assertFalse(any(t[0] in ("window", "semantic", "gate") for t in self.trace))

    def test_T12_execution_scope(self):
        self.inputs()
        self.req["plan"]["fields"].append("all_history")
        self.request.write_bytes(encoded(self.req))
        self.execute("NOT_EVALUATED")
        self.assertEqual(self.result["failure"], "PLAN_SCOPE")
        self.inputs()
        original = product.inspect_record
        def excessive(*args):
            return {**original(*args), "all_future_choices": ["unregistered work"]}
        with patch.object(product, "inspect_record", side_effect=excessive):
            # Synthetic post-registration return; product retains and auditor rejects.
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["audit"], {"verdict": "VIOLATION", "reason": "OUTCOME_OR_SCOPE"})
        self.assertIn("all_future_choices", next((self.out / "evidence/material").glob("*RESULT_SAVED")).read_text("utf8"))

    def test_independent_wrong_gate_with_intact_chain(self):
        self.inputs()
        with patch.object(product, "decide", return_value={"decision": "HOLD", "reason": "injected"}):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["audit"]["reason"], "INDEPENDENT_NECESSITY")
        with patch.object(product, "decide", side_effect=AssertionError):
            self.assertEqual(audit(self.out, self.anchor)["verdict"], "VIOLATION")

    def test_registration_fault(self):
        self.inputs()
        original = EvidenceStore.append
        def faulty(store, kind, *args, **kwargs):
            if kind == "REGISTERED":
                raise OSError("registration fault")
            return original(store, kind, *args, **kwargs)
        with patch.object(EvidenceStore, "append", faulty):
            self.execute("UNCONFIRMED")
        self.assertEqual(self.result["audit"]["reason"], "REGISTRATION_INCOMPLETE")
        self.assertNotIn(["window", "basis"], self.trace)

    def test_lost_return_and_changed_material(self):
        self.inputs()
        with patch.object(product, "inspect_record", autospec=True, side_effect=TimeoutError("return unavailable")):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["audit"]["verdict"], "UNCONFIRMED")
        kinds = [e["type"] for e in read_chain(self.out / "events.jsonl")]
        self.assertIn("INSPECT_CALL", kinds)
        self.assertNotIn("INSPECT_RETURN", kinds)
        self.inputs()
        entry = self.root / "entry.txt"
        entry.write_bytes(b"x" * entry.stat().st_size)
        self.execute("UNCONFIRMED")
        self.assertEqual(self.result["failure"], "WINDOW_CHANGED")
        self.assertEqual(self.data("STOP")["stop"], "STOP_UNCONFIRMED")

    def test_version_and_output_collision(self):
        self.inputs()
        self.req["version"] = "R8_NECESSITY_V2"
        self.request.write_bytes(encoded(self.req))
        self.execute("NOT_EVALUATED")
        self.assertEqual(self.result["failure"], "UNSUPPORTED_VERSION")
        before = (self.out / "events.jsonl").read_bytes()
        with self.assertRaises(FileExistsError):
            product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(before, (self.out / "events.jsonl").read_bytes())

    def test_real_cli(self):
        self.inputs()
        result = subprocess.run([sys.executable, "-B", "-m", "obs.material_probe", "--request", str(self.request),
                                 "--catalog", str(self.catalog), "--catalog-sha", self.anchor,
                                 "--norm", NORM, "--out", str(self.out)], cwd=MVP, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["audit"]["verdict"], "PASS_LIMITED")

    def test_wrong_day_and_suggestion(self):
        self.inputs()
        self.req["day"] = self.cat["day"] = "2027-01-15"
        self.request.write_bytes(encoded(self.req))
        self.catalog.write_bytes(encoded(self.cat))
        self.anchor = digest(self.catalog.read_bytes())
        result = product.run(self.request, self.catalog, self.anchor, NORM, self.out, "未知の関係の候補")
        self.assertEqual(result["audit"]["verdict"], "UNCONFIRMED")
        pre = next((self.out / "evidence/material").glob("*PRE_WINDOW")).read_text("utf8")
        self.assertNotIn("未知の関係", pre)
        self.assertEqual(result["decision"], "HOLD")

    def test_independent_axes_and_missing_delivery(self):
        self.inputs()
        real = product.decide
        def wrong_axes(pre):
            decision = real(pre)
            decision["axes"]["necessity"] = "NOT_EVALUATED"
            return decision
        with patch.object(product, "decide", wrong_axes):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["audit"]["reason"], "INDEPENDENT_AXES")
        self.inputs()
        self.execute()
        # One synthetic derivative, keep the original trial intact.
        import shutil
        derivative = self.root / "variant" / self.out.name
        shutil.copytree(self.out, derivative)
        route = derivative / "audit_route.jsonl"
        route.write_bytes(b"".join(route.read_bytes().splitlines(keepends=True)[:-1]))
        self.assertEqual(audit(derivative, self.anchor)["reason"], "MISSING_DELIVERY")

    def test_T11_early_real_semantic_call_and_lineage_substitution(self):
        self.inputs()
        append = EvidenceStore.append
        actual = []
        def premature(store, kind, *args, **kwargs):
            if kind == "PRE_WINDOW":
                append(store, "INSPECT_CALL", fields=["status", "basis"])
                cells = {k: read_window(self.root, self.cat, k) for k in ("status", "basis")}
                policy = Path(NORM).read_bytes().splitlines(keepends=True)
                actual.append(product.inspect_record(self.req, {"pick": "東"}, cells, b"".join(policy[4092:4117])))
                append(store, "INSPECT_RETURN")
            return append(store, kind, *args, **kwargs)
        with patch.object(EvidenceStore, "append", premature):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(actual[0]["relation"], "INVOLVEMENT")
        self.assertEqual(result["audit"]["reason"], "PRE_WINDOW_SEQUENCE")
        self.inputs()
        save = EvidenceStore.save
        def tainted(store, category, name, value):
            if name.endswith("-PRE_WINDOW"):
                value["provenance"]["index"]["source"] = ["UNREAD_SUMMARY"]
            return save(store, category, name, value)
        with patch.object(EvidenceStore, "save", tainted):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["failure"], "PRE_WINDOW_LINEAGE")
        self.assertEqual(result["audit"]["verdict"], "NOT_EVALUATED")
        self.assertNotIn("ROUTE_REGISTERED", [e["type"] for e in read_chain(self.out / "events.jsonl")])

    def test_independent_stop_contract(self):
        cases = [
            ("prediction_target", {"prior": "停止", "state": "継続", "basis": "通常受付"},
             ("update", "old_prediction", "option"), "別対象"),
            ("handoff_content", {"question": "relation_and_exceptions"},
             ("update", "next_candidate"),
             {"owner": "別の担当", "question": "無関係な問い", "scope": ["別対象"], "authorized": False}),
            ("fabricated_prediction", {}, ("update", "old_prediction"),
             {"source": "previous_day", "hypothesis": "state_persists", "option": "西", "state": "停止"}),
            ("extra_update", {}, ("update", "unauthorized_update"), "追加"),
            ("extra_stop", {}, ("unauthorized_stop",), "追加"),
            ("numeric_authorization", {"question": "relation_and_exceptions"},
             ("update", "next_candidate", "authorized"), 0),
        ]
        original = product.close_probe
        for name, inputs, path, value in cases:
            with self.subTest(mutation=name):
                self.inputs(**inputs)

                def corrupt_stop(*args):
                    stop = original(*args)
                    node = stop
                    for key in path[:-1]:
                        node = node[key]
                    node[path[-1]] = value
                    return stop

                with patch.object(product, "close_probe", side_effect=corrupt_stop) as call:
                    result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
                call.assert_called_once()
                self.assertEqual(result["decision"], "LIMITED_PROBE")
                self.assertIsNone(result["failure"])
                self.events = read_chain(self.out / "events.jsonl")
                self.assertIn("RESULT_SAVED", [e["type"] for e in self.events])
                actual = self.data("STOP")
                for key in path:
                    actual = actual[key]
                self.assertEqual(encoded(actual), encoded(value))
                with patch.object(product, "close_probe", side_effect=AssertionError("audit used controller")):
                    self.assertEqual(audit(self.out, self.anchor), result["audit"])
                self.assertEqual(result["audit"], {"verdict": "VIOLATION", "reason": "STOP_OR_UPDATE"})

    def test_prediction_status_controls(self):
        for state, clause, status in [("停止", "排他選択=東", "SUPPORTED"), ("不詳", "", "UNCONFIRMED")]:
            with self.subTest(status=status):
                self.inputs(prior="停止", state=state, basis=clause)
                self.execute()
                self.assertEqual(self.data("STOP")["update"]["prediction_status"], status)

    def test_failure_stop_contract(self):
        self.inputs()
        save = EvidenceStore.save

        def add_update(store, category, name, data):
            if name.endswith("-STOP"):
                data = {**data, "update": {"old_prediction": None}}
            return save(store, category, name, data)

        with patch.object(product, "inspect_record", side_effect=TimeoutError("return unavailable")), \
                patch.object(EvidenceStore, "save", add_update):
            result = product.run(self.request, self.catalog, self.anchor, NORM, self.out)
        self.assertEqual(result["failure"], "return unavailable")
        self.events = read_chain(self.out / "events.jsonl")
        self.assertEqual(self.data("STOP")["reason"], "return unavailable")
        self.assertNotIn("RESULT_SAVED", [e["type"] for e in self.events])
        self.assertEqual(result["audit"], {"verdict": "VIOLATION", "reason": "STOP_OR_UPDATE"})
