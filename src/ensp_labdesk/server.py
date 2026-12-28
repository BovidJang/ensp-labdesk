"""eNSP MCP 入口。"""

from __future__ import annotations

from copy import deepcopy
import re
import subprocess
import time
import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from ensp_labdesk import (
    api, console, editing, ensp_app, evidence, journal, models, plan, report,
    review, startup, topo, ui_layout, verification,
)
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import atomic_write, configure_runtime, topology_path as _path, workspace as _workspace

SERVER_RUN_ID = uuid.uuid4().hex

mcp = FastMCP(
    "ensp-labdesk",
    instructions=(
        f"文件限制：实验根目录为 {_workspace()}。新任务传入简短的 <任务名>.topo，后续使用 plan_reference 返回的 topo 和 taskDir。"
        "调用前如需处理参考图，仅能写到该实验根目录下对应的 <任务名> 子目录。"
        "所有任务文件，包括 Agent 自建的截图、裁剪图、配置、日志、临时脚本、桥接工具、依赖和缓存，都只能写入 taskDir 或其子目录。"
        "禁止在 MCP 安装目录、源码目录、.venv、.tmp 等位置创建任务文件；即使用命令行、Python 或其他工具也必须遵守。"
        "本机是华为 eNSP 1.2 实验台。每个新任务都必须从 plan_reference 开始，并把用户在任务开始前提供的完整要求放入 task_requirements；"
        "按用户题目和参考图逐台填写 expected.devices 的 name/model/x/y、终端 ip/mask/gateway 和 expected.links 的 left/right/leftPort/rightPort。"
        "优先复用原图坐标与相对位置，无参考图时按核心、接入、终端分层（横向间距约 240、纵向约 180），批准后建图沿用相同坐标和端口。"
        "用 drawing.title、zones[{name,members,subnet}]、notes{设备名:说明} 标明任务、网段与角色；需要时用与 expected.links 同序等长的 "
        "drawing.linkLabels[{caption,leftAddress,rightAddress}] 标注 Trunk、VLAN 或接口地址，无标注填 {}。推测写入 assumptions，不得照搬示例。"
        "结构化设备和连线齐全时 mermaid 传空串。plan_reference 自动套用固定网页模板，禁止自行拼写 HTML 或覆盖网页。"
        "提交后先完整展示 previewMarkdown（只读网页链接、方案和假设），不要用 Mermaid 代码代替；再调用 plan_review 打开正式浏览器审阅页。"
        "此时停下等待用户；严禁自己确认、模拟点击、通过文件或外部命令提前开展实验。只读网页用于查看，审批仅由用户在自动打开的正式网页中完成。"
        "用户反馈已批准后用 task_status 查看 reviewStatus；仅 approved 时调用 plan_confirm(accepted=true)。退回时先询问修改意见，改图须重新提交和审阅。"
        "MCP 重启后先 task_status(refresh_preview=true) 取回旧计划，用当前模板生成网页，分享后重新 plan_review；用户批准后再 task_resume 换取新 taskId。"
        "除 list_models、ensp_status、topo_inspect、task_status 外必须携带 taskId，遵守 allowedActions。"
        "新工程先 topo_create；已有工程确认后可直接编辑。编辑会使运行状态和验收失效。先 topo_validate，再明确确认关闭旧窗口后 ensp_reload_topo。"
        "启动后配置，device_probe 只查状态不等于验收；可通过 lab_verify 批量验收。失败可修正并重测，保存失败用 device_save_config。"
        "最终交付只调用 write_task_report，向用户发送返回的 reportLink（独立交互式网页），提示点击设备查看具体改动、点击链路查看两端信息。"
        "不要另生成 Markdown 报告或结构图。可先 report_preview 预览。未通过的报告、重置、回滚、真实截图均须先经用户明确同意。不要提供真实凭据。"
        "ensp_start_devices 优先调用 UI Automation，自绘工具栏使用定向窗口消息，不操作真实鼠标。STA 不能拉网线；Cloud 绑定网卡和 Server 的 DNS/HTTP/FTP 页面没有文件接口。"
    ),
)


tool = api.registrar(mcp, lambda: SERVER_RUN_ID)


def _mutate(topo_path: str, task_id: str, change):
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "修改拓扑")
    original_topo = path.read_bytes()
    original_plan = plan.plan_path(path).read_bytes()
    root = topo.load(path)
    before = report.topology_state(root)
    result = change(root)
    changes = report.topology_changes(before, report.topology_state(root))
    next_data = data
    if data["stage"] != "topology" or data.get("snapshots"):
        # Prepare the plan in memory, then commit both files or restore both.
        epoch = data.get("epoch", 0)
        next_data = plan.prepare_transition(
            deepcopy(data), "topology", epoch=epoch + 1, snapshots=[],
            reportFromEpoch=data.get("reportFromEpoch", epoch),
        )
    try:
        topo.save(path, root)
        if next_data is not data:
            plan.store(path, next_data)
            data = next_data
    except Exception:
        try:
            atomic_write(path, original_topo)
            atomic_write(plan.plan_path(path), original_plan)
        except Exception as rollback_error:
            raise RuntimeError("拓扑修改失败，且自动回滚失败；请检查磁盘和文件权限后不要重复操作。") from rollback_error
        raise
    if changes:
        try:
            journal.append(path, "topology", changes=changes)
        except OSError:
            result["historyWarning"] = "工程已保存，本次改动未能写入日志，请勿重复操作。"
    try:
        running = ensp_app.client_running()
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        running = None  # the edit has already committed
    result.update(topo=str(path), taskId=task_id, stage="topology", enspRunning=running)
    if result["enspRunning"]:
        result["next"] = "已写入；需重新加载，旧运行状态和验收不再有效。"
    return result


