import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ensp_labdesk import plan, review


def approved_child():
    from io import BytesIO
    return mock.Mock(returncode=0, stdout=BytesIO(b"approved\n"), **{"poll.return_value": 0})


class PlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        env = mock.patch.dict(os.environ, ENSP_WORKSPACE=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.topo = self.tmp / "lab.topo"

    def approve(self, task, run):
        with mock.patch.object(review, "launch", return_value=approved_child()):
            self.assertEqual(plan.request_review(self.topo, task, run), "approved")
        return plan.confirm(self.topo, True, task, run)

    def test_config_is_blocked_until_the_user_accepts_the_diagram(self):
        with self.assertRaises(ValueError):
            plan.require_confirmed(self.topo, "missing", "run-1")
        data = plan.write_reference(
            self.topo,
            "flowchart LR\n  A --- B",
            "两台设备直连",
            ["路由器之间的连线是补上的"],
            "用户要求完成两台设备直连实验",
            "run-1",
        )
        with self.assertRaises(ValueError):
            plan.require_confirmed(self.topo, data["taskId"], "run-1")
        saved = plan.confirm(self.topo, False, data["taskId"], "run-1")
        self.assertFalse(saved["confirmed"])
        self.approve(data["taskId"], "run-1")
        plan.require_confirmed(self.topo, data["taskId"], "run-1")

    def test_old_confirmed_plan_cannot_be_reused_by_a_new_server_session(self):
        first = plan.write_reference(
            self.topo,
            "flowchart LR\n  A --- B",
            "旧任务",
            [],
            "旧任务要求",
            "old-run",
        )
        self.approve(first["taskId"], "old-run")
        with self.assertRaises(ValueError):
            plan.require_confirmed(self.topo, first["taskId"], "new-run")

        second = plan.write_reference(
            self.topo,
            "flowchart LR\n  C --- D",
            "新任务",
            [],
            "新任务要求",
            "new-run",
        )
        with self.assertRaises(ValueError):
            plan.require_confirmed(self.topo, first["taskId"], "old-run")
        with self.assertRaises(ValueError):
            plan.require_confirmed(self.topo, second["taskId"], "new-run")
        self.approve(second["taskId"], "new-run")
        plan.require_confirmed(self.topo, second["taskId"], "new-run")


    def test_stage_machine_blocks_skipping_start_and_verification(self):
        data = plan.write_reference(
            self.topo,
            "flowchart LR\n  A --- B",
            "阶段测试",
            [],
            "要求按阶段执行实验",
            "run-1",
        )
        task_id = data["taskId"]
        self.approve(task_id, "run-1")
        with self.assertRaises(ValueError):
            plan.require_stage(self.topo, task_id, "run-1", ("started",), "执行命令")
        plan.advance_stage(self.topo, task_id, "run-1", "topology")
        plan.advance_stage(self.topo, task_id, "run-1", "loaded")
        with self.assertRaises(ValueError):
            plan.require_stage(self.topo, task_id, "run-1", ("verified",), "生成报告")
        plan.advance_stage(self.topo, task_id, "run-1", "started")
        plan.advance_stage(self.topo, task_id, "run-1", "configured")
        plan.advance_stage(self.topo, task_id, "run-1", "verified")
        plan.require_stage(self.topo, task_id, "run-1", ("verified",), "生成报告")

if __name__ == "__main__":
    unittest.main()
