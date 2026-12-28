import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ensp_labdesk import topo
from ensp_labdesk.models import get_model


class TopoTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        env = mock.patch.dict(os.environ, ENSP_WORKSPACE=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_router_switch_pc_and_link(self):
        with self.subTest():
            path = self.tmp / "lab.topo"
            root = topo.create(path)
            topo.add_device(root, "AR2220", "R1")
            topo.add_device(root, "S5700", "LSW1")
            topo.add_device(root, "PC", "PC1", ip="192.168.1.10", mask="255.255.255.0", gateway="192.168.1.1")
            topo.add_device(root, "Server", "SRV1", ip="192.168.1.20", mask="255.255.255.0", gateway="192.168.1.1")
            link = topo.connect(root, "R1", "LSW1", "GE0/0/0", "GE0/0/1")
            topo.connect(root, "LSW1", "PC1", None, None)
            topo.save(path, root)

            self.assertEqual(link["leftInterface"], "GigabitEthernet0/0/0")
            self.assertEqual(link["rightInterface"], "GigabitEthernet0/0/1")
            loaded = topo.load(path)
            data = topo.inspect(loaded)
            ports = {item["name"]: item["consolePort"] for item in data["devices"]}
            self.assertEqual(ports["R1"], 2000)
            self.assertEqual(ports["LSW1"], 2001)
            self.assertEqual(ports["PC1"], 0)
            pc = next(item for item in data["devices"] if item["name"] == "PC1")
            self.assertIn("-simpc_ip 192.168.1.10", pc["settings"])
            server = next(item for item in data["devices"] if item["name"] == "SRV1")
            self.assertIn("-ipaddr 192.168.1.20", server["settings"])
            self.assertEqual(len(data["links"]), 2)

    def test_switch_port_numbers_start_at_one(self):
        model = get_model("S3700")
        self.assertEqual(model.port_by_token("Ethernet0/0/1").index, 0)
        self.assertEqual(model.port_by_token("GE0/0/1").index, 22)
        self.assertEqual(model.port_by_token("GE0/0/2").name, "GigabitEthernet0/0/2")

    def test_sta_cannot_be_cabled(self):
        with self.subTest():
            path = self.tmp / "wifi.topo"
            root = topo.create(path)
            topo.add_device(root, "STA", "STA1", ip="192.168.1.30", mask="255.255.255.0")
            topo.add_device(root, "AP6050", "AP1")
            with self.assertRaises(ValueError):
                topo.connect(root, "AP1", "STA1", None, None)

    def test_interface_shorthand_and_mask_prefix(self):
        model = get_model("AR2220")
        self.assertEqual(model.port_by_token("G0/0/1").name, "GigabitEthernet0/0/1")
        self.assertEqual(model.port_by_token("g0/0/2").index, 2)
        path = self.tmp / "mask.topo"
        root = topo.create(path)
        added = topo.add_device(root, "PC", "PC1", ip="192.168.1.10", mask="24", gateway="192.168.1.1")
        self.assertIn("-simpc_mask 255.255.255.0", added["settings"])
        with self.assertRaises(ValueError):
            topo.add_device(root, "PC", "PC2", ip="192.168.1.300", mask="24")
        with self.assertRaises(ValueError):
            topo.add_device(root, "PC", "PC3", ip="192.168.1.20", mask="255.0.255.0")

    def test_router_address_parameters_are_not_silently_ignored(self):
        path = self.tmp / "router-address.topo"
        root = topo.create(path)
        with self.assertRaisesRegex(ValueError, "不支持在建图时写入终端地址"):
            topo.add_device(root, "AR2220", "R1", ip="192.0.2.1", mask=24)

    def test_creation_rejects_unsupported_terminal_settings_before_adding_devices(self):
        root = topo.create(self.tmp / "terminals.topo")
        for model, field in (("STA", "dns1"), ("STA", "dns2"), ("Server", "dns2"), ("Client", "dns2"),
                             ("STA", "dhcp"), ("Server", "dhcp"), ("Client", "dhcp")):
            with self.subTest(model=model, field=field):
                with self.assertRaisesRegex(ValueError, field):
                    topo.add_device(root, model, model + field, **{field: True if field == "dhcp" else "192.0.2.1"})
        self.assertEqual(root.findall("./devices/dev"), [])

    def test_unknown_interface_is_rejected_with_available_ports(self):
        path = self.tmp / "serial.topo"
        root = topo.create(path)
        topo.add_device(root, "AR2220", "R1")
        topo.add_device(root, "AR2220", "R2")
        with self.assertRaises(ValueError) as caught:
            topo.connect(root, "R1", "R2", "Serial0/0/0", "GE0/0/0")
        self.assertIn("GE0/0/0", str(caught.exception))
        self.assertEqual(len(root.findall("./lines/line")), 0)


if __name__ == "__main__":
    unittest.main()