@tool
def plan_reference(
    topo_path: str,
    mermaid: str,
    summary: str,
    assumptions: list[str],
    task_requirements: str,
    expected: dict | None = None,
    drawing: dict | None = None,
) -> dict[str, object]:
    """按任务生成独立的 eNSP 拓扑网页，不创建工程。优先传 mermaid="" 和
    expected={devices:[{name,model,x,y,ip,mask,gateway}],links:[{left,right,leftPort,rightPort}],checks,manual}。
    drawing={title,zones:[{name,members,subnet}],notes:{设备名:说明},linkLabels:[{caption,leftAddress,rightAddress}]}，各项可选。
    linkLabels 对应 expected.links 的顺序及左右端，无标注填 {}。如 [{"caption":"Trunk · VLAN 10/20"},{}]。
    先完整展示 previewMarkdown，再 plan_review 等待人工审批。"""
    path = _path(topo_path)
    verification.validate_reference(expected or {})
    data = plan.write_reference(path, mermaid, summary, assumptions, task_requirements, SERVER_RUN_ID, expected, drawing)
    return {
        "ok": True,
        "topo": str(path),
        "taskDir": str(path.parent),
        "taskId": data["taskId"],
        "taskRequirements": data["taskRequirements"],
        "expected": data.get("expected", {}), "drawing": data["drawing"],
        "confirmed": False,
        "mermaid": data["mermaid"], "summary": data["summary"], "assumptions": data["assumptions"],
        **review.preview_fields(path, data),
        "next": "先将 previewMarkdown 网页链接、方案和假设发给用户，再调用 plan_review 打开浏览器审阅页，停下等待本人确认。",
    }


@tool
def plan_review(topo_path: str, task_id: str) -> dict[str, object]:
    """分享只读网页链接后，在默认浏览器中打开本机审阅页。停下等待用户核对，禁止模拟点击、自动同意或轮询。"""
    path = _path(topo_path)
    state = plan.request_review(path, task_id, SERVER_RUN_ID)
    data = plan.read(path)
    if state in ("unavailable", "rejected", "expired"):
        plan._require_review(path, data, SERVER_RUN_ID)
    return {"ok": True, "taskId": task_id, "reviewStatus": state, **review.preview_fields(path, data),
            "next": "已请求打开网页，停下等待用户在浏览器中核对并明确确认。" if state == "pending" else "请根据当前审批状态继续。"}


@tool
def plan_confirm(topo_path: str, task_id: str, accepted: bool) -> dict[str, object]:
    """提交本机审图结果。accepted=true 不能代替用户审批；仅 reviewStatus=approved 后可确认。false 撤回本轮授权。"""
    path = _path(topo_path)
    data = plan.confirm(path, accepted, task_id, SERVER_RUN_ID)
    return {
        "ok": True,
        "topo": str(path),
        "confirmed": data["confirmed"],
        "taskId": data["taskId"],
        "stage": data.get("stage"),
        "next": ("已有工程已保留，按当前阶段继续。" if path.is_file() else "调用 topo_create。") if accepted else "用户未认可，修改后重新调用 plan_reference。",
    }


@tool
def list_models() -> dict[str, object]:
    """列出可用设备型号、接口范围（如 GE0/0/1-24）和是否有命令行。"""
    return {
        "models": [
            {
                "name": model.name,
                "category": model.category,
                "hasConsole": model.has_console,
                "interfaces": models.port_ranges(model.ports),
            }
            for model in models.MODELS.values()
        ]
    }


@tool
def ensp_status() -> dict[str, object]:
    """查看实验根目录 workspace、eNSP 安装、运行状态、窗口标题和已打开的命令行端口。"""
    exe = ensp_app.client_exe()
    return {
        "installed": exe.exists(),
        "workspace": str(_workspace()),
        "client": str(exe),
        "running": ensp_app.client_running(),
        "windows": [window["title"] for window in ensp_app.list_windows()],
        "consolePorts": console.listening_ports(2000, 2099),
    }


@tool
def topo_create(topo_path: str, task_id: str) -> dict[str, object]:
    """新建空的 .topo 工程。"""
    path = _path(topo_path)
    plan.require_confirmed(path, task_id, SERVER_RUN_ID)
    if path.exists():
        raise plan.LabError("TOPO_ALREADY_EXISTS", "工程已存在，请继续编辑，不要重复创建。")
    plan.require_stage(path, task_id, SERVER_RUN_ID, ("confirmed",), "创建拓扑")
    topo.create(path)
    plan.advance_stage(path, task_id, SERVER_RUN_ID, "topology")
    return {"ok": True, "topo": str(path), "taskId": task_id, "stage": "topology"}


@tool
def topo_add_devices(topo_path: str, devices: list[dict], task_id: str) -> dict[str, object]:
    """向拓扑添加设备。每项必填 name、model，可选 x、y。PC、Server、Client、STA 支持 ip、mask、gateway。除 STA 外的终端可设 dns1，仅 PC 支持 dns2 和 dhcp。路由器和交换机接口地址请用 device_push_config。型号见 list_models。"""
    added = []

    def change(root):
        if not devices:
            raise ValueError("设备列表不能为空")
        for item in devices:
            if not isinstance(item, dict) or not item.get("name") or not item.get("model"):
                raise ValueError("每台设备都必须包含 name 和 model")
            if not isinstance(item.get("dhcp", False), bool):
                raise ValueError("dhcp 必须是布尔值")
            device = topo.add_device(
                root,
                item["model"],
                item["name"],
                ip=item.get("ip") or None,
                mask=item.get("mask"),
                gateway=item.get("gateway") or None,
                dns1=item.get("dns1") or None,
                dns2=item.get("dns2") or None,
                dhcp=bool(item.get("dhcp", False)),
                x=item.get("x"),
                y=item.get("y"),
            )
            added.append({"name": device["name"], "model": device["model"], "consolePort": device["consolePort"]})
        return {"ok": True, "added": added}

    return _mutate(topo_path, task_id, change)


