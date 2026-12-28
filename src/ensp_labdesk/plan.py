"""Task identity, durable stages and explicit recovery. Live device state is never restored from disk."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ensp_labdesk import review, review_ui
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import atomic_write, task_file

STAGES = ("reference", "confirmed", "topology", "loaded", "started", "configured", "verified", "reported")
LIVE = ("started", "configured", "verified")


class LabError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def plan_path(topo_path: Path) -> Path:
    return task_file(topo_path.with_suffix(".plan.json"))


def digest(path: Path) -> str:
    return hashlib.sha256(task_file(path).read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read(path: Path) -> dict:
    target = plan_path(path)
    if not target.exists():
        raise LabError("PLAN_REQUIRED", "请先调用 plan_reference。")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("stage", "confirmed") not in STAGES or not data.get("taskId"):
            raise ValueError
        return data
    except (OSError, ValueError) as exc:
        raise LabError("INVALID_PLAN", "任务计划损坏，无法继续。") from exc


def store(path: Path, data: dict) -> dict:
    data["updatedAt"] = _now()
    atomic_write(plan_path(path), json.dumps(data, ensure_ascii=False, indent=2))
    return data


def write_reference(topo_path: Path, mermaid: str, summary: str, assumptions: list[str],
                    task_requirements: str, server_run_id: str, expected: dict | None = None,
                    drawing: dict | None = None) -> dict:
    diagram = mermaid.strip() or review_ui.from_expected(expected or {})
    if diagram.startswith("```") or "mermaid" in diagram[:20].lower():
        raise ValueError("mermaid 参数请传图表正文，不要使用代码围栏。")
    if not all(x.strip() for x in (diagram, summary, task_requirements, server_run_id)):
        raise ValueError("参考图、摘要、task_requirements 和服务标识均不能为空。")
    if "```" in diagram:
        raise ValueError("图内不能包含 Markdown 代码围栏。")
    saved = {
        "topo": str(topo_path), "taskId": uuid.uuid4().hex, "serverRunId": server_run_id,
        "createdAt": _now(), "confirmed": False, "confirmedAt": "", "stage": "reference", "epoch": 0,
        "taskRequirements": redact(task_requirements.strip()), "summary": redact(summary.strip()),
        "assumptions": redact([a.strip() for a in assumptions if a.strip()]), "mermaid": redact(diagram),
        "expected": redact(expected or {}), "drawing": redact(drawing or {}),
    }
    # Validate and render before replacing the previous task. Restore its preview on a failed commit.
    plan_path(topo_path)
    target = review.preview_path(topo_path)
    previous = target.read_bytes() if target.exists() else None
    review.export_preview(topo_path, saved)
    try:
        store(topo_path, saved)
    except BaseException:
        if previous is None:
            target.unlink(missing_ok=True)
        else:
            atomic_write(target, previous)
        raise
    review.revoke(topo_path)
    return saved


def request_review(path: Path, task_id: str, run: str) -> str:
    data = read(path)
    if not task_id or data["taskId"] != task_id:
        raise LabError("TASK_EXPIRED", "只能查看最新任务的草图。")
    if review.authorized(path, data, run):
        return "confirmed"
    try:
        state = review.request(path, data, run)
    except ValueError as exc:
        raise LabError("REVIEW_UNRENDERABLE", "网页无法完整绘制。请核对 expected.devices、expected.links 和 drawing；可传空 mermaid 重新提交。") from exc
    except OSError as exc:
        raise LabError("REVIEW_UNAVAILABLE", "无法打开本机网页，任务仍锁定。请检查默认浏览器和交互桌面。") from exc
    return state


def _require_review(path, data, run):
    state = review.status(path, data, run)
    if state != "approved":
        messages = {"pending": "正在等待用户本人在浏览器中核对草图，请暂停，不要轮询或代点。",
                    "rejected": "用户未批准草图，请先询问修改意见。",
                    "expired": "草图审批已超时，请重新展示并请求审阅。",
                    "unavailable": "无法显示草图，请检查默认浏览器和本机桌面，不能绕过确认。"}
        raise LabError("REVIEW_" + state.upper(), messages.get(state, "必须先向用户展示草图，调用 plan_review 并等待本人批准。"))


def _require_identity(data, task_id, server_run_id):
    if not task_id or data["taskId"] != task_id or data.get("serverRunId") != server_run_id:
        raise LabError("TASK_EXPIRED", "任务或 MCP 实例已变化，请用 task_status 核对计划并重新确认后 task_resume。")


def confirm(topo_path: Path, accepted: bool, task_id: str, server_run_id: str) -> dict:
    data = read(topo_path)
    _require_identity(data, task_id, server_run_id)
    if accepted:
        if review.authorized(topo_path, data, server_run_id):
            return data
        _require_review(topo_path, data, server_run_id)
    else:
        review.revoke(topo_path)
        if not data.get("confirmed"):
            return data
    data.update(confirmed=accepted, confirmedAt=_now() if accepted else "",
                stage=("topology" if topo_path.is_file() else "confirmed") if accepted else "reference")
    data.pop("window", None)
    data.pop("loadedDigest", None)
    data.pop("pendingProject", None)
    data.pop("verification", None)
    if not accepted:
        data["epoch"] = data.get("epoch", 0) + 1
        data.pop("reportFromEpoch", None)
    store(topo_path, data)
    if accepted:
        review.grant(topo_path, data, server_run_id)
    return data


def resume(path: Path, task_id: str, run: str, accepted: bool) -> dict:
    data = read(path)
    if data["taskId"] != task_id:
        raise LabError("TASK_EXPIRED", "只能接续最近一次计划。")
    if not accepted:
        raise LabError("PLAN_NOT_CONFIRMED", "请先向用户展示 task_status 返回的要求和图，再明确确认接续。")
    if data.get("serverRunId") == run:
        raise LabError("INVALID_STAGE", "当前实例的新计划请先 plan_review 再 plan_confirm；已确认的任务直接继续。")
    _require_review(path, data, run)
    if path.exists():
        from ensp_labdesk import topo
        topo.load(path)
    invalidate_changed_topology(path, data)
    data.setdefault("previousIds", []).append(task_id)
    data.update(taskId=uuid.uuid4().hex, serverRunId=run, confirmed=True, confirmedAt=_now(),
                stage="topology" if path.exists() else "confirmed")
    data.pop("window", None)
    data.pop("loadedDigest", None)
    data.pop("pendingProject", None)
    data.pop("verification", None)
    store(path, data)
    review.grant(path, data, run)
    return data


def require_confirmed(topo_path: Path, task_id: str, server_run_id: str) -> dict:
    data = read(topo_path)
    _require_identity(data, task_id, server_run_id)
    if not review.authorized(topo_path, data, server_run_id):
        raise LabError("PLAN_NOT_CONFIRMED", "当前版本未获用户审图授权。先展示草图并调用 plan_review。")
    return data


def invalidate_changed_topology(path: Path, data: dict) -> bool:
    """Discard stale runtime evidence in memory. Only mutating callers persist the change."""
    loaded = data.get("loadedDigest")
    if not loaded:
        return False
    exists = path.is_file()
    if exists and digest(path) == loaded:
        return False
    prepare_transition(data, "topology" if exists else "confirmed", epoch=data.get("epoch", 0) + 1, snapshots=[])
    return True


def require_stage(topo_path: Path, task_id: str, server_run_id: str, allowed: tuple[str, ...], action: str) -> dict:
    data = require_confirmed(topo_path, task_id, server_run_id)
    if invalidate_changed_topology(topo_path, data):
        store(topo_path, data)
        if data["stage"] not in allowed:
            raise LabError("TOPOLOGY_CHANGED", "磁盘工程已变化，原运行状态与验收已作废，请重新加载。")
    stage = data.get("stage", "confirmed")
    if stage not in allowed:
        raise LabError("INVALID_STAGE", f"当前阶段 {stage}，不能{action}；需要：{', '.join(allowed)}。")
    return data


def prepare_transition(data: dict, stage: str, **fields) -> dict:
    """Update a plan in memory without writing it to disk."""
    if stage not in STAGES:
        raise ValueError("未知任务阶段")
    if stage not in ("verified", "reported"):
        data.pop("verification", None)
    if stage in ("topology", "confirmed"):
        data.pop("window", None)
        data.pop("loadedDigest", None)
        data.pop("pendingProject", None)
    if "epoch" in fields:
        # Reset/rollback/external replacement also starts a new report history.
        data.pop("reportFromEpoch", None)
    data.update(stage=stage, **fields)
    return data


def transition(path: Path, data: dict, stage: str, **fields) -> dict:
    return store(path, prepare_transition(data, stage, **fields))


def advance_stage(topo_path: Path, task_id: str, server_run_id: str, stage: str, **fields) -> dict:
    data = require_confirmed(topo_path, task_id, server_run_id)
    if STAGES.index(stage) > STAGES.index(data.get("stage", "confirmed")) or (fields and data.get("stage") == stage):
        transition(topo_path, data, stage, **fields)
    return data


def guidance(data: dict, run: str, path: Path) -> dict:
    stage = data.get("stage", "reference")
    active = data.get("serverRunId") == run
    actions = ["task_status", "topo_inspect"]
    approved = review.authorized(path, data, run)
    state = "confirmed" if approved else review.status(path, data, run)
    if not approved:
        finish = "plan_confirm" if active else "task_resume"
        next_action = {"approved": finish, "pending": "wait_for_user", "rejected": "wait_for_user"}.get(state, "plan_review")
        if state == "approved":
            actions.append(finish)
        elif state != "pending":
            actions.append("plan_review")
    elif stage == "confirmed":
        next_action = "topo_create"
        actions.append(next_action)
    else:
        actions += ["task_checkpoint", "task_rollback", "task_reset", "topo_validate", "topo_diff",
                    "topo_add_devices", "topo_connect", "topo_set_terminal", "topo_set_terminals", "topo_update_device",
                    "topo_remove_device", "topo_disconnect", "topo_auto_layout", "topo_add_label", "ensp_reload_topo",
                    "report_preview", "lab_snapshot"]
        if stage in ("loaded", "started"):
            actions.append("ensp_start_devices")
        if stage in LIVE:
            actions += ["device_push_config", "device_exec", "device_probe", "device_verify", "device_save_config",
                        "lab_verify", "write_task_report"]
        if stage in ("loaded", *LIVE) and not data.get("pendingProject"):
            actions.append("device_status_batch")
        if stage == "reported":
            actions.append("write_task_report")
        next_action = {"topology": "topo_validate", "loaded": "ensp_start_devices", "started": "lab_verify",
                       "configured": "lab_verify", "verified": "write_task_report", "reported": "task_status"}[stage]
    return {"stage": stage if approved else "reference", "allowedActions": actions, "recommendedAction": next_action,
            "reviewStatus": state, "mustStop": state in ("required", "pending", "rejected", "expired", "unavailable"),
            "requiresUserConfirmation": state not in ("confirmed", "approved") or bool(data.get("pendingProject")),
            "sessionActive": active}
