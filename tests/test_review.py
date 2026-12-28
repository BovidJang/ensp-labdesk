"""The only simulated component is the result of the local window."""
import io
import json
from http.client import HTTPConnection
import threading
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from ensp_labdesk import plan, review, review_ui, server
from ensp_labdesk.review_browser import ReviewServer


class ReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, ENSP_WORKSPACE=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.ref = self.submit()
        self.path = Path(self.ref["topo"])
        self.args = dict(topo_path=str(self.path), task_id=self.ref["taskId"])
        self.addCleanup(review.revoke, self.path)

    def submit(self):
        return server.plan_reference("draft.topo", "flowchart LR; A[路由] -->|GE0| B[交换机]", "方案", ["假设"], "要求")

    def request(self, response=b"approved", code=0):
        child = Mock(returncode=code, stdout=io.BytesIO(response), **{"poll.return_value": code})
        with patch.object(review, "launch", return_value=child) as launch:
            server.plan_review(**self.args)
        return child, launch

    def test_bare_confirmation_and_resume_are_denied(self):
        with self.assertRaises(plan.LabError) as exc:
            server.plan_confirm(**self.args, accepted=True)
        self.assertEqual(exc.exception.code, "REVIEW_REQUIRED")
        with self.assertRaises(plan.LabError):
            server.task_resume(**self.args, accepted=True)
        data = plan.read(self.path)
        data.update(confirmed=True, stage="confirmed")
        plan.store(self.path, data)
        with self.assertRaises(plan.LabError):
            server.topo_create(**self.args)
        self.assertFalse(self.path.exists())

    def test_pending_review_reused_and_cancelled(self):
        child = Mock(**{"poll.return_value": None})
        with patch.object(review, "launch", return_value=child) as launch:
            server.plan_review(**self.args)
            server.plan_review(**self.args)
            launch.assert_called_once()
            status = server.task_status(**self.args)
            self.assertEqual(status["reviewStatus"], "pending")
            self.assertTrue(status["mustStop"])
            with self.assertRaises(plan.LabError):
                server.plan_confirm(**self.args, accepted=True)
            server.plan_confirm(**self.args, accepted=False)
            child.kill.assert_called_once()
            self.assertFalse(server.task_status(**self.args)["confirmed"])

    def test_rejection_timeout_and_ui_error_leave_task_locked(self):
        for response, code in [(b"rejected", 0), (b"expired", 0), (b"approved", 1), (b"", 0)]:
            with self.subTest(response=response, code=code):
                with self.assertRaises(plan.LabError):
                    self.request(response, code)
                with self.assertRaises(plan.LabError):
                    server.plan_confirm(**self.args, accepted=True)
                self.assertFalse(self.path.exists())

    def test_only_exact_reviewed_content_is_approved(self):
        _, launch = self.request()
        self.assertEqual(launch.call_args.args[1]["mermaid"], self.ref["mermaid"])
        self.assertEqual(server.task_status(**self.args)["recommendedAction"], "plan_confirm")
        data = plan.read(self.path)
        data["assumptions"] = ["新条件"]
        plan.store(self.path, data)
        with self.assertRaises(plan.LabError):
            server.plan_confirm(**self.args, accepted=True)
        self.request()
        server.plan_confirm(**self.args, accepted=True)
        data = plan.read(self.path)
        data["mermaid"] = "graph LR; C"
        plan.store(self.path, data)
        with self.assertRaises(plan.LabError):
            server.topo_create(**self.args)

    def test_replacement_plan_does_not_inherit_approval(self):
        self.request()
        new = self.submit()
        with self.assertRaises(plan.LabError):
            server.plan_confirm(new["topo"], new["taskId"], True)
        with self.assertRaises(plan.LabError):
            server.plan_confirm(**self.args, accepted=True)

    def test_expiry_uses_server_clock(self):
        self.request()
        with patch.object(review.time, "monotonic", return_value=10**13), self.assertRaises(plan.LabError) as exc:
            server.plan_confirm(**self.args, accepted=True)
        self.assertEqual(exc.exception.code, "REVIEW_EXPIRED")

    def test_parser_keeps_all_connections_or_fails_closed(self):
        graph = review_ui.parse(self.ref["mermaid"] + " --- C")
        self.assertEqual(set(graph[1]), {"A", "B", "C"})
        self.assertEqual(graph[2][0], ("A", "B", "-->", "GE0"))
        self.assertEqual(len(review_ui.layout(graph)), 3)
        with self.assertRaises(ValueError):
            review_ui.parse("graph LR; A --- B; subgraph unsupported")

    def page_data(self, page):
        return json.loads(page.split('id="plan-data" type="application/json">', 1)[1].split('</script>', 1)[0])

    def test_offline_preview_is_read_only_and_local(self):
        target = Path(self.ref["previewHtml"])
        self.assertEqual(target.parent, self.path.parent)
        self.assertIn(target.name, self.ref["previewMarkdown"])
        self.assertIn("**组网方案**：方案", self.ref["previewMarkdown"])
        self.assertIn("- 假设", self.ref["previewMarkdown"])
        self.assertNotIn("```", self.ref["previewMarkdown"])
        page = target.read_text(encoding="utf8")
        data = self.page_data(page)
        self.assertFalse(data["interactive"])
        self.assertEqual(data["nodes"][0]["icon"], "router")
        self.assertEqual(data["nodes"][1]["icon"], "switch")
        self.assertEqual(data["links"][0]["caption"], "GE0")
        self.assertIn('id="decision" hidden', page)
        self.assertNotIn('<script src=', page)
        self.assertFalse(self.path.exists())
        self.assertEqual(server.task_status(**self.args)["previewHtml"], str(target))

    def test_refresh_only_rebuilds_the_missing_page(self):
        target = Path(self.ref["previewHtml"])
        original = target.read_bytes()
        saved = plan.plan_path(self.path).read_bytes()
        target.unlink()
        self.assertIsNone(server.task_status(**self.args)["previewHtml"])
        self.assertFalse(target.exists())
        with patch.object(review, "launch") as launch:
            state = server.task_status(**self.args, refresh_preview=True)
            launch.assert_not_called()
        self.assertEqual(state["reviewStatus"], "required")
        self.assertEqual(state["previewMarkdown"], self.ref["previewMarkdown"])
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(plan.plan_path(self.path).read_bytes(), saved)
        self.assertFalse(self.path.exists())

    def test_labelled_parallel_links_stay_with_their_ports_in_both_views(self):
        expected = {"devices": [{"name": n, "model": "AR2220"} for n in ("AR1", "AR2")],
                    "links": [{"left": "AR2", "right": "AR1", "leftPort": "G0/0/1", "rightPort": "G0/0/0"},
                              {"left": "AR1", "right": "AR2", "leftPort": "G0/0/2", "rightPort": "G0/0/2"}]}
        drawing = {"linkLabels": [{"caption": "主链路", "leftAddress": "10.0.0.2/30", "rightAddress": "10.0.0.1/30"},
                                  {"caption": "备用链路"}]}
        ref = server.plan_reference("draft.topo", "graph LR; AR1 --- AR2; AR2 --- AR1", "双链路", [], "要求", expected, drawing)
        offline = self.page_data(Path(ref["previewHtml"]).read_text(encoding="utf8"))
        live = self.page_data(review_ui.render(review.payload(self.path, plan.read(self.path)), interactive=True))
        self.assertEqual(offline["links"], live["links"])
        self.assertEqual(offline["drawing"], drawing)
        first, second = offline["links"]
        self.assertEqual((first["leftPort"], first["leftAddress"]), ("GE0/0/0", "10.0.0.1/30"))
        self.assertEqual((first["rightPort"], first["rightAddress"]), ("GE0/0/1", "10.0.0.2/30"))
        self.assertEqual((second["caption"], second["leftAddress"]), ("备用链路", ""))

    def test_bad_link_labels_cannot_replace_an_existing_preview(self):
        target = Path(self.ref["previewHtml"])
        original = target.read_bytes()
        expected = {"devices": [{"name": "A"}, {"name": "B"}], "links": [{"left": "A", "right": "B"}]}
        for labels in ([], [{"invalid": "text"}], [{"leftAddress": 1}], [{"caption": "different"}]):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                server.plan_reference("draft.topo", "graph LR; A ---|Trunk| B", "test", [], "test", expected,
                                      {"linkLabels": labels})
            self.assertEqual(target.read_bytes(), original)
            self.assertEqual(plan.read(self.path)["taskId"], self.ref["taskId"])

    def test_auto_layout_groups_terminals_under_their_switch(self):
        graph = review_ui.parse("flowchart TB; R; S1; S2; PC1; PC2; PC3; PC4; R --- S1; R --- S2; "
                                "S1 --- PC1; S2 --- PC2; S1 --- PC3; S2 --- PC4")
        pos = review_ui.layout(graph)
        self.assertLess(pos["PC3"][0], pos["PC2"][0])
        self.assertEqual(pos["S1"][0], (pos["PC1"][0] + pos["PC3"][0]) / 2)
        self.assertEqual(pos["S2"][0], (pos["PC2"][0] + pos["PC4"][0]) / 2)

    def test_layout_keeps_redundant_gateways_level_and_includes_disconnected_rings(self):
        graph = review_ui.parse("flowchart TB; A --- B --- C --- A; AR1 --- SW; AR2 --- SW; SW --- PC")
        pos = review_ui.layout(graph)
        self.assertEqual(pos["AR1"][1], pos["AR2"][1])
        self.assertLess(pos["AR1"][1], pos["SW"][1])
        self.assertLess(pos["SW"][1], pos["PC"][1])
        self.assertEqual(len(set(pos.values())), 7)

    def test_structured_preview_keeps_ports_addresses_and_groups(self):
        expected = {"devices": [{"name": "R1", "model": "AR2220", "x": 400, "y": 100},
                                {"name": "PC1", "model": "PC", "ip": "192.0.2.1", "mask": 24}],
                    "links": [{"left": "PC1", "right": "R1", "leftPort": "G0/0/0", "rightPort": "GE0/0/2"}]}
        drawing = {"title": "演示网", "notes": {"R1": "网关"},
                   "zones": [{"name": "VLAN 10", "members": ["PC1"], "subnet": "192.0.2.0/24"}]}
        ref = server.plan_reference("draft.topo", "", "示例", [], "要求", expected, drawing)
        page = Path(ref["previewHtml"]).read_text(encoding="utf8")
        data = self.page_data(page)
        self.assertEqual(data["title"], "演示网")
        self.assertEqual(data["nodes"][0]["x"], 400)
        self.assertEqual(data["nodes"][0]["note"], "网关")
        self.assertEqual(data["nodes"][1]["ip"], "192.0.2.1")
        self.assertEqual(data["links"][0]["leftPort"], "GE0/0/0")
        self.assertEqual(data["zones"], drawing["zones"])
        contents = review.payload(self.path, plan.read(self.path))
        contents["mermaid"] = "graph LR; R1 --- PC1"
        reversed_link = review_ui.scene(contents)["links"][0]
        self.assertEqual(reversed_link["leftPort"], "GE0/0/2")
        self.assertEqual(reversed_link["rightPort"], "GE0/0/0")

    def test_failed_revision_preserves_last_preview_and_plan(self):
        target = Path(self.ref["previewHtml"])
        before = target.read_bytes()
        with self.assertRaisesRegex(ValueError, "坐标重合"):
            server.plan_reference("draft.topo", "", "demo", [], "demo",
                                  expected={"devices": [{"name": n, "x": 100, "y": 100} for n in ("A", "B")],
                                            "links": []})
        with self.assertRaises(ValueError):
            server.plan_reference("draft.topo", "graph LR; A --- B", "demo", [], "demo",
                                  drawing={"zones": [{"name": "bad", "members": ["absent"]}]})
        with self.assertRaises(ValueError):
            server.plan_reference("draft.topo", "graph LR; A --- B", "demo", [], "demo",
                                  expected={"devices": [{"name": "A"}, {"name": "B"}], "links": []})
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(plan.read(self.path)["taskId"], self.ref["taskId"])

    def test_review_is_bound_to_drawing_and_regenerated_from_the_plan(self):
        target = Path(self.ref["previewHtml"])
        target.write_text("unrelated file", encoding="utf8")
        _, launch = self.request()
        self.assertIn('id="plan-data"', target.read_text(encoding="utf8"))
        live = review_ui.render(launch.call_args.args[1], interactive=True)
        self.assertTrue(self.page_data(live)["interactive"])
        data = plan.read(self.path)
        data["drawing"] = {"title": "changed"}
        plan.store(self.path, data)
        with self.assertRaises(plan.LabError):
            server.plan_confirm(**self.args, accepted=True)

    def test_markup_is_always_task_text(self):
        raw = "</script><b>test</b> & 提示"
        ref = server.plan_reference("draft.topo", "graph LR; A", raw, [], "要求")
        page = Path(ref["previewHtml"]).read_text(encoding="utf8")
        self.assertNotIn(raw, page)
        self.assertEqual(self.page_data(page)["summary"], raw)

    def test_loopback_page_and_explicit_rejection(self):
        with ReviewServer(b"mock preview") as viewer:
            thread = threading.Thread(target=viewer.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                def call(method, path, origin):
                    conn = HTTPConnection(viewer.host, timeout=3)
                    try:
                        conn.request(method, path, body=b"rejected" if method == "POST" else None,
                                     headers={"Origin": origin})
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()
                self.assertEqual(call("POST", viewer.route, viewer.origin)[0], 403)
                self.assertEqual(call("GET", "/", viewer.origin)[0], 404)
                self.assertEqual(call("GET", viewer.route, viewer.origin), (200, b"mock preview"))
                self.assertEqual(call("POST", viewer.route, "null")[0], 403)
                self.assertFalse(viewer.done.is_set())
                self.assertEqual(call("POST", viewer.route, viewer.origin)[0], 204)
                self.assertTrue(viewer.done.wait(1))
                self.assertEqual(viewer.decision, "rejected")
                self.assertEqual(call("GET", viewer.route, viewer.origin)[0], 404)
            finally:
                viewer.shutdown()
                thread.join()