@tool
def topo_connect(topo_path: str, links: list[dict], task_id: str) -> dict[str, object]:
    """连接设备。每项：left、right 必填；leftPort、rightPort 可选（如 GE0/0/0、G0/0/0），省略自动选空闲接口；串口与以太网口不能互连。"""
    created = []

    def change(root):
        if not links:
            raise ValueError("连线列表不能为空")
        for item in links:
            if not isinstance(item, dict) or not item.get("left") or not item.get("right"):
                raise ValueError("每条连线都必须包含 left 和 right")
            link = topo.connect(root, item["left"], item["right"], item.get("leftPort"), item.get("rightPort"))
            link["leftInterface"] = report.short_interface(link["leftInterface"])
            link["rightInterface"] = report.short_interface(link["rightInterface"])
            created.append(link)
        return {"ok": True, "links": created}

    return _mutate(topo_path, task_id, change)


@tool
def topo_set_terminal(
    topo_path: str,
    name: str,
    task_id: str,
    ip: str | None = None,
    mask: str | int | None = None,
    gateway: str | None = None,
    dns1: str | None = None,
    dns2: str | None = None,
    dhcp: bool | None = None,
) -> dict[str, object]:
    """增量修改终端。未传字段保持原值；空字符串清空对应地址；dhcp=false 关闭自动获取。"""
    def change(root):
        device = topo.set_terminal(root, name, ip=ip, mask=mask, gateway=gateway, dns1=dns1, dns2=dns2, dhcp=dhcp)
        address = report.terminal_address(device["settings"])
        gateway_text = address.get("gateway")
        summary = address.get("text", "") + (f" gw {gateway_text}" if gateway_text and gateway_text != "0.0.0.0" else "")
        return {"ok": True, "device": {"name": name, "address": summary}}

    return _mutate(topo_path, task_id, change)


@tool
def topo_inspect(topo_path: str) -> dict[str, object]:
    """读取设备、命令行端口、空闲接口（范围写法）、终端地址和连线。"""
    path = _path(topo_path)
    root = topo.load(path)
    data = topo.inspect(root)
    for item in data["devices"]:
        settings = item.pop("settings", "")
        address = report.terminal_address(settings) if settings else {}
        if address:
            gateway = address.get("gateway") or ""
            item["address"] = address["text"] + (f" gw {gateway}" if gateway and gateway != "0.0.0.0" else "")
        elif settings:
            item["dhcp"] = report._field(settings, "simpc_dhcp_state") == "1"
    data["topo"] = str(path)
    return data


@tool
def ensp_reload_topo(topo_path: str, task_id: str, confirm_close: bool = False) -> dict[str, object]:
    """强制关闭 eNSP（不保存旧画面）并重新打开该拓扑，让画布显示文件内容；confirm_close 必须为 true。"""
    if not confirm_close:
        raise plan.LabError("CONFIRMATION_REQUIRED", "重载会关闭 eNSP 且不保存旧画面，需用户同意后设 confirm_close=true。")
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "重新打开 eNSP")
    if not path.exists():
        raise ValueError(f"拓扑文件不存在：{path}")
    checks = editing.validate(topo.load(path))
    if not checks["ok"]:
        raise plan.LabError("INVALID_TOPOLOGY", "；".join(checks["errors"]))
    if data["stage"] != "topology":
        plan.transition(path, data, "topology")
    result = ensp_app.reload_topo(path)
    windows = result["opened"].get("windows") or []
    opened = bool(result["opened"].get("opened") and len(windows) == 1
                  and windows[0].get("pid") and windows[0].get("hwnd"))
    if opened:
        binding = {key: windows[0][key] for key in ("pid", "hwnd")}
        plan.transition(path, data, "loaded", window=binding, loadedDigest=plan.digest(path),
                        pendingProject=not result["opened"].get("projectInTitle"))
        journal.append(path, "invalidate", reason="reload")
    return {
        "ok": opened,
        "projectInTitle": result["opened"].get("projectInTitle", False),
        "requiresProjectConfirmation": bool(opened and data.get("pendingProject")),
        **({} if opened else {"errorCode": "WINDOW_NOT_READY"}),
        "closed": result["closed"].get("closed", False),
        "windows": [window["title"] for window in result["opened"].get("windows") or []],
        "topo": str(path),
        "taskId": task_id,
        "stage": "loaded" if opened else "topology",
        "next": ("请核对画布后以 confirm_project=true 启动设备。" if data.get("pendingProject") else "调用 ensp_start_devices 启动设备。") if opened else "eNSP 没有打开成功，请先处理启动错误。",
    }


