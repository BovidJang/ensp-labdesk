"""Exercise the real stdio transport across two fresh MCP processes, without launching eNSP."""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class StdioTest(unittest.TestCase):
    def test_create_reconnect_restore_and_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(asyncio.wait_for(self.workflow(Path(folder)), timeout=75))

    async def workflow(self, root):
        env = dict(ENSP_WORKSPACE=str(root / "labs"), ENSP_HOME=str(root), TEMP=str(root), TMP=str(root),
                   TMPDIR=str(root), PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"),
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        # Only this test process replaces the local desktop, leaving the entire MCP gate in place.
        harness = ("from io import BytesIO; "
                   "from ensp_labdesk import review, server; "
                   "from unittest.mock import Mock; "
                   "review.launch = lambda *args: Mock(returncode=0, stdout=BytesIO(b'approved'), "
                   "**{'poll.return_value': 0}); server.main()")
        params = StdioServerParameters(command=sys.executable, args=["-B", "-c", harness], cwd=root, env=env)

        @asynccontextmanager
        async def connect():
            with open(os.devnull, "w") as sink:
                async with stdio_client(params, errlog=sink) as streams, ClientSession(*streams) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertGreaterEqual(len(tools), 35)
                    self.assertTrue(all(tool.outputSchema for tool in tools))
                    async def call(name, expected_error=None, /, **params):
                        reply = await session.call_tool(name, params)
                        self.assertFalse(reply.isError, name)
                        body = reply.structuredContent or json.loads(reply.content[0].text)
                        self.assertEqual(body.get("errorCode"), expected_error, name)
                        self.assertEqual(body["ok"], not expected_error, name)
                        return body
                    yield call

        async with connect() as call:
            await call("list_models")
            draft = await call("plan_reference", topo_path="example.topo", mermaid="", summary="点对点互联",
                               assumptions=["使用静态地址"], task_requirements="验证两台路由器互联",
                               expected={"devices": [{"name": "AR1"}, {"name": "AR2"}],
                                         "links": [{"left": "AR1", "right": "AR2"}]},
                               drawing={"linkLabels": [{"caption": "OSPF · Area 0", "leftAddress": "10.0.0.1/30"}]})
            self.assertIn("点对点互联", draft["previewMarkdown"])
            self.assertIn("使用静态地址", draft["previewMarkdown"])
            self.assertIn("OSPF · Area 0", Path(draft["previewHtml"]).read_text(encoding="utf8"))
            refreshed = await call("task_status", topo_path=draft["topo"], refresh_preview=True)
            self.assertEqual(refreshed["previewMarkdown"], draft["previewMarkdown"])
            self.assertFalse(Path(draft["topo"]).exists())
            ref = await call("plan_reference", topo_path="demo.topo", mermaid="graph LR; A --- B",
                             summary="offline", assumptions=[], task_requirements="offline")
            args = dict(topo_path=ref["topo"], task_id=ref["taskId"])
            self.assertEqual(ref["recommendedAction"], "plan_review")
            self.assertIn("demo.preview.html", ref["previewMarkdown"])
            self.assertTrue(Path(ref["previewHtml"]).is_file())
            self.assertIn("A --- B", ref["mermaid"])
            self.assertTrue(ref["mustStop"])
            await call("plan_confirm", "REVIEW_REQUIRED", **args, accepted=True)
            await call("task_resume", "INVALID_STAGE", **args, accepted=True)
            await call("topo_create", "PLAN_NOT_CONFIRMED", **args)
            await call("plan_review", **args)
            await call("plan_confirm", **args, accepted=True)
            await call("topo_create", **args)
            await call("topo_create", "TOPO_ALREADY_EXISTS", **args)
            await call("topo_add_devices", **args, devices=[{"name": "A", "model": "PC"}, {"name": "B", "model": "PC"}])
            await call("topo_connect", **args, links=[{"left": "A", "right": "B"}])
            await call("topo_set_terminals", **args, terminals=[{"name": "A", "ip": "192.0.2.1", "mask": 24},
                                                             {"name": "B", "ip": "192.0.2.2", "mask": 24}])
            valid = await call("topo_validate", **args)
            self.assertEqual(valid["recommendedAction"], "ensp_reload_topo")
            self.assertTrue(valid["requiresUserConfirmation"])
            await call("topo_diff", **args)
            checkpoint = await call("task_checkpoint", **args)
            await call("topo_update_device", **args, name="A", new_name="C")
            await call("topo_diff", "VALIDATION_FAILED", **args)

        async with connect() as call:
            status = await call("task_status", topo_path=ref["topo"])
            self.assertFalse(status["confirmed"])
            self.assertEqual(status["recommendedAction"], "plan_review")
            await call("topo_validate", "TASK_EXPIRED", **args)
            await call("task_resume", "PLAN_NOT_CONFIRMED", **args)
            await call("task_resume", "REVIEW_REQUIRED", **args, accepted=True)
            await call("plan_review", **args)
            resumed = await call("task_resume", **args, accepted=True)
            self.assertNotEqual(resumed["taskId"], args["task_id"])
            args["task_id"] = resumed["taskId"]
            await call("task_rollback", "CONFIRMATION_REQUIRED", **args, checkpoint_id=checkpoint["checkpointId"])
            await call("task_rollback", **args, checkpoint_id=checkpoint["checkpointId"], confirm=True)
            await call("topo_diff", **args)
            await call("topo_auto_layout", **args)
            await call("topo_add_label", **args, text="VLAN 10", x=20, y=30)
            snap = await call("lab_snapshot", **args)
            self.assertTrue(Path(snap["state"]).is_file())
            preview = await call("report_preview", **args)
            self.assertIn("VLAN 10", preview["report"])
            self.assertFalse(Path(ref["topo"]).with_suffix(".report.html").exists())
            await call("write_task_report", "INVALID_STAGE", **args)
            await call("device_probe", "INVALID_STAGE", **args, target="A", checks=["interface"])
            self.assertFalse(list((root / "labs").rglob("*.tmp")))

