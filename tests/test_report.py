import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ensp_labdesk import console, report, server, startup, ui_layout


class ReportTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        env = mock.patch.dict(os.environ, ENSP_WORKSPACE=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def page_data(self, body):
        return json.loads(body.split('id="plan-data" type="application/json">', 1)[1].split('</script>', 1)[0])

    def test_toolbar_cluster_uses_the_compact_green_block(self):
        points = [(x, y) for x in range(300, 324) for y in range(50, 66)]
        points += [(x, 10) for x in range(0, 80)]
        center = ui_layout._compact_center(points)
        self.assertEqual(center, (311, 57))

    def test_hyper_v_log_explains_error_40(self):
        text = "VBoxManage.exe: error: Raw-mode is unavailable courtesy of Hyper-V. (VERR_SUPDRV_NO_RAW_MODE_HYPER_V_ROOT)"
        reason = startup.explain_vbox_log(text)
        self.assertIn("错误代码 40", reason)
        self.assertIn("Hyper-V", reason)

    def test_report_has_summary_and_interface_addresses(self):
        topo = self.tmp / "lab.topo"
        devices = [
            {"name": "AR1", "model": "AR2240", "settings": ""},
            {"name": "PC1", "model": "PC", "settings": "-simpc_ip 192.168.10.10 -simpc_mask 255.255.255.0 -simpc_gateway 192.168.10.1"},
        ]
        links = [{"left": "AR1", "leftInterface": "GigabitEthernet0/0/0", "right": "PC1", "rightInterface": "GigabitEthernet0/0/0"}]
        body = report.render(
            topo,
            devices,
            links,
            [{"kind": "config", "time": "2026-12-18T00:12:00", "target": "AR1", "saved": True, "commands": [
                {"command": "interface GigabitEthernet0/0/0.10", "ok": True},
                {"command": "ip address 192.168.10.1 255.255.255.0", "ok": True},
                {"command": "vlan batch 10 20", "ok": True},
            ]}],
            ["AR2 第一次停在加载"],
            live_addresses={"AR1": ["GigabitEthernet0/0/0.10 192.168.10.1/24"]},
        )
        data = self.page_data(body)
        self.assertTrue(body.startswith("<!doctype html>"))
        self.assertFalse(data["interactive"])
        self.assertNotIn('id="decision"', body)
        self.assertNotIn('fetch(', body)
        self.assertIn("connect-src 'none'", body)
        self.assertEqual(data["nodes"][0]["addresses"], ["GE0/0/0.10 192.168.10.1/24"])
        self.assertEqual(data["nodes"][1]["ip"], "192.168.10.10")
        self.assertNotIn("settings", data["nodes"][1])
        self.assertEqual(data["links"][0]["leftPort"], "GE0/0/0")
        self.assertEqual(data["report"]["problems"], ["AR2 第一次停在加载"])
        self.assertIn("vlan batch 10 20", str(data["report"]["events"]))

    def test_addresses_stay_with_target_when_sysname_is_pushed(self):
        body = report.render(
            self.tmp / "lab.topo",
            [{"name": "AR1", "model": "AR2220", "settings": ""}],
            [],
            [{"kind": "config", "time": "t", "target": "AR1", "saved": True, "commands": [
                {"command": "sysname R1", "ok": True},
                {"command": "interface GigabitEthernet0/0/0", "ok": True},
                {"command": "ip address 10.0.0.1 255.255.255.0", "ok": True},
            ]}],
            [],
        )
        node = self.page_data(body)["nodes"][0]
        self.assertEqual(node["name"], "AR1")
        self.assertEqual(node["addresses"], ["GE0/0/0 10.0.0.1/24"])

    def test_final_map_uses_actual_endpoints_and_live_data_not_planned_addresses(self):
        plan = {"drawing": {"zones": [{"name": "办公区", "members": ["R1", "Removed"]}],
                            "linkLabels": [{"caption": "线 1", "leftAddress": "203.0.113.10/24"},
                                           {"caption": "线 2"}]},
                "expected": {"links": [{"left": "R1", "right": "S1", "leftPort": f"G0/0/{i}"} for i in (0, 1)]}}
        devices = [{"name": "S1", "model": "S5700", "x": 81, "y": 90}, {"name": "R1", "model": "AR2220"}]
        links = [{"left": "S1", "leftInterface": f"GE0/0/{i+1}",
                  "right": "R1", "rightInterface": f"GigabitEthernet0/0/{i}"} for i in (1, 0)]
        model = report.build_model(self.tmp / "a.topo", devices, links, [], [], plan_data=plan,
                                   live_addresses={"R1": ["GE0/0/0 192.0.2.1/30", "InLoopBack0 127.0.0.1/8"]},
                                   configurations={"S1": "interface GigabitEthernet0/0/1\n port link-type access\n port default vlan 10\n#"},
                                   states={"R1": report.port_states("GE0/0/0 192.0.2.1/30 up up")})
        self.assertEqual(model["nodes"][0]["x"], 81)
        self.assertEqual(model["zones"][0]["members"], ["R1"])
        self.assertEqual([l["caption"] for l in model["links"]], ["线 2", "线 1"])
        self.assertNotIn("203.0.113.10", str(model))
        self.assertNotIn("127.0.0.1", str(model))
        active = model["links"][1]
        self.assertEqual(active["rightAddress"], "192.0.2.1/30")
        self.assertEqual(active["rightState"], "up / up")
        self.assertEqual(active["leftVlan"], "Access · VLAN 10")

    def test_empty_live_result_precedes_history_and_untrusted_text_is_not_markup(self):
        text = '</script><img src="invalid">'
        commands = [{"command": c, "ok": True} for c in ("interface GE0/0/0", "ip address 192.0.2.1 24")]
        commands.append({"command": "port default vlan 20", "ok": False, "output": text})
        page = report.render(self.tmp / "a.topo", [{"name": "R1", "model": "AR2220"}], [],
                             [{"kind": "config", "target": "R1", "commands": commands}], [text],
                             live_addresses={"R1": []}, configurations={"R1": "ospf 1\npassword DO_NOT_PUBLISH"})
        data = self.page_data(page)
        self.assertEqual(data["nodes"][0]["addresses"], [])
        self.assertEqual(data["nodes"][0]["protocols"], ["OSPF"])
        self.assertEqual(data["nodes"][0]["portVlans"], {})
        self.assertNotIn("DO_NOT_PUBLISH", page)
        self.assertNotIn(text, page)
        self.assertEqual(data["report"]["events"][0]["commands"][-1]["output"], text)

    def test_actual_config_and_failed_commands_are_separate(self):
        config = [{"command": "interface GE0/0/2", "ok": True},
                  {"command": "port link-type trunk", "ok": True},
                  {"command": "port trunk allow-pass vlan 10 20", "ok": True},
                  {"command": "port default vlan 999", "ok": False}]
        data = report.build_model(self.tmp / "a.topo", [{"name": "S1", "model": "S5700"}], [],
                                  [{"kind": "config", "target": "S1", "commands": config}], [])
        self.assertEqual(data["nodes"][0]["portVlans"]["ge0/0/2"], "Trunk · 允许 10 20")
        self.assertFalse(data["report"]["events"][0]["commands"][-1]["ok"])

    def test_final_map_matches_reviewed_caption_and_actual_interfaces(self):
        devices = [{"name": "R", "model": "AR2220"}, {"name": "S", "model": "S5700"}]
        plan = {"mermaid": "graph LR; S ---|骨干链路| R", "expected": {"devices": devices, "links": [
            {"left": "R", "right": "S", "leftPort": "0", "rightPort": "0"}]}}
        links = [{"left": "R", "leftInterface": "GigabitEthernet0/0/0", "right": "S", "rightInterface": "GE0/0/1"}]
        records = [{"kind": "config", "target": "R", "commands": [
            {"command": "interface GE0/0/0", "ok": True}, {"command": "ip address 192.0.2.5 30", "ok": True},
            {"command": "quit", "ok": True}, {"command": "ospf 1 router-id 1.1.1.1", "ok": True},
            {"command": "bgp 200", "ok": False}]}]
        args = (self.tmp / "a.topo", devices, links, records, [])
        fallback = report.build_model(*args, plan_data=plan)
        self.assertEqual(fallback["nodes"][0]["protocols"], ["OSPF"])
        self.assertEqual(fallback["links"][0]["caption"], "骨干链路")
        self.assertEqual(fallback["links"][0]["leftAddress"], "192.0.2.5/30")
        actual = report.build_model(*args, plan_data=plan, configurations={"R":
            "interface GigabitEthernet0/0/0\n ip address 192.0.2.1 255.255.255.252\n#\nisis 1\n#"})
        self.assertEqual(actual["nodes"][0]["protocols"], ["ISIS"])
        self.assertEqual(actual["nodes"][0]["addressSource"], "配置回读")
        self.assertEqual(actual["links"][0]["leftAddress"], "192.0.2.1/30")
        self.assertEqual(actual["links"][0]["leftState"], "")

    def test_report_does_not_attribute_a_removed_devices_config_to_its_replacement(self):
        records = [{"kind": "config", "target": "A", "historical": True, "commands": ["ospf 1"]},
                   {"kind": "topology", "changes": [
                       {"id": "old", "target": "A", "action": "移除设备", "fields": [{"field": "name", "before": "A"}]},
                       {"id": "new", "target": "A", "action": "新增设备", "fields": [{"field": "name", "after": "A"}]}]},
                   {"kind": "probe", "target": "A", "ping": "192.0.2.1", "errorCode": "DEVICE_IO", "reachable": False}]
        model = report.build_model(self.tmp / "a.topo", [{"name": "A"}], [], records, [], ids={"new": "A"})
        self.assertEqual([e["device"] for e in model["report"]["events"]], [None, None, "A", "A"])
        self.assertFalse(model["nodes"][0]["protocols"])
        self.assertIsNone(model["report"]["pings"][0]["reachable"])

    def test_diagram_node_ids_do_not_collide(self):
        devices = [
            {"name": "R-1", "model": "AR2220", "settings": ""},
            {"name": "R_1", "model": "AR2220", "settings": ""},
            {"name": "路由器1", "model": "AR2220", "settings": ""},
            {"name": "交换机1", "model": "S5700", "settings": ""},
        ]
        links = [{"left": "R-1", "leftInterface": "GigabitEthernet0/0/0", "right": "交换机1", "rightInterface": "GigabitEthernet0/0/1"}]
        data = self.page_data(report.render(self.tmp / "lab.topo", devices, links, [], []))
        self.assertEqual([d["name"] for d in data["nodes"]], [d["name"] for d in devices])
        self.assertEqual(data["links"][0]["left"], "R-1")
        self.assertEqual(data["links"][0]["right"], "交换机1")

    def test_sta_address_is_read_from_settings(self):
        settings = " -simsta_ip 192.168.1.30  -simsta_mask 255.255.255.0  -simsta_gateway 192.168.1.1  -simsta_mac 54-89-98-00-00-01 "
        data = report.terminal_address(settings)
        self.assertEqual(data["ip"], "192.168.1.30")
        self.assertEqual(data["text"], "192.168.1.30/24")

    def test_checks_without_ping_are_not_reported_as_passed(self):
        body = report.render(
            self.tmp / "lab.topo",
            [{"name": "AR1", "model": "AR2220", "settings": ""}],
            [],
            [{"kind": "probe", "time": "t", "target": "AR1", "ping": "", "checks": ["interface"], "reachable": None}],
            [],
        )
        evidence = self.page_data(body)["report"]
        self.assertEqual(evidence["pings"], [])
        self.assertFalse(evidence["verified"])
        self.assertEqual(evidence["events"][0]["checks"], ["interface"])

    def test_only_zero_packet_loss_counts_as_reachable(self):
        self.assertTrue(server._ZERO_LOSS.search(" 5 packet(s) transmitted, 5 received, 0.00% packet loss"))
        self.assertTrue(server._ZERO_LOSS.search(" 0.0% packet loss"))
        self.assertFalse(server._ZERO_LOSS.search(" 100.00% packet loss"))
        self.assertFalse(server._ZERO_LOSS.search(" 50.00% packet loss"))
        self.assertTrue(server._is_partial_loss(" 3 packet(s) transmitted, 2 received, 33.33% packet loss"))
        self.assertFalse(server._is_partial_loss(" 0.00% packet loss"))
        self.assertFalse(server._is_partial_loss(" 100.00% packet loss"))

    def test_probe_retries_partial_loss_ping(self):
        class _PingConsole:
            calls = []
            replies = ["3 packet(s) transmitted, 2 received, 33.33% packet loss\n<R1>", "3 packet(s) transmitted, 3 received, 0.00% packet loss\n<R1>"]

            def __init__(self, port):
                self.port = port

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def run(self, command, wait=4):
                self.calls.append(command)
                return self.replies.pop(0)

        with mock.patch.object(server.console, "Console", _PingConsole), \
                mock.patch.object(server, "_path", return_value=self.tmp / "lab.topo"), \
                mock.patch.object(server, "_port_for", return_value=2000), \
                mock.patch.object(server.journal, "append"):
            with mock.patch.object(server.plan, "require_stage", return_value={"stage": "started"}), \
                    mock.patch.object(server.plan, "advance_stage"):
                result = server.device_probe("lab.topo", "R1", "task-1", ping="192.168.20.10")
        self.assertTrue(result["reachable"])
        self.assertEqual(len(result["outputs"]), 2)
        self.assertIn("重试", result["outputs"][1]["command"])
        self.assertEqual(_PingConsole.calls, ["ping -c 3 192.168.20.10", "ping -c 3 192.168.20.10"])

    def test_report_summary_uses_latest_probe_per_target(self):
        devices = [{"name": "AR1", "model": "AR2220", "settings": ""}]
        records = [
            {"kind": "probe", "time": "t1", "target": "AR1", "ping": "192.168.20.10", "checks": [], "reachable": False},
            {"kind": "probe", "time": "t2", "target": "AR1", "ping": "192.168.20.10", "checks": [], "reachable": True},
        ]
        body = report.render(self.tmp / "lab.topo", devices, [], records, [])
        self.assertTrue(self.page_data(body)["report"]["pings"][0]["reachable"])
        records[1]["reachable"] = False
        body = report.render(self.tmp / "lab.topo", devices, [], records, [])
        self.assertFalse(self.page_data(body)["report"]["pings"][0]["reachable"])

    def test_cidr_handles_any_mask(self):
        self.assertEqual(report._cidr("192.168.1.1", "255.255.255.224"), "192.168.1.1/27")
        self.assertEqual(report._cidr("10.0.0.1", "30"), "10.0.0.1/30")

    def test_push_rejects_view_commands_but_exec_allows_them(self):
        with self.assertRaises(ValueError):
            server._check_commands(["system-view"], forbid_view=True)
        with self.assertRaises(ValueError):
            server._check_commands(["return"], forbid_view=True)
        server._check_commands(["return"])

    def test_layout_ignores_corrupt_file_and_tracks_frame(self):
        workspace = self.tmp / "ws"
        workspace.mkdir(parents=True)
        (workspace / ui_layout.LAYOUT_NAME).write_text("{broken", encoding="utf-8")
        self.assertEqual(ui_layout.load_buttons(workspace), {})
        frame = {"clientWidth": 1600, "clientHeight": 900}
        ui_layout.save_buttons(workspace, {"start_devices": {"x": 10, "y": 20}}, frame)
        layout = ui_layout.load_layout(workspace)
        self.assertEqual(layout["buttons"]["start_devices"], {"x": 10, "y": 20})
        self.assertTrue(ui_layout._same_frame(layout["frame"], frame))
        self.assertFalse(ui_layout._same_frame(layout["frame"], {"clientWidth": 1280, "clientHeight": 720}))


class _FakeConsole(console.Console):
    def __init__(self, chunks):
        super().__init__(port=0)
        self.chunks = list(chunks)
        self.sent = []

    def _send(self, command):
        self.sent.append(command)

    def _read(self, wait):
        return self.chunks.pop(0) if self.chunks else ""


class ConsoleTest(unittest.TestCase):
    def test_run_keeps_paging_until_no_more_prompt(self):
        fake = _FakeConsole([
            "<R1>display current\n  ---- More ----",
            "page 2\n  ---- More ----",
            "page 3\n<R1>",
        ])
        output = fake.run("display current")
        self.assertEqual(fake.sent, ["display current", " ", " "])
        self.assertIn("page 3", output)

    def test_run_stops_when_page_has_no_more_marker(self):
        fake = _FakeConsole(["<R1>display vlan\nVLAN ID: 1\n<R1>"])
        fake.run("display vlan")
        self.assertEqual(fake.sent, ["display vlan"])

    def test_push_save_waits_for_confirmation_result(self):
        fake = _FakeConsole([
            "<R1>",
            "Enter system view\n[R1]",
            "[R1]sysname R1\n[R1]",
            "<R1>",
            "The current configuration will be written to the device.\nAre you sure to continue?[Y/N]:",
            "Now saving the current configuration to the slot 0.\nSave the configuration successfully.\n<R1>",
        ])
        result = fake.push(["sysname R1"], save=True)
        self.assertTrue(result["saved"])
        self.assertEqual(fake.sent, ["return", "system-view", "sysname R1", "return", "save", "Y"])

    def test_push_save_answers_filename_prompt(self):
        fake = _FakeConsole([
            "<SW1>",
            "Enter system view\n[SW1]",
            "[SW1]vlan 10\n[SW1]",
            "<SW1>",
            "The current configuration will be written to the device.\nAre you sure to continue?[Y/N]",
            "Y\nInfo: Please input the file name ( *.cfg, *.zip ) [vrpcfg.zip]:",
            "Now saving...\nSave the configuration successfully.\n<SW1>",
        ])
        result = fake.push(["vlan 10"], save=True)
        self.assertTrue(result["saved"])
        self.assertEqual(fake.sent, ["return", "system-view", "vlan 10", "return", "save", "Y", ""])

    def test_push_save_answers_second_confirmation(self):
        fake = _FakeConsole([
            "<FW1>",
            "Enter system view\n[FW1]",
            "[FW1]sysname FW1\n[FW1]",
            "<FW1>",
            "Are you sure to continue?[Y/N]",
            "Y\nDo you want to synchronically save the configuration to the startup saved-configuration file on peer device?[Y/N]:",
            "Y\nNow saving...\nSave the configuration successfully.\n<FW1>",
        ])
        result = fake.push(["sysname FW1"], save=True)
        self.assertTrue(result["saved"])
        self.assertEqual(fake.sent[-3:], ["save", "Y", "Y"])


if __name__ == "__main__":
    unittest.main()