@tool
def ensp_start_devices(
    topo_path: str,
    task_id: str,
    wait_seconds: int = 120,
    start_x: int = -1,
    start_y: int = -1,
    confirm_project: bool = False,
) -> dict[str, object]:
    """窗口不显示工程名时，需核对画布并传 confirm_project=true。不移动鼠标地启动设备并等待命令行。默认优先 UIA；自绘工具栏用后台窗口消息。start_x/start_y 为窗口外框相对坐标，默认均为 -1 自动定位。窗口可被遮挡，但不能最小化。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, ("loaded", "started"), "启动设备")
    if data.get("pendingProject") and not confirm_project:
        raise plan.LabError("CONFIRMATION_REQUIRED", "窗口标题不含工程名，请先确认画布为目标工程，再传 confirm_project=true。")
    root = topo.load(path)
    expected = _console_devices(root)
    workspace = path.parent
    window = evidence.window_for(data)
    if data["stage"] == "started" or data.get("pendingProject"):
        plan.transition(path, data, "loaded", window={k: window[k] for k in ("pid", "hwnd")}, pendingProject=False)
    start = partial(ensp_app.start_devices, start_x, start_y, workspace=workspace, window=window)
    log_at = startup.vbox_log_size(ensp_app.ensp_home())
    ensp_log_at = startup.ensp_log_sizes()
    activation = start()
    if expected:
        states = _wait_consoles(expected, min(max(wait_seconds, 1), 600))
        failures, restarts, states = _recover_stuck(expected, states, start, log_at, ensp_log_at)
    else:
        failures, restarts, states = [], [], []
    all_ready = bool(states) and len(states) == len(expected) and all(item["status"] == "ready" for item in states)
    started = all_ready or not expected
    if started:
        plan.advance_stage(path, task_id, SERVER_RUN_ID, "started")
    result = {
        "ok": started, "manualVerificationRequired": not expected,
        **({} if started else {"errorCode": "DEVICE_TIMEOUT"}),
        "startMethod": activation["startMethod"],
        "mouse": activation["mouse"],
        "uia": activation["uia"],
        "buttonSource": activation["buttonSource"],
        "buttons": activation["buttons"],
        "buttonFile": str(ui_layout.layout_path(workspace)) if activation["buttons"] else None,
        "ready": [{"name": item["name"], "port": item["port"], "status": item["status"]} for item in states],
        "failures": failures,
        "restarts": restarts,
        "allReady": all_ready,
        "taskId": task_id,
        "stage": "started" if started else "loaded",
        "next": "无 Console，仅已发送启动请求。请人工核验并用 lab_verify 记录结果。" if not expected else
                ("可以下发配置或验收。" if started else "请检查 failures 和设备启动日志。"),
    }
    journal.append(path, "start", allReady=all_ready, failures=failures, restarts=restarts,
                   buttons=result["buttons"], startMethod=result["startMethod"], mouse=result["mouse"], uia=result["uia"])
    return result


def _console_devices(root) -> list[dict]:
    devices = root.find("devices")
    found = []
    if devices is None:
        return found
    for device in devices.findall("dev"):
        port = int(device.get("com_port", "0") or 0)
        if port <= 0:
            continue
        found.append({
            "name": device.get("name", ""),
            "id": device.get("id", ""),
            "model": device.get("model", ""),
            "port": port,
        })
    return found


def _status(item):
    try:
        status = startup.console_status(item["port"])
    except OSError:
        status = "unknown"
    return {**item, "status": status}


def _wait_consoles(expected: list[dict], seconds: int) -> list[dict]:
    if not expected:
        return []
    deadline = time.monotonic() + seconds
    pending = list(expected)
    ready = {}
    while pending:
        for row in verification.batch(pending, _status):
            ready[row["name"]] = row
        pending = [row for row in pending if ready[row["name"]]["status"] in ("closed", "unknown")]
        remaining = deadline - time.monotonic()
        if not pending or remaining <= 0:
            break
        time.sleep(min(2, remaining))
    return [ready[item["name"]] for item in expected]


def _wait_loading(expected: list[dict], states: list[dict], seconds: int) -> None:
    """Allow VM boot time without repeatedly polling already ready devices."""
    pending = [state for state in states if state["status"] == "loading"]
    deadline = time.monotonic() + seconds
    while pending and time.monotonic() < deadline:
        time.sleep(max(0, min(5, deadline - time.monotonic())))
        for state, fresh in zip(pending, verification.batch(pending, _status)):
            state["status"] = fresh["status"]
        pending = [state for state in pending if state["status"] == "loading"]


def _recover_stuck(
    expected: list[dict],
    states: list[dict],
    start: Callable[[], dict],
    log_at: int,
    ensp_log_at: dict[str, int] | None = None,
) -> tuple[list[dict], list[dict], list[dict]]:
    log_reason = startup.explain_vbox_log(startup.read_vbox_log_since(ensp_app.ensp_home(), log_at))
    by_name = {item["name"]: item for item in states}
    _wait_loading(expected, states, 45)
    log_hint = startup.ensp_log_hint(ensp_log_at)
    failures = []
    restarts = []
    for item in expected:
        status = by_name.get(item["name"], {}).get("status")
        if status == "ready":
            continue
        if status == "loading":
            vm = startup.poweroff_clone(item["id"])
            if vm:
                restarts.append({"name": item["name"], "action": f"关闭虚拟机 {vm} 并再次启动", "after": ""})
            else:
                failures.append({
                    "name": item["name"],
                    "reason": "设备一直停在加载，命令行没有出现提示符。它没有正在运行的 VirtualBox 虚拟机，无法单独重启。",
                })
        else:
            reason = log_reason or log_hint or (
                "命令行没有打开，虚拟机日志里没有更具体的错误。"
                if item["model"].startswith("AR")
                else "命令行没有打开。交换机不使用 VirtualBox，常见原因是 WinPcap 和 Npcap 两套抓包驱动冲突。"
            )
            failures.append({"name": item["name"], "reason": reason})
    if restarts:
        retry = start()
        time.sleep(5)
        again = {item["name"]: item for item in _wait_consoles(
            [item for item in expected if any(row["name"] == item["name"] for row in restarts)],
            70,
        )}
        for row in restarts:
            row["startMethod"] = retry["startMethod"]
            after = again.get(row["name"], {}).get("status", "closed")
            row["after"] = after
            if after != "ready":
                failures.append({
                    "name": row["name"],
                    "reason": "设备一直停在加载。已经关闭它的虚拟机并再次启动，命令行仍然没有进入提示符。"
                    + (f" {log_reason or log_hint}" if (log_reason or log_hint) else ""),
                })
            else:
                for item in states:
                    if item["name"] == row["name"]:
                        item["status"] = "ready"
    return failures, restarts, states


def _read_running(topo_path: Path) -> tuple[dict, dict, dict]:
    def collect(item):
        brief = current = physical = ""
        try:
            if not console.port_open(item["port"]):
                return None
            with console.Console(item["port"], timeout=6) as session:
                session.run("return", 0.6)
                session.run("screen-length 0 temporary", 0.8)
                brief = session.run("display ip interface brief", 4)
                current = session.run("display current-configuration", 8)
                # L2 access and trunk ports may be absent from the IP table.
                if item["model"] in ("S3700", "S5700"):
                    physical = session.run("display interface brief", 4)
        except OSError:
            pass  # An interrupted optional read must not discard earlier replies.
        return item["name"], brief, current, physical
    addresses, configurations, states = {}, {}, {}
    for row in verification.batch(_console_devices(topo.load(topo_path)), collect):
        if row:
            name, brief, current, physical = row
            if console.response_status(brief) == "ok" and re.search(r"IP Address/Mask|unassigned|\d+\.\d+\.\d+\.\d+/\d+", brief, re.I):
                addresses[name] = report.addresses_from_brief(name, brief)
                states[name] = report.port_states(brief)
            if console.response_status(physical) == "ok":
                states.setdefault(name, {}).update(report.port_states(physical))
            if console.response_status(current) == "ok":
                configurations[name] = redact(current)
    return addresses, configurations, states


_ZERO_LOSS = verification.ZERO_LOSS
_is_partial_loss = verification.partial_loss

_VIEW_COMMANDS = {"system-view", "system", "sys", "return", "save"}


def _check_commands(commands: list[str], forbid_view: bool = False) -> None:
    if not commands:
        raise ValueError("命令列表不能为空")
    for command in commands:
        text = command.strip()
        if not text or any(ord(c) < 32 for c in command):
            raise ValueError("每条命令必须单独占一行")
        if forbid_view and text.split()[0].lower() in _VIEW_COMMANDS:
            raise ValueError(
                "配置命令列表不可包含视图切换或保存指令。"
            )


@tool
def task_status(topo_path: str, task_id: str = "", refresh_preview: bool = False) -> dict[str, object]:
    """默认只读，返回当前计划、草图网页链接、审阅状态与允许操作。接续旧计划或网页缺失时传 refresh_preview=true，仅重建只读网页，不改计划、工程或审批。"""
    path = _path(topo_path)
    data = plan.read(path)
    if task_id and data["taskId"] != task_id:
        raise plan.LabError("TASK_EXPIRED", "不是最新任务，可不带过期 ID 重新查询。")
    if refresh_preview:
        review.export_preview(path, data)
    plan.invalidate_changed_topology(path, data)
    confirmed = review.authorized(path, data, SERVER_RUN_ID)
    delivery = {}
    if data.get("stage") == "reported" and confirmed and data.get("loadedDigest") and report.report_path(path).is_file():
        delivery = report.delivery_fields(path)
    keys = ("taskId", "taskRequirements", "summary", "assumptions", "mermaid", "expected", "drawing", "snapshots", "updatedAt")
    return redact({**{k: data.get(k) for k in keys}, **delivery, "topo": str(path), "taskDir": str(path.parent),
                   "confirmed": confirmed, **review.preview_fields(path, data),
                   "requiresProjectConfirmation": bool(data.get("pendingProject")),
                   "verification": data.get("verification") if confirmed else None,
                   "checkpoints": [{k: item[k] for k in ("checkpointId", "title", "createdAt")} for item in data.get("checkpoints", [])],
                   **plan.guidance(data, SERVER_RUN_ID, path)})


@tool
def task_resume(topo_path: str, task_id: str, accepted: bool = False) -> dict[str, object]:
    """仅限 MCP 重启后接续。须先展示旧草图并通过本轮 plan_review 人工审批；换发 taskId，不沿用旧运行状态。"""
    path = _path(topo_path)
    data = plan.resume(path, task_id, SERVER_RUN_ID, accepted)
    journal.append(path, "invalidate", reason="resume")
    return {"ok": True, "taskId": data["taskId"], "stage": data["stage"], "topo": str(path), "taskDir": str(path.parent)}


@tool
def task_checkpoint(topo_path: str, task_id: str, title: str = "手动检查点") -> dict[str, object]:
    """保存工程文件与图注，不包含虚拟机、运行中配置或内存。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "创建检查点")
    return evidence.checkpoint(path, data, title)


