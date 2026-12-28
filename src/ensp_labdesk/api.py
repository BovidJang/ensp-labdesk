"""FastMCP boundary: one lock per task, structured errors and recovery hints."""
from __future__ import annotations

import inspect
import subprocess
from contextlib import ExitStack
from functools import wraps

from ensp_labdesk import plan, storage
from ensp_labdesk.privacy import redact

_DESKTOP = {"ensp_reload_topo", "ensp_start_devices", "lab_verify", "lab_snapshot", "write_task_report", "report_preview"}


def failure(exc, tool):
    code = getattr(exc, "code", None)
    if not code:
        if isinstance(exc, BlockingIOError):
            code = "TASK_BUSY"
        elif isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
            code = "DEVICE_TIMEOUT"
        elif isinstance(exc, FileNotFoundError):
            code = "FILE_NOT_FOUND"
        elif isinstance(exc, OSError):
            code = "DEVICE_IO" if tool.startswith("device_") else "IO_ERROR"
        elif isinstance(exc, RuntimeError):
            code = "WINDOW_NOT_READY" if tool in _DESKTOP else "RUNTIME_ERROR"
        elif isinstance(exc, (TypeError, ValueError, KeyError, IndexError)):
            code = "INVALID_INPUT"
        else:
            code = "INTERNAL_ERROR"
    message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "请核对参数、文件和运行环境后重试。"
    if code == "TASK_BUSY":
        message = "任务或桌面正在使用，请稍后重试。"
    return {"ok": False, "errorCode": code, "message": redact(message), "retryable": code == "TASK_BUSY"}


def registrar(mcp, run_id):
    def tool(fn):
        signature = inspect.signature(fn)
        name = fn.__name__

        @wraps(fn)
        def invoke(*args, **kwargs):
            values = signature.bind(*args, **kwargs).arguments
            path = None
            try:
                with ExitStack() as stack:
                    if "topo_path" in values:
                        path = storage.topology_path(values["topo_path"])
                        stack.enter_context(storage.task_lock(path))
                    if name in _DESKTOP or name.startswith("device_"):
                        stack.enter_context(storage.task_lock(None))
                    result = fn(*args, **kwargs)
                    # task_status already provides guidance from its read-only view of the disk topology.
                    if path and name not in ("topo_inspect", "task_status"):
                        data = plan.read(path)
                        result.update(plan.guidance(data, run_id(), path))
                        result.setdefault("taskId", data["taskId"])
                        if result.get("errorCode") in ("SAVE_FAILED", "SAVE_UNCONFIRMED"):
                            result["recommendedAction"] = "device_save_config"
                        if result.get("manualRequired"):
                            result.update(recommendedAction="lab_verify", requiresUserConfirmation=True)
                        if result.get("errorCode") in ("CONFIG_FAILED", "RESULT_UNKNOWN", "DEVICE_TIMEOUT") and name == "device_push_config":
                            result["recommendedAction"] = "device_exec"
                        if name == "topo_validate" and result.get("ok") and data.get("stage") == "topology":
                            result.update(recommendedAction="ensp_reload_topo", requiresUserConfirmation=True)
                    result.setdefault("ok", True)
                    if not result["ok"]:
                        result.setdefault("errorCode", "VERIFY_FAILED" if name in ("lab_verify", "device_verify", "device_probe") else "VALIDATION_FAILED")
                    return redact(result)
            except Exception as exc:
                result = failure(exc, name)
                if path:
                    result["recommendedAction"] = "plan_reference" if result["errorCode"] == "PLAN_REQUIRED" else "task_status"
                    if result["errorCode"].startswith("REVIEW_"):
                        result.update(mustStop=True, requiresUserConfirmation=True, recommendedAction={
                            "REVIEW_REQUIRED": "plan_review", "REVIEW_UNRENDERABLE": "plan_reference",
                            "REVIEW_EXPIRED": "plan_review"}.get(result["errorCode"], "wait_for_user"))
                    if result["errorCode"] in ("PLAN_NOT_CONFIRMED", "TASK_EXPIRED", "CONFIRMATION_REQUIRED"):
                        result["requiresUserConfirmation"] = True
                return result

        mcp.tool()(invoke)
        return fn
    return tool
