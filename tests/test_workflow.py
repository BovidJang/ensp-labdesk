from ensp_labdesk import review
from tests.test_plan import approved_child
"""No eNSP, VM, network, mouse or real project is used by these regressions."""
import asyncio
import json
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from ensp_labdesk import console, editing, ensp_app, evidence, journal, plan, report, server, startup, storage, topo
from ensp_labdesk.privacy import redact


def page_data(page):
    return json.loads(page.split('id="plan-data" type="application/json">', 1)[1].split('</script>', 1)[0])


class IsolationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.replace_env = patch.dict(os.environ, ENSP_WORKSPACE=str(self.root), ENSP_HOME=str(self.root))
        self.replace_env.start()
        self.addCleanup(self.replace_env.stop)
        self.mock(ensp_app, "client_running", return_value=False)
        self.mock(subprocess, "Popen", side_effect=AssertionError("unexpected external command"))
        self.mock(console.socket, "create_connection", side_effect=AssertionError("unexpected network connection"))
        self.mock(console, "port_open", return_value=False)

    def mock(self, obj, key, **kwargs):
        p = patch.object(obj, key, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def start(self, expected=None, terminals=False):
        ref = server.plan_reference("demo.topo", "graph LR; A --- B", "demo", [], "demo", expected)
        self.path, self.key = Path(ref["topo"]), ref["taskId"]
        self.args = dict(topo_path=str(self.path), task_id=self.key)
        with patch.object(review, "launch", return_value=approved_child()):
            server.plan_review(**self.args)
        server.plan_confirm(**self.args, accepted=True)
        if not self.path.exists():
            server.topo_create(**self.args)
            server.topo_add_devices(**self.args, devices=[{"name": "A", "model": "PC" if terminals else "AR2220"},
                {"name": "B", "model": "PC", "ip": "192.0.2.2", "mask": 24, "dns1": "192.0.2.10", "dhcp": True}])
            server.topo_connect(**self.args, links=[{"left": "A", "right": "B"}])

    def live(self, terminals=False):
        self.window = {"hwnd": 1, "pid": 123, "title": "demo.topo"}
        self.mock(ensp_app, "reload_topo", return_value={"closed": {"closed": True}, "opened": {"opened": True, "windows": [self.window], "projectInTitle": True}})
        self.mock(ensp_app, "start_window", return_value=self.window)
        self.mock(server.ui_layout, "check_window")
        self.mock(ensp_app, "start_devices", return_value=dict(startMethod="uia", mouse=False, uia="invoked", buttonSource="uia", buttons={}))
        self.mock(startup, "ensp_log_sizes", return_value={})
        self.mock(startup, "ensp_log_hint", return_value="")
        self.mock(startup, "poweroff_clone", side_effect=AssertionError("unexpected VM operation"))
        self.wait = self.mock(server, "_wait_consoles", return_value=[{"name": "A", "port": 2000, "status": "ready"}])
        self.session = self.mock(console, "Console").return_value.__enter__.return_value
        self.session.run.return_value = "ok\n<A>"
        self.session.push.return_value = {"ok": True, "saved": True, "results": []}
        server.ensp_reload_topo(**self.args, confirm_close=True)
        result = server.ensp_start_devices(**self.args)
        self.assertTrue(result["ok"])
        return result

    def test_confirm_is_idempotent_and_existing_project_is_adopted(self):
        self.start()
        before = self.path.read_bytes()
        self.assertEqual(server.plan_confirm(**self.args, accepted=True)["stage"], "topology")
        self.start()
        self.assertEqual(before, self.path.read_bytes())
        self.assertTrue(server.topo_validate(**self.args)["ok"])
        with self.assertRaises(plan.LabError):
            server.topo_create(**self.args)

    def test_stale_resume_rekeys_and_rejects_old_id(self):
        self.start()
        self.live()
        journal.append(self.path, "exec", target="A", commands=[])
        with patch.object(server, "SERVER_RUN_ID", "other-run"):
            status = server.task_status(**self.args)
            self.assertFalse(status["confirmed"])
            self.assertEqual(status["recommendedAction"], "plan_review")
            with self.assertRaises(plan.LabError):
                server.task_resume(**self.args)
            with self.assertRaises(plan.LabError):
                server.task_resume(**self.args, accepted=True)
            with patch.object(review, "launch", return_value=approved_child()):
                server.plan_review(**self.args)
            new = server.task_resume(**self.args, accepted=True)
            self.assertNotEqual(new["taskId"], self.key)
            self.assertEqual(new["stage"], "topology")
            self.assertNotIn("window", plan.read(self.path))
            with self.assertRaises(plan.LabError):
                server.topo_validate(**self.args)
            self.assertIn("exec", [item["kind"] for item in journal.read(self.path)])

    def test_checkpoint_reset_rollback_and_integrity(self):
        self.start()
        before = self.path.read_bytes()
        with self.assertRaises(plan.LabError):
            server.task_reset(**self.args)
        point = server.task_reset(**self.args, confirm=True)["backup"]
        self.assertEqual(topo.inspect(topo.load(self.path))["devices"], [])
        server.task_rollback(**self.args, checkpoint_id=point["checkpointId"], confirm=True)
        self.assertEqual(self.path.read_bytes(), before)
        Path(point["file"]).write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            server.task_rollback(**self.args, checkpoint_id=point["checkpointId"], confirm=True)
        self.assertEqual(self.path.read_bytes(), before)

    def test_incremental_terminal_and_batch_atomicity(self):
        self.start()
        server.topo_set_terminal(**self.args, name="B", gateway="192.0.2.1")
        get = lambda: topo.find(topo.load(self.path), "B").get("settings")
        for key, value in (("ip", "192.0.2.2"), ("mask", "255.255.255.0"), ("dns1", "192.0.2.10"), ("dhcp_state", "1")):
            self.assertEqual(report._field(get(), "simpc_" + key), value)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            server.topo_set_terminals(**self.args, terminals=[{"name": "B", "dns1": ""}, {"name": "A", "ip": "invalid"}])
        self.assertEqual(self.path.read_bytes(), before)
        server.topo_set_terminals(**self.args, terminals=[{"name": "B", "dns1": "", "dhcp": False}])
        self.assertIn("-simpc_dns1 0.0.0.0", get())
        self.assertIn("-simpc_dhcp_state 0", get())

    def test_diff_layout_rename_and_remove(self):
        self.start()
        self.assertTrue(server.topo_diff(**self.args)["ok"])
        server.topo_update_device(**self.args, name="B", new_name="PC", x=250, y=120, terminal={"dhcp": False})
        self.assertEqual(server.topo_diff(**self.args)["extraDevices"], ["PC"])
        spec = {"devices": [{"name": "A"}, {"name": "PC", "mask": "24"}], "links": [{"left": "PC", "right": "A", "rightPort": "G0/0/0"}]}
        self.assertTrue(server.topo_diff(**self.args, expected=spec)["ok"])
        self.assertEqual(server.topo_auto_layout(**self.args)["moved"], 2)
        self.assertTrue(server.topo_validate(**self.args)["ok"])
        with self.assertRaises(plan.LabError):
            server.topo_remove_device(**self.args, name="A")
        self.assertEqual(server.topo_remove_device(**self.args, name="A", confirm=True)["removedLinks"], 1)
        self.assertEqual(server.topo_inspect(str(self.path))["links"], [])

    def test_parallel_links_require_endpoint(self):
        self.start()
        server.topo_add_devices(**self.args, devices=[{"name": "SW", "model": "S5700"}])
        server.topo_connect(**self.args, links=[{"left": "SW", "right": "A"}] * 2)
        with self.assertRaises(ValueError):
            server.topo_disconnect(**self.args, left="A", right="SW")
        server.topo_disconnect(**self.args, left="A", right="SW", right_port="G0/0/2")
        self.assertEqual(len(server.topo_inspect(str(self.path))["links"]), 2)

    def test_diff_and_verification_accept_the_same_port_indices_and_models_as_creation(self):
        expected = {"devices": [{"name": "A", "model": "ar2220", "x": "160"},
                                {"name": "B", "model": "pc"}],
                    "links": [{"left": "B", "leftPort": "0", "right": "A", "rightPort": "0"}]}
        self.start(expected=expected)
        preview = page_data(self.path.with_suffix(".preview.html").read_text(encoding="utf8"))
        self.assertEqual(preview["links"][0]["leftPort"], "GE0/0/0")
        self.assertTrue(server.topo_diff(**self.args)["ok"])
        self.live()
        self.assertTrue(server.lab_verify(**self.args, manual_results={"实验要求已核验": True})["ok"])
        expected["links"][0]["rightPort"] = "1"
        self.assertFalse(server.topo_diff(**self.args, expected=expected)["ok"])

    def test_conflicting_addresses_and_ports(self):
        self.start(terminals=True)
        server.topo_set_terminals(**self.args, terminals=[{"name": "B", "dhcp": False},
            {"name": "A", "ip": "192.0.2.2", "mask": 24, "gateway": "192.0.3.1"}])
        self.assertEqual(len(server.topo_validate(**self.args)["errors"]), 2)
        root = topo.load(self.path)
        root.find("./lines/line/interfacePair").set("tarIndex", "9")
        self.assertEqual(len(editing.validate(root)["errors"]), 3)

    def test_annotation_snapshot_and_preview(self):
        self.start()
        with self.assertRaises(plan.LabError):
            server.lab_snapshot(**self.args, screenshot=True)
        annotated = server.topo_add_label(**self.args, text="VLAN 10 & 20", x=160, y=200)
        self.assertNotIn("diagram", annotated)
        self.assertFalse(list(self.path.parent.glob("*.svg")))
        native = topo.load(self.path).find("./txttips/txttip")
        self.assertEqual(native.get("content"), "VLAN 10 & 20")
        self.assertEqual(native.get("left"), "160")
        exported = server.topo_add_label(**self.args, text="VLAN 10 & 20", x=160, y=200, export_svg=True)
        self.assertIn("&amp;", Path(exported["diagram"]).read_text(encoding="utf8"))
        self.assertEqual(len(topo.labels(topo.load(self.path))), 1)
        snap = server.lab_snapshot(**self.args)
        self.assertTrue(Path(snap["state"]).is_file())
        preview = server.report_preview(**self.args)
        self.assertIn("VLAN 10", preview["report"])
        self.assertFalse(self.path.with_suffix(".report.html").exists())
        self.assertIn(Path(snap["state"]).name, preview["report"])

    def test_terminal_only_requires_manual_evidence(self):
        self.start(terminals=True)
        result = self.live()
        self.wait.assert_not_called()
        self.assertFalse(result["allReady"])
        self.assertTrue(result["manualVerificationRequired"])
        pending = server.lab_verify(**self.args)
        self.assertFalse(pending["ok"])
        with self.assertRaises(plan.LabError):
            server.write_task_report(**self.args)
        incomplete = server.write_task_report(**self.args, accept_incomplete=True)
        self.assertFalse(incomplete["verified"])
        self.assertIn("未通过或尚未完成", Path(incomplete["report"]).read_text(encoding="utf8"))
        self.assertTrue(server.lab_verify(**self.args, manual_results={"终端连通性": True})["ok"])
        final = server.write_task_report(**self.args)
        self.assertEqual(final["stage"], "reported")
        self.assertTrue(Path(final["report"]).is_file())
        self.assertNotIn("diagram", final)
        self.assertIn("demo.report.html", final["reportLink"])
        self.assertEqual(final["format"], "html")
        self.assertFalse(list(self.path.parent.glob("*.md")))
        self.assertEqual(server.write_task_report(**self.args)["report"], final["report"])
        self.assertTrue(page_data(Path(final["report"]).read_text(encoding="utf8"))["report"]["verified"])
        self.assertEqual(server.task_status(**self.args)["reportLink"], final["reportLink"])
        server.topo_update_device(**self.args, name="A", x=111)
        self.assertNotIn("reportLink", server.task_status(**self.args))

    def test_report_retains_edits_but_not_live_evidence_across_rename_and_name_reuse(self):
        self.start()
        self.live()
        batch = ["interface GE0/0/0", "ip address 192.0.2.1 24", "quit", "ospf 1"]
        self.session.push.return_value = {"ok": True, "saved": True, "status": "saved",
                                          "results": [{"command": c, "ok": True, "output": ""} for c in batch]}
        server.device_push_config(**self.args, target="A", commands=batch)
        self.session.run.return_value = "0.00% packet loss\n<A>"
        server.device_probe(**self.args, target="A", ping="192.0.2.2")
        server.topo_update_device(**self.args, name="A", new_name="Core")
        server.topo_add_devices(**self.args, devices=[{"name": "A", "model": "AR2220"}])
        server.topo_set_terminal(**self.args, name="B", ip="192.0.2.3", dhcp=False)
        data = page_data(server.report_preview(**self.args)["report"])
        self.assertEqual(data["report"]["pings"], [])
        self.assertFalse(data["report"]["verified"])
        self.assertTrue(all(not n["addresses"] and not n["protocols"] for n in data["nodes"]))
        self.assertFalse(any(e["kind"] == "config" for e in journal.read(self.path)))
        events = data["report"]["events"]
        config, = [e for e in events if e["kind"] == "config"]
        self.assertTrue(config["historical"])
        self.assertEqual((config["target"], config["device"]), ("A", "Core"))
        self.assertEqual([cmd["command"] for cmd in config["commands"]], batch)
        self.assertIn({"field": "ip", "before": "192.0.2.2", "after": "192.0.2.3"}, events[-1]["fields"])
        self.assertNotIn('"id":', json.dumps(events))
        server.task_reset(**self.args, confirm=True)
        self.assertEqual(page_data(server.report_preview(**self.args)["report"])["report"]["events"], [])

    def test_switch_report_includes_physical_state_and_saved_vlan_without_ip(self):
        self.start()
        server.topo_add_devices(**self.args, devices=[{"name": "S1", "model": "S5700"}])
        server.topo_connect(**self.args, links=[{"left": "A", "right": "S1"}])
        console.port_open.side_effect = lambda port: port == 2001
        session = self.mock(console, "Console").return_value.__enter__.return_value
        session.run.side_effect = ["<S1>", "<S1>", "Vlanif1 unassigned down down\n<S1>",
            "interface GigabitEthernet0/0/1\n port default vlan 20\n#\n<S1>",
            "Interface PHY Protocol InUti OutUti inErrors outErrors\nGE0/0/1 *down down 0% 0% 0 0\n<S1>"]
        addresses, configs, states = server._read_running(self.path)
        data = page_data(report.compose(self.path, live_addresses=addresses, configurations=configs, states=states, problems=[]))
        link = data["links"][-1]
        self.assertEqual((link["rightState"], link["rightVlan"]), ("*down / down", "VLAN 20"))

    def test_failure_fix_then_invalidate_success(self):
        self.start()
        self.live()
        self.session.run.return_value = "100.00% packet loss\n<A>"
        failed = server.device_probe(**self.args, target="A", ping="192.0.2.2")
        self.assertFalse(failed["ok"])
        self.assertNotEqual(failed["stage"], "verified")
        self.assertTrue(server.device_push_config(**self.args, target="A", commands=["sysname A"])["ok"])
        self.assertNotEqual(server.device_probe(**self.args, target="A", checks=["interface"])["stage"], "verified")
        self.session.run.return_value = "0.00% packet loss\n<A>"
        self.assertEqual(server.device_probe(**self.args, target="A", ping="192.0.2.2")["stage"], "verified")
        self.assertEqual(server.device_push_config(**self.args, target="A", commands=["sysname A"])["stage"], "configured")
        self.assertEqual(page_data(server.report_preview(**self.args)["report"])["report"]["pings"], [])
        with self.assertRaises(plan.LabError):
            server.write_task_report(**self.args)

    def test_single_and_batch_verification_with_mandatory_checks(self):
        self.start(expected={"checks": [{"target": "A", "expect": {"interface": "up"}}], "manual": ["PC"]})
        self.live()
        self.session.run.return_value = "interface up\n<A>"
        self.assertTrue(server.device_verify(**self.args, target="A", expect={"interface": "up"})["ok"])
        self.assertFalse(server.lab_verify(**self.args)["ok"])
        done = server.lab_verify(**self.args, manual_results={"PC": True}, snapshot=True)
        self.assertTrue(done["ok"])
        self.assertEqual(done["stage"], "verified")
        self.assertTrue(Path(done["snapshot"]["diagram"]).exists())
        with patch.object(startup, "console_status", return_value="ready"):
            self.assertTrue(server.device_status_batch(**self.args)["allReady"])
        server.topo_update_device(**self.args, name="A", x=42)
        self.assertEqual(plan.read(self.path)["stage"], "topology")
        self.assertNotIn("window", plan.read(self.path))

    def test_saving_does_not_replay_commands(self):
        self.start()
        self.live()
        self.session.push.return_value = {"ok": False, "applied": True, "saved": False, "status": "save_failed", "results": []}
        result = server.device_push_config(**self.args, target="A", commands=["sysname A"])
        self.assertEqual(result["errorCode"], "SAVE_FAILED")
        self.session.save.return_value = {"ok": True, "saved": True}
        self.assertTrue(server.device_save_config(**self.args, target="A")["saved"])
        self.session.push.assert_called_once()

    def test_task_scoped_journal_tail_recovery(self):
        self.start()
        initial = len(journal.read(self.path))
        journal.append(self.path, "exec", commands=[])
        with journal.journal_path(self.path).open("ab") as stream:
            stream.write(b'{"partial": "\xef')
        self.assertEqual(len(journal.read(self.path)), initial + 1)
        journal.append(self.path, "start")
        self.assertEqual(len(journal.read(self.path)), initial + 2)
        self.start()
        self.assertEqual(journal.read(self.path), [])

    def test_rejected_address_and_old_success_are_not_shown(self):
        self.start()
        cmds = [{"command": "interface GE0/0/0", "ok": True},
                {"command": "ip address 192.0.2.1 24", "ok": True}, {"command": "ip address 192.0.2.7 24", "ok": False}]
        journal.append(self.path, "config", target="A", commands=cmds)
        self.assertEqual(report.addresses_from_records(journal.read(self.path))["A"], ["GE0/0/0 192.0.2.1/24"])
        body = report.compose(self.path, problems=[], live_addresses={"A": ["GE0/0/0 192.0.2.8/24"]})
        data = page_data(body)
        for text in (str(data["nodes"]), str(data["links"])):
            self.assertIn("192.0.2.8", text)
            self.assertNotIn("192.0.2.1/", text)
            self.assertNotIn("192.0.2.7", text)

    def test_redaction_before_persistence_and_export(self):
        self.start()
        marker = "NOT_REAL_TEST_MARKER"
        sensitive = "password " + marker
        journal.append(self.path, "config", target="A", commands=[{"command": sensitive, "ok": False, "output": sensitive}])
        body = report.compose(self.path, problems=[sensitive], configurations={"A": sensitive})
        self.assertNotIn(marker, body)
        self.assertNotIn(marker, journal.journal_path(self.path).read_text(encoding="utf8"))
        self.assertNotIn(marker, str(redact({"token": marker, "output": sensitive})))

    def test_atomic_failure_preserves_existing_plan(self):
        self.start()
        before = plan.plan_path(self.path).read_bytes()
        with patch.object(Path, "replace", side_effect=OSError("simulated")), self.assertRaises(OSError):
            storage.atomic_write(plan.plan_path(self.path), "x")
        self.assertEqual(plan.plan_path(self.path).read_bytes(), before)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_ownership_and_confirmation(self):
        self.start()
        self.live()
        with self.assertRaises(ValueError):
            server.device_exec(**self.args, target="2001", commands=["display vlan"])
        with self.assertRaises(ValueError):
            server.device_exec(**self.args, target="A", commands=["sysname A"])
        self.window["pid"] += 1
        with self.assertRaises(plan.LabError):
            server.device_exec(**self.args, target="A", commands=["display vlan"])
        self.session.run.assert_not_called()


    @unittest.skipUnless(os.name == "nt", "Win32 named mutex")
    def test_mutations_do_not_overlap_across_workers(self):
        self.start()
        def take(path):
            with storage.task_lock(path):
                return True
        with ThreadPoolExecutor(max_workers=1) as worker:
            with storage.task_lock(self.path):
                with self.assertRaises(BlockingIOError):
                    worker.submit(take, self.path).result(timeout=5)
                self.assertTrue(worker.submit(take, self.path.with_name("sibling.topo")).result(timeout=5))
            self.assertTrue(worker.submit(take, self.path).result(timeout=5))

    def test_unknown_project_needs_confirmation(self):
        self.start()
        self.live()
        ensp_app.reload_topo.return_value["opened"]["projectInTitle"] = False
        loaded = server.ensp_reload_topo(**self.args, confirm_close=True)
        self.assertTrue(loaded["requiresProjectConfirmation"])
        with self.assertRaises(plan.LabError):
            server.ensp_start_devices(**self.args)
        with self.assertRaises(plan.LabError):
            server.lab_snapshot(**self.args, screenshot=True, confirm_capture=True)
        self.assertTrue(server.ensp_start_devices(**self.args, confirm_project=True)["ok"])
        self.window["title"] = "eNSP - other-demo.topo"
        with self.assertRaises(plan.LabError):
            server.device_status_batch(**self.args)

    def test_auto_evidence_is_opt_in_and_only_uses_bound_window(self):
        self.start(terminals=True)
        self.live()
        with patch.object(evidence, "_png", return_value=b"test pixels") as pixels:
            args = {**self.args, "manual_results": {"终端连通性": True}, "snapshot": True}
            server.lab_verify(**args)
            pixels.assert_not_called()
            res = server.lab_verify(**args, confirm_capture=True)
            pixels.assert_called_once_with(self.window)
            self.assertEqual(Path(res["snapshot"]["screenshot"]).read_bytes(), b"test pixels")

    def test_failed_check_stays_failed_until_retested(self):
        self.start()
        self.live()
        self.session.run.return_value = "missing\n<A>"
        self.assertFalse(server.device_verify(**self.args, target="A", expect={"interface": "known"})["ok"])
        self.session.run.return_value = "0.00% packet loss\n<A>"
        result = server.device_probe(**self.args, target="A", ping="192.0.2.2")
        self.assertTrue(result["ok"])
        self.assertFalse(result["verification"]["passed"])
        self.session.run.return_value = "known\n<A>"
        self.assertEqual(server.device_verify(**self.args, target="A", expect={"interface": "known"})["stage"], "verified")

    def test_invalid_expected_does_not_replace_plan(self):
        self.start()
        invalid = [
            {"devices": [{"name": "R1", "model": "AR2220", "ip": "999.1.1.1"}]},
            {"devices": [{"name": "R1", "model": "AR2220"}, {"name": "R2", "model": "AR2220"}],
             "links": [{"left": "R1", "right": "R2", "leftPort": "Serial0/0/0"}]},
            {"devices": [{"name": "R1"}], "links": [{"left": "R1", "right": "R1"}]},
            {"manual": "oops"},
        ]
        for expected in invalid:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                server.plan_reference("demo.topo", "graph LR; A", "demo", [], "demo", expected=expected)
        self.assertEqual(plan.read(self.path)["taskId"], self.key)

    def test_topology_mutation_rolls_back_plan_when_topology_save_fails(self):
        self.start()
        before_topo = self.path.read_bytes()
        before_plan = plan.plan_path(self.path).read_bytes()
        with patch.object(topo, "save", side_effect=OSError("simulated save failure")), self.assertRaises(OSError):
            server.topo_add_label(**self.args, text="rollback", x=10, y=20)
        self.assertEqual(self.path.read_bytes(), before_topo)
        self.assertEqual(plan.plan_path(self.path).read_bytes(), before_plan)

    def test_stalled_or_truncated_journal_is_not_silently_accepted(self):
        self.start()
        journal.journal_path(self.path).write_bytes(b'broken\n{}\n')
        with self.assertRaisesRegex(ValueError, "第 1 行"):
            server.report_preview(**self.args)

    def test_empty_wait_is_immediate(self):
        with patch.object(server.time, "sleep") as sleep:
            self.assertEqual(server._wait_consoles([], 120), [])
        sleep.assert_not_called()

    def test_batch_reading_uses_only_the_latest_live_address(self):
        self.start()
        self.live()
        console.port_open.return_value = True
        self.session.run.side_effect = ["<A>", "<A>", "GE0/0/0 192.0.2.6/24 up up\n<A>", "config\n<A>"]
        preview = server.report_preview(**self.args, collect_live=True)
        self.assertIn("192.0.2.6/24", preview["report"])


    def test_external_topology_change_invalidates_runtime_before_any_console_io(self):
        self.start()
        self.live()
        root = topo.load(self.path)
        topo.find(root, "A").set("com_port", "2009")
        topo.save(self.path, root)
        with self.assertRaises(plan.LabError) as caught:
            server.device_exec(**self.args, target="A", commands=["display vlan"])
        self.assertEqual(caught.exception.code, "TOPOLOGY_CHANGED")
        self.assertEqual(plan.read(self.path)["stage"], "topology")
        self.session.run.assert_not_called()

    def test_status_does_not_offer_stale_verification_after_external_edit_or_deletion(self):
        self.start()
        self.live()
        self.assertTrue(server.lab_verify(**self.args, manual_results={"实验要求已核验": True}, snapshot=True)["ok"])
        server.write_task_report(**self.args, collect_live=False)
        before = plan.plan_path(self.path).read_bytes()
        root = topo.load(self.path)
        topo.find(root, "A").set("name", "New")
        topo.save(self.path, root)
        for stage, action in (("topology", "topo_validate"), ("confirmed", "topo_create")):
            if stage == "confirmed":
                self.path.unlink()
            with self.subTest(stage=stage):
                _, status = asyncio.run(server.mcp.call_tool("task_status", self.args))
                self.assertEqual((status["stage"], status["recommendedAction"]), (stage, action))
                self.assertIsNone(status["verification"])
                self.assertFalse(status["snapshots"])
                self.assertNotIn("reportLink", status)
                self.assertNotIn("write_task_report", status["allowedActions"])
                self.assertEqual(plan.plan_path(self.path).read_bytes(), before)

    def test_resume_after_external_replacement_drops_old_config_evidence(self):
        self.start()
        self.live()
        journal.append(self.path, "config", target="A", commands=["interface GE0/0/0", "ip address 192.0.2.1 24"])
        server.lab_snapshot(**self.args)
        root = topo.load(self.path)
        topo.find(root, "A").set("id", "new-id")
        root.find("./lines/line").set("srcDeviceID", "new-id")
        topo.save(self.path, root)
        with patch.object(server, "SERVER_RUN_ID", "next-run"):
            with patch.object(review, "launch", return_value=approved_child()):
                server.plan_review(**self.args)
            resumed = server.task_resume(**self.args, accepted=True)
            preview = server.report_preview(str(self.path), resumed["taskId"])
            self.assertNotIn("192.0.2.1/24", preview["report"])
            self.assertFalse(page_data(preview["report"])["report"]["snapshots"])

    def test_mcp_failure_fix_save_verify_report_and_redaction(self):
        self.start()
        self.live()
        marker = "TEST_ONLY_PLACEHOLDER"
        async def flow():
            async def call(tool, **kwargs):
                _, body = await server.mcp.call_tool(tool, {**self.args, **kwargs})
                self.assertNotIn(marker, str(body))
                return body
            self.session.run.return_value = "100.00% packet loss\n<A>"
            failed = await call("device_probe", target="A", ping="192.0.2.2")
            self.assertEqual(failed["errorCode"], "VERIFY_FAILED")
            self.assertIn("device_push_config", failed["allowedActions"])
            self.session.push.return_value = {"ok": False, "applied": True, "saved": False, "status": "save_failed",
                "results": [{"command": "sysname A", "output": "password " + marker, "ok": True}]}
            result = await call("device_push_config", target="A", commands=["sysname A"])
            self.assertEqual(result["recommendedAction"], "device_save_config")
            self.session.save.return_value = {"ok": True, "saved": True}
            self.session.run.return_value = "<A>"
            self.assertTrue((await call("device_save_config", target="A"))["ok"])
            self.session.run.return_value = "0.00% packet loss\n<A>"
            done = await call("lab_verify", checks=[{"target": "A", "ping": "192.0.2.2"}], snapshot=True)
            self.assertTrue(done["verification"]["passed"])
            self.assertEqual(done["recommendedAction"], "write_task_report")
            written = await call("write_task_report", problems=["password " + marker])
            self.assertTrue(written["verified"])
            self.assertEqual(written["stage"], "reported")
            self.assertNotIn(marker, Path(written["report"]).read_text(encoding="utf8"))
            self.assertNotIn(marker, journal.journal_path(self.path).read_text(encoding="utf8"))
        asyncio.run(flow())


class RuntimeTest(unittest.TestCase):
    def test_only_unique_owned_clone_is_touched(self):
        uid = "11111111-1111-4111-8111-111111111111"
        own = "AR_Clone_" + uid
        fixture = ["Office", "AR_Base", "Work_Clone_" + uid, "AR_Clone_" + uid.replace("1", "2"), own]
        rows = "\n".join(f'"{name}" {{placeholder}}' for name in fixture)
        self.assertEqual(startup.clone_names_from_text(rows), fixture[-2:])
        with patch.object(startup, "vbox_manage", return_value=Path("mock")), \
             patch.object(startup, "clone_vms", return_value=fixture), \
             patch.object(startup, "running_clones", side_effect=[fixture, ["Office"]]), \
             patch.object(startup, "_vbox", return_value=Mock(returncode=0)) as execute:
            result = startup.cleanup_clones([uid])
        self.assertEqual(result["poweredOff"], [own])
        self.assertEqual(result["removed"], [own])
        self.assertEqual([c.args[1] for c in execute.call_args_list], [own, own])

    def test_failed_poweroff_does_not_unregister_or_claim_success(self):
        uid = "11111111-1111-4111-8111-111111111111"
        own = "AR_Clone_" + uid
        with patch.object(startup, "vbox_manage", return_value=Path("mock")), \
             patch.object(startup, "clone_vms", return_value=[own]), \
             patch.object(startup, "running_clones", return_value=[own]), \
             patch.object(startup, "_vbox", return_value=Mock(returncode=1)) as execute:
            result = startup.cleanup_clones([uid], wait=0)
            self.assertEqual(result["failed"], [own])
            self.assertEqual(result["poweredOff"], [])
            self.assertEqual(result["removed"], [])
            execute.assert_called_once()
            self.assertFalse(startup.poweroff_clone(""))
            self.assertFalse(startup.poweroff_clone(uid))

    def test_running_without_window_not_loaded(self):
        with patch.object(ensp_app, "client_exe", return_value=Path(__file__)), \
             patch.object(ensp_app.subprocess, "Popen"), patch.object(ensp_app, "list_windows", return_value=[]), \
             patch.object(ensp_app, "client_running", return_value=True):
            self.assertFalse(ensp_app.open_topo(Path("mock.topo"), wait=0)["opened"])

    def test_no_second_instance_when_close_failed(self):
        with patch.object(topo, "load", return_value=Mock(**{"findall.return_value": []})), \
             patch.object(ensp_app, "client_exe", return_value=Path(__file__)), \
             patch.object(ensp_app, "close_client", return_value={"closed": False}), \
             patch.object(ensp_app, "open_topo") as opened:
            with self.assertRaises(RuntimeError):
                ensp_app.reload_topo(Path("demo.topo"))
            opened.assert_not_called()

    def test_no_silent_success(self):
        for chunks, expected in [(["", ""], "timeout"), (["<A>", "Error: rejected"], "rejected"),
                                 (["<A>", "[A]", ""], "timeout"), (["<A>", "[A]", "echo only"], "unknown"),
                                 (["<A>", "[A]", "[A]", "<A>", "Error: save failed"], "save_failed"),
                                 (["<A>", "[A]", "[A]", "<A>", ""], "save_unconfirmed")]:
            with self.subTest(expected=expected):
                cli = console.Console(0)
                cli.run = Mock(side_effect=chunks)
                cli._read = Mock(return_value="")
                result = cli.push(["sysname A"], save=True)
                self.assertFalse(result["ok"])
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["saved"])

    def test_incomplete_prompt_is_not_success(self):
        self.assertEqual(console.response_status("Confirm [Y/N]"), "unknown")
        cli = console.Console(0)
        cli.run = Mock(return_value="Not saved successfully.\n<R1>")
        self.assertFalse(cli.save()["saved"])

    def test_png_without_desktop_capture(self):
        frame = {"left": 0, "top": 0, "right": 2, "bottom": 1}
        with patch.object(server.ui_layout, "window_frame", return_value=frame), \
             patch.object(server.ui_layout, "_capture", return_value=b"\xff\x00\x00\x00" * 2), \
             patch.object(server.ui_layout, "check_window"):
            contents = evidence._png({"hwnd": 1, "pid": 2})
        self.assertEqual(contents[:8], b"\x89PNG\r\n\x1a\n")