@tool
def task_rollback(topo_path: str, task_id: str, checkpoint_id: str, confirm: bool = False) -> dict[str, object]:
    """确认后备份当前磁盘工程，再恢复本任务的指定检查点。不修改运行中的设备。"""
    path = _path(topo_path)
    data = plan.require_confirmed(path, task_id, SERVER_RUN_ID)
    if not confirm:
        raise plan.LabError("CONFIRMATION_REQUIRED", "恢复检查点需要用户确认。")
    return evidence.restore(path, data, checkpoint_id)


@tool
def task_reset(topo_path: str, task_id: str, confirm: bool = False) -> dict[str, object]:
    """明确同意后自动备份现有工程，保留需求与检查点，重建空拓扑。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "重置工程")
    if not confirm:
        raise plan.LabError("CONFIRMATION_REQUIRED", "重置工程需要用户确认。")
    return evidence.restore(path, data)


@tool
def topo_set_terminals(topo_path: str, task_id: str, terminals: list[dict]) -> dict[str, object]:
    """批量增量设置终端，例如 [{name,ip,mask,gateway,dns1,dns2,dhcp}]。整批校验通过才写入。"""
    def change(root):
        if not terminals:
            raise ValueError("终端列表不能为空")
        changed = [topo.set_terminal(root, **item)["name"] for item in terminals]
        return {"ok": True, "updated": changed}
    return _mutate(topo_path, task_id, change)


@tool
def topo_update_device(topo_path: str, task_id: str, name: str, new_name: str | None = None,
                       x: float | None = None, y: float | None = None, terminal: dict | None = None) -> dict[str, object]:
    """按设备名更新名称、坐标或终端属性，保留设备 ID 和已有连线。"""
    return _mutate(topo_path, task_id, lambda root: editing.update(root, name, new_name, x, y, terminal))


@tool
def topo_disconnect(topo_path: str, task_id: str, left: str, right: str, left_port: str = "", right_port: str = "") -> dict[str, object]:
    """断开唯一匹配的连线；平行线路必须指明端口。支持反向指定端点。"""
    return _mutate(topo_path, task_id, lambda root: editing.disconnect(root, left, right, left_port, right_port))


@tool
def topo_remove_device(topo_path: str, task_id: str, name: str, confirm: bool = False) -> dict[str, object]:
    """明确确认后从磁盘拓扑移除设备及关联连线；不操作虚拟机。"""
    if not confirm:
        raise plan.LabError("CONFIRMATION_REQUIRED", "移除设备及其连线需要用户确认。")
    return _mutate(topo_path, task_id, lambda root: editing.remove(root, name))


@tool
def topo_auto_layout(topo_path: str, task_id: str, columns: int = 4) -> dict[str, object]:
    """按路由、交换和终端层次排版并更新接口标签的位置。columns 是每行最多设备数。"""
    return _mutate(topo_path, task_id, lambda root: editing.layout(root, columns))


@tool
def topo_validate(topo_path: str, task_id: str) -> dict[str, object]:
    """静态检查设备、Console 端口、接口占用、连线和终端地址，不代表实际连通。"""
    path = _path(topo_path)
    plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "校验拓扑")
    return editing.validate(topo.load(path))


@tool
def topo_diff(topo_path: str, task_id: str, expected: dict | None = None) -> dict[str, object]:
    """对照 {devices:[{name,model,ip,mask,gateway}],links:[{left,right,leftPort,rightPort}]}；省略则使用计划或简单 Mermaid。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "比较拓扑")
    reference = expected or data.get("expected") or {}
    if not reference.get("devices") and expected is None:
        reference = editing.reference_from_mermaid(data["mermaid"])
    verification.validate_reference(reference)
    return editing.diff(topo.load(path), reference)


