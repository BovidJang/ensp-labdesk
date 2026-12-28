from ensp_labdesk import review
from tests.test_plan import approved_child
import ctypes
import os
import subprocess
import tempfile
import unittest
from ctypes import wintypes
from pathlib import Path
from unittest import mock

from ensp_labdesk import ensp_app, journal, server, startup, ui_automation, ui_layout


WINDOW = {"hwnd": 123, "pid": 321, "title": "eNSP_Client"}
FRAME = {"left": 240, "top": 135, "right": 1680, "bottom": 945,
         "clientWidth": 1440, "clientHeight": 721, "clientTop": 89}
BUTTONS = {"start_devices": {"x": 661, "y": 56}}


class StartTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name)
        env = mock.patch.dict(os.environ, ENSP_START_XY="", ENSP_HOME=temp.name, ENSP_WORKSPACE=temp.name)
        env.start()
        self.addCleanup(env.stop)
        # No global input, focus or window-management APIs are available to either backend.
        self.win = mock.Mock(spec_set=["GetWindowThreadProcessId", "IsWindowVisible", "IsIconic",
                                      "IsWindowEnabled", "IsHungAppWindow", "PostMessageW"])

        def owner(hwnd, ptr):
            ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD))[0] = WINDOW["pid"]
            return 1

        self.win.GetWindowThreadProcessId.side_effect = owner
        self.win.IsWindowVisible.return_value = self.win.IsWindowEnabled.return_value = True
        self.win.IsIconic.return_value = self.win.IsHungAppWindow.return_value = False
        self.win.PostMessageW.return_value = True
        self.replace(ui_layout, "user32", new=self.win)
        self.replace(ensp_app, "user32", new=self.win)
        self.windows = self.replace(ensp_app, "list_windows", return_value=[WINDOW])
        self.frame = self.replace(ui_layout, "window_frame", return_value=FRAME)
        self.locate = self.replace(ui_layout, "locate_toolbar", return_value=BUTTONS)
        self.run = self.replace(ui_automation.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"not_found\r\n"))

    def replace(self, target, name, **kwargs):
        patch = mock.patch.object(target, name, **kwargs)
        self.addCleanup(patch.stop)
        return patch.start()

    def test_invoke_skips_measurement_and_messages(self):
        self.run.return_value.stdout = b"invoked\r\n"
        result = ensp_app.start_devices(workspace=self.workspace)
        self.assertEqual(result["startMethod"], "uia")
        self.assertFalse(result["mouse"])
        self.assertIsNone(result["point"])
        self.frame.assert_not_called()
        self.win.PostMessageW.assert_not_called()
        self.assertFalse(ui_layout.layout_path(self.workspace).exists())

    def test_unsupported_toolbar_uses_targeted_messages_and_cache(self):
        self.run.return_value.stdout = b"unsupported\n"
        result = ensp_app.start_devices(workspace=self.workspace)
        self.assertEqual(result["startMethod"], "win32")
        self.assertEqual(result["buttonSource"], "measured")
        self.assertFalse(result["mouse"])
        xy = (135 + 56) << 16 | (240 + 661)
        self.assertEqual(self.win.PostMessageW.call_args_list, [
            mock.call(123, 0xA0, 2, xy), mock.call(123, 0xA1, 0, xy), mock.call(123, 0xA2, 0, xy),
        ])
        self.assertEqual(ensp_app.start_devices(workspace=self.workspace)["buttonSource"], "saved")
        self.locate.assert_called_once_with(123)

    def test_manual_coordinates_skip_uia_and_respect_moved_window_on_negative_monitor(self):
        self.frame.side_effect = [FRAME, {**FRAME, "left": -1440, "right": 0, "top": -300}]
        result = ensp_app.start_devices(661, 56, workspace=self.workspace)
        self.assertEqual(result["buttonSource"], "given")
        self.run.assert_not_called()
        self.locate.assert_not_called()
        xy = ((-300 + 56) & 0xFFFF) << 16 | ((-1440 + 661) & 0xFFFF)
        self.win.PostMessageW.assert_called_with(123, 0xA2, 0, xy)

    def test_out_of_toolbar_and_incomplete_coordinates_are_not_saved(self):
        for point in ((661, -1), (1440, 56), (661, 100), (30, 12)):
            with self.subTest(point=point), self.assertRaises(ValueError):
                ensp_app.start_devices(*point, workspace=self.workspace)
        self.win.PostMessageW.assert_not_called()
        self.assertFalse(ui_layout.layout_path(self.workspace).exists())

    def test_stale_cache_remeasured_but_resize_during_dispatch_rejected(self):
        ui_layout.save_buttons(self.workspace, BUTTONS, {**FRAME, "clientWidth": 1920})
        self.frame.side_effect = [FRAME, {**FRAME, "clientWidth": 1600}]
        with self.assertRaisesRegex(RuntimeError, "窗口尺寸变化"):
            ensp_app.start_devices(workspace=self.workspace)
        self.locate.assert_called_once()
        self.win.PostMessageW.assert_not_called()

    def test_no_repeat_on_uncertain_invocation_or_unusable_button(self):
        for status in (b"disabled", b"ambiguous", b"changed", b"unexpected"):
            self.run.return_value.stdout = status
            with self.subTest(status=status), self.assertRaises(RuntimeError):
                ensp_app.start_devices()
        self.run.side_effect = subprocess.TimeoutExpired("powershell", 8)
        with self.assertRaisesRegex(RuntimeError, "超时"):
            ensp_app.start_devices()
        self.locate.assert_not_called()
        self.win.PostMessageW.assert_not_called()

    def test_window_not_usable_or_replaced(self):
        self.windows.return_value = [WINDOW, WINDOW]
        with self.assertRaisesRegex(RuntimeError, "多个"):
            ensp_app.start_devices()
        with self.assertRaisesRegex(RuntimeError, "变化"):
            ensp_app.start_devices(window={**WINDOW, "pid": 999})
        self.win.IsIconic.return_value = True
        with self.assertRaisesRegex(RuntimeError, "最小化"):
            ensp_app.start_devices(window=WINDOW)
        self.run.assert_not_called()
        self.win.PostMessageW.assert_not_called()

    def test_open_timeout_reaps_the_spawned_client(self):
        proc = mock.Mock()
        proc.pid = 444
        proc.poll.return_value = None
        proc.wait.return_value = 0
        self.replace(ensp_app, "client_exe", return_value=Path(__file__))
        self.replace(ensp_app.subprocess, "Popen", return_value=proc)
        result = ensp_app.open_topo(Path(__file__), wait=0)
        self.assertFalse(result["opened"])
        self.assertEqual(result["pid"], 444)
        proc.terminate.assert_called_once_with()
        proc.wait.assert_called_once_with(timeout=5)

    def test_only_exact_client_process_names_are_accepted(self):
        self.run.return_value.stdout = '"eNSP_Client.exe","321","Console"\n"other_eNSP_Client.exe","322"\n'
        self.assertEqual(ensp_app._client_pids(), {321})

    def test_failed_post_does_not_try_another_input_method(self):
        self.win.PostMessageW.return_value = False
        with self.assertRaisesRegex(RuntimeError, "发送失败"):
            ensp_app.start_devices()
        self.win.PostMessageW.assert_called_once()

    def test_mcp_restart_uses_same_window_and_records_both_methods(self):
        self.replace(ensp_app, "client_running", return_value=False)
        path = self.workspace / "test" / "test.topo"
        key = server.plan_reference(path.name, "graph LR; R1", "test", [], "test")["taskId"]
        with mock.patch.object(review, "launch", return_value=approved_child()):
            server.plan_review(path.name, key)
        server.plan_confirm(path.name, key, True)
        server.topo_create(path.name, key)
        server.topo_add_devices(path.name, [{"model": "AR2220", "name": "R1"}], key)
        self.replace(ensp_app, "reload_topo", return_value={
            "closed": {"closed": True}, "opened": {"opened": True, "windows": [WINDOW], "projectInTitle": True},
        })
        server.ensp_reload_topo(path.name, key, confirm_close=True)
        self.replace(startup, "ensp_log_sizes", return_value={})
        self.replace(startup, "ensp_log_hint", return_value="")
        self.replace(startup, "poweroff_clone", return_value="mock_clone")
        self.replace(server, "_wait_loading")
        self.replace(server.time, "sleep")
        self.replace(server, "_wait_consoles", side_effect=[
            [{"name": "R1", "port": 2000, "status": "loading"}],
            [{"name": "R1", "port": 2000, "status": "ready"}],
        ])
        self.run.side_effect = [subprocess.CompletedProcess([], 0, b"invoked"),
                                subprocess.CompletedProcess([], 0, b"not_found")]
        result = server.ensp_start_devices(path.name, key)
        self.windows.assert_called_once()
        self.assertEqual(result["stage"], "started")
        self.assertIsNone(result["buttonFile"])
        self.assertFalse(result["mouse"])
        self.assertEqual(result["startMethod"], "uia")
        self.assertEqual(result["restarts"][0]["startMethod"], "win32")
        self.assertEqual(self.win.PostMessageW.call_count, 3)
        self.assertEqual(journal.read(path)[-1]["startMethod"], "uia")


if __name__ == "__main__":
    unittest.main()
