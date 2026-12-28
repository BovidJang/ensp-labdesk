import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from ensp_labdesk import startup


class StartupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        env = mock.patch.dict(os.environ, ENSP_WORKSPACE=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_clone_names_from_text(self):
        text = (
            '"AR_Base" {1a1df7a2-1331-4118-ab10-d8bb03a316f4}\n'
            '"AR_Clone_379D3568-1E76-4803-ACBF-F4788523542A" {7250a6d7-a145-4538-855c-55ac205095ae}\n'
            '"WLAN_AP_Clone_1867A79D-BC07-4B28-AFD5-831AD048B590" {428a4d83-5582-4b5f-97ef-d50042f15cc8}\n'
            '"DC-2" {5018ef41-d2c7-44d9-85d8-c72bae86180b}\n'
        )
        names = startup.clone_names_from_text(text)
        self.assertEqual(names, [
            "AR_Clone_379D3568-1E76-4803-ACBF-F4788523542A",
            "WLAN_AP_Clone_1867A79D-BC07-4B28-AFD5-831AD048B590",
        ])

    def test_explain_vbox_log(self):
        self.assertIn("Hyper-V", startup.explain_vbox_log("Raw-mode is unavailable courtesy of Hyper-V"))
        self.assertIn("VBoxManage.exe: error: boom", startup.explain_vbox_log("x\nVBoxManage.exe: error: boom\n"))
        self.assertEqual(startup.explain_vbox_log("nothing wrong"), "")

    def test_ensp_log_hint_only_reads_new_lines(self):
        day = time.strftime("%Y-%m-%d")
        path = self.tmp / f"VBoxServer_{day}.log"
        path.write_text("old\n", encoding="gbk")
        sizes = startup.ensp_log_sizes(self.tmp)
        self.assertEqual(startup.ensp_log_hint(sizes, self.tmp), "")
        with path.open("a", encoding="gbk") as handle:
            handle.write("[ERROR]00:29:31 CAgentStaticCfgProcess::Startup - Failed to create pipe: 2.\n")
        hint = startup.ensp_log_hint(sizes, self.tmp)
        self.assertIn("Failed to create pipe", hint)
        self.assertEqual(startup.ensp_log_hint(startup.ensp_log_sizes(self.tmp), self.tmp), "")

    def test_ensp_log_hint_resource_upload(self):
        day = time.strftime("%Y-%m-%d")
        (self.tmp / f"Conserver_{day}.log").write_text("[ERROR] Failed to upload resource cfg file.\n", encoding="gbk")
        hint = startup.ensp_log_hint({}, self.tmp)
        self.assertIn("错误代码 40", hint)


if __name__ == "__main__":
    unittest.main()