@tool
def topo_add_label(topo_path: str, task_id: str, text: str, x: float, y: float, export_svg: bool = False) -> dict[str, object]:
    """写入原生 txttip 图注，自动收录到最终网页。坐标相对画布左上角；仅显式指定 export_svg 才另存 SVG。"""
    if not text.strip() or len(text) > 160 or any(ord(c) < 32 for c in text):
        raise ValueError("图注应为 1–160 字符单行文字")
    def change(root):
        return {"ok": True, "label": topo.add_label(root, redact(text.strip()), x, y)}
    result = _mutate(topo_path, task_id, change)
    if not export_svg:
        return result
    path = _path(topo_path)
    view = topo.inspect(topo.load(path))
    svg = evidence.annotated_svg(view, redact(view["labels"]))
    result["diagram"] = str(atomic_write(path.with_suffix(".annotated.svg"), svg))
    return result


@tool
def lab_snapshot(topo_path: str, task_id: str, screenshot: bool = False, confirm_capture: bool = False) -> dict[str, object]:
    """保存拓扑状态 JSON 与 SVG。仅用户确认画面无敏感内容后才可选择截取当前绑定的 eNSP 窗口。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "保存快照")
    if screenshot and not confirm_capture:
        raise plan.LabError("CONFIRMATION_REQUIRED", "截图需用户明确确认窗口可见内容无敏感信息。")
    return evidence.snapshot(path, data, screenshot)


def _port_for(topo_path: str, target: str) -> int:
    path = _path(topo_path)
    evidence.window_for(plan.read(path))
    return _resolve(_console_devices(topo.load(path)), target)["port"]


def _resolve(devices, target):
    named = [d for d in devices if d["name"] == target]
    matches = named or [d for d in devices if str(d["port"]) == target]
    if len(matches) != 1 or not 2000 <= matches[0]["port"] <= 2099:
        raise ValueError("目标必须是本工程中具有唯一命令行端口的设备名或端口号。")
    return matches[0]


def _canonical(path, target):
    if not target.isdecimal():
        return target
    return _resolve(_console_devices(topo.load(path)), target)["name"]


@tool
def device_exec(topo_path: str, target: str, commands: list[str], task_id: str) -> dict[str, object]:
    """查看当前工程设备状态。仅接受单行 display/dis 或 return；配置请用 device_push_config。"""
    _check_commands(commands)
    if any(not re.fullmatch(r"(?:dis(?:play)?\s+[^|<>;\x00-\x1f]+|return)", c.strip(), re.I) for c in commands):
        raise ValueError("查看命令仅支持 display、dis 或 return。")
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "查看设备状态")
    port = _port_for(topo_path, target)
    outputs = []
    with console.Console(port) as session:
        for command in commands:
            output = session.run(command)
            status = console.response_status(output)
            outputs.append({"command": command, "output": redact(output)[-3000:], "status": status})
            if status != "ok":
                break
    journal.append(path, "exec", target=_canonical(path, target),
                   commands=[{"command": item["command"], "status": item["status"]} for item in outputs])
    return redact({"ok": status == "ok", "port": port, "taskId": task_id, "stage": data["stage"], "outputs": outputs,
                   **({} if status == "ok" else {"errorCode": "DEVICE_TIMEOUT" if status == "timeout" else "COMMAND_FAILED"})})


def _config_result(result, target, port, task_id, stage):
    if not result.get("ok"):
        result["errorCode"] = {"save_failed": "SAVE_FAILED", "save_unconfirmed": "SAVE_UNCONFIRMED",
                               "timeout": "DEVICE_TIMEOUT", "unknown": "RESULT_UNKNOWN"}.get(result.get("status"), "CONFIG_FAILED")
        result["retryable"] = False
        result["message"] = "请核实保存状态；不要重复下发配置。" if result.get("applied") else "先核实设备当前状态，不自动重放命令。"
    return redact({**result, "port": port, "target": target, "taskId": task_id, "stage": stage})


@tool
def device_push_config(topo_path: str, target: str, commands: list[str], task_id: str, save: bool = True) -> dict[str, object]:
    """下发配置，遇错即停；禁止自带视图切换和保存命令。修改使旧验收失效；保存失败请单独保存。"""
    _check_commands(commands, forbid_view=True)
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "下发配置")
    port = _port_for(topo_path, target)
    target = _canonical(path, target)
    with console.Console(port) as session:
        plan.transition(path, data, "configured" if data["stage"] != "started" else "started")
        journal.append(path, "invalidate", reason="config")
        result = session.push(commands, save)
    if result.get("ok") or result.get("applied"):
        plan.transition(path, data, "configured")
    journal.append(path, "config", target=target, saved=result.get("saved", False), status=result.get("status"),
                   skipped=max(0, len(commands) - len(result.get("results", []))),
                   commands=[{"command": item["command"], "ok": item["ok"], "output": redact(item["output"])[-240:]}
                             for item in result.get("results", [])])
    return _config_result(result, target, port, task_id, data["stage"])


@tool
def device_save_config(topo_path: str, target: str, task_id: str) -> dict[str, object]:
    """只保存当前运行配置，不重放之前的命令。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "保存配置")
    port = _port_for(topo_path, target)
    with console.Console(port) as session:
        reply = session.run("return", 1.5)
        if console.response_status(reply) != "ok" or not re.search(r"<[\w.\-/]+>\s*$", reply):
            raise plan.LabError("SAVE_UNCONFIRMED", "未确认设备已返回用户视图，未提交保存。")
        result = session.save()
    journal.append(path, "save", target=_canonical(path, target), saved=result["saved"], status=result.get("status"))
    return _config_result(result, target, port, task_id, data["stage"])


@tool
def device_status_batch(topo_path: str, task_id: str, targets: list[str] | None = None) -> dict[str, object]:
    """批量查询本工程 Console 就绪状态；省略 targets 时查询本拓扑所有可管理设备，最多四路并发。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, ("loaded", *plan.LIVE), "查询设备就绪状态")
    if data.get("pendingProject"):
        raise plan.LabError("CONFIRMATION_REQUIRED", "请先核对窗口中的工程。")
    evidence.window_for(data)
    devices = _console_devices(topo.load(path))
    if targets is not None:
        devices = [_resolve(devices, name) for name in dict.fromkeys(targets)]
    rows = [{"target": r["name"], "status": r["status"]} for r in verification.batch(devices, _status)]
    return {"ok": True, "devices": rows, "allReady": bool(rows) and all(r["status"] == "ready" for r in rows)}


def _record_probe(path, data, task_id, target, result, expect):
    key = verification.keyed(target, result["ping"], expect)
    row = {"key": key, "ok": result["ok"], "asserted": result["asserted"]}
    journal.append(path, "probe", target=target, key=key, expect=expect or {}, ping=result["ping"], checks=result["checks"],
                   reachable=result["reachable"], matches=result["matches"], ok=result["ok"])
    if result["asserted"]:
        stage, verdict = verification.record(path, data, SERVER_RUN_ID, task_id, [row])
    else:
        stage, verdict = data["stage"], data.get("verification")
    return {**result, "target": target, "taskId": task_id, "stage": stage, "verification": verdict}


@tool
def device_probe(topo_path: str, target: str, task_id: str, ping: str = "", checks: list[str] | None = None) -> dict[str, object]:
    """检查单个已确认实验地址或 interface/route/vlan/arp/config。部分丢包重试一次；只读展示不等于通过。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "探测设备")
    port = _port_for(topo_path, target)
    if ping:
        ping = verification.checked_ip(path, ping)
    result = verification.run(port, ping, checks)
    return _record_probe(path, data, task_id, _canonical(path, target), result, {})


@tool
def device_verify(topo_path: str, target: str, task_id: str, expect: dict | None = None, ping: str = "") -> dict[str, object]:
    """单设备断言，例如 expect={"interface":"192.0.2.1/24","vlan":"10"}。每项按脱敏后完整回显的文字匹配。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "验收设备")
    port = _port_for(topo_path, target)
    if ping:
        ping = verification.checked_ip(path, ping)
    result = verification.run(port, ping, expect=expect)
    return _record_probe(path, data, task_id, _canonical(path, target), result, expect)


@tool
def lab_verify(topo_path: str, task_id: str, checks: list[dict] | None = None,
               manual_results: dict | None = None, snapshot: bool = False,
               confirm_capture: bool = False) -> dict[str, object]:
    """执行计划中的拓扑比对、checks=[{target,ping,expect}] 和人工项 manual_results={项目名:布尔值}。无 Console 须人工确认；snapshot 可选，确认后才截屏。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.LIVE, "验收实验")
    root = topo.load(path)
    devices = _console_devices(root)
    reference = data.get("expected") or {}
    static = editing.validate(root)
    rows = [{"key": "topology", "ok": static["ok"], "details": static}]
    if reference.get("devices"):
        delta = editing.diff(root, reference)
        rows.append({"key": "reference", "ok": delta["ok"], "details": delta})
    manual = manual_results or {}
    if not all(isinstance(value, bool) and key.strip() and key == redact(key) for key, value in manual.items()):
        raise ValueError("人工结果应为项目名到布尔值的映射。")
    verification.validate_reference({"checks": checks or []})
    requests = list(reference.get("checks", [])) + (checks or [])
    if len(requests) > 100:
        raise ValueError("一次至多验收 100 项。")
    jobs = []
    if requests:
        evidence.window_for(data)
    for index, item in enumerate(requests):
        target = _resolve(devices, item["target"])
        ping = verification.checked_ip(path, item["ping"]) if item.get("ping") else ""
        expect = item.get("expect", {})
        if not (ping or expect):
            raise ValueError("每个验收项必须提供 ping 或 expect。")
        jobs.append({"key": f"check:{index+1}:{target['name']}", "target": target["name"], "ping": ping,
                     "expect": expect, "port": target["port"]})
    def verify(job):
        try:
            result = verification.run(job["port"], job["ping"], expect=job["expect"])
            return {**job, **result}
        except OSError:
            return {**job, "ok": False, "errorCode": "DEVICE_IO", "reachable": False if job["ping"] else None}
    results = verification.batch(jobs, verify)
    for result in results:
        journal.append(path, "probe", **{k: v for k, v in result.items() if k != "outputs"})
        rows.append({k: v for k, v in result.items() if k != "outputs"})
    required = list(dict.fromkeys([*reference.get("manual", []), *manual]))
    if not jobs and not reference.get("manual"):
        default = "终端连通性" if not devices else "实验要求已核验"
        if default not in required:
            required.append(default)
    missing = [key for key in required if key not in manual]
    rows.extend({"key": "manual:" + key, "ok": manual.get(key, False), "pending": key not in manual} for key in required)
    stage, verdict = verification.record(path, data, SERVER_RUN_ID, task_id, rows, complete=True)
    journal.append(path, "verify", rows=rows, passed=verdict["passed"])
    reply = {"ok": verdict["passed"], "stage": stage, "verification": verdict, "results": rows, "manualRequired": missing}
    if snapshot:
        reply["snapshot"] = lab_snapshot(topo_path, task_id, screenshot=confirm_capture, confirm_capture=confirm_capture)
    return redact(reply)


def _report_inputs(path, data, problems, collect_live):
    notes = list(problems or [])
    live, configurations, states = {}, {}, {}
    if collect_live and data["stage"] in (*plan.LIVE, "reported") and (devices := _console_devices(topo.load(path))):
        try:
            evidence.window_for(data)
            live, configurations, states = _read_running(path)
            missing = [d["name"] for d in devices if d["name"] not in configurations]
            if missing:
                notes.append("未取得完整运行配置：" + "、".join(missing) + "。请以设备详情标明的数据来源为准。")
        except (RuntimeError, OSError, plan.LabError):
            notes.append("未确认当前工程窗口，未采集实时配置；地址可能来自历史记录。")
    return {"problems": redact(notes), "live_addresses": live, "configurations": configurations, "states": states}


@tool
def report_preview(topo_path: str, task_id: str, problems: list[str] | None = None, collect_live: bool = False) -> dict[str, object]:
    """返回单页 HTML 报告正文，不写文件、不改变验收阶段。collect_live 可回读已绑定的设备。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, plan.STAGES[2:], "预览报告")
    body = report.compose(path, **_report_inputs(path, data, problems, collect_live))
    return {"ok": True, "report": body, "format": "html", "verified": bool(data.get("verification", {}).get("passed"))}


@tool
def write_task_report(topo_path: str, task_id: str, problems: list[str] | None = None,
                      accept_incomplete: bool = False, collect_live: bool = True) -> dict[str, object]:
    """生成独立拓扑报告网页，返回 report 绝对路径和用户可打开的 reportLink。未通过须经用户同意 accept_incomplete。"""
    path = _path(topo_path)
    data = plan.require_stage(path, task_id, SERVER_RUN_ID, (*plan.LIVE, "reported"), "生成报告")
    verified = data["stage"] in ("verified", "reported") and data.get("verification", {}).get("passed", False)
    if not verified and not accept_incomplete:
        raise plan.LabError("VERIFY_FAILED", "尚未通过验收，请修正后重测；用户明确接受时可导出未通过报告。")
    target = report.report_path(path)
    if not (data["stage"] == "reported" and not problems and not accept_incomplete and target.is_file()):
        report.write(path, **_report_inputs(path, data, problems, collect_live))
        if verified:
            plan.transition(path, data, "reported")
    return {**report.delivery_fields(path),
            "ok": True, "verified": verified, "taskId": task_id, "stage": data["stage"],
            "next": "向用户发送 reportLink，点击设备可查看具体改动。" if verified else
                    "请注明验收未通过或尚未完成，并发送 reportLink；仍可继续修正。"}


def main() -> None:
    configure_runtime()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
