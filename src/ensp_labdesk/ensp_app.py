"""关闭、重新打开 eNSP，在不接管桌面输入的情况下启动设备。"""

from __future__ import annotations

import csv
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from ensp_labdesk import ui_automation, ui_layout

_WINDLL = getattr(ctypes, "windll", None)
user32 = _WINDLL.user32 if _WINDLL is not None else None


def ensp_home() -> Path:
    configured = os.environ.get("ENSP_HOME", "").strip()
    if not configured:
        raise RuntimeError("没有设置 ENSP_HOME。请把它设为这台电脑上 eNSP 的安装目录，目录里应有 eNSP_Client.exe。")
    return Path(configured)


def client_exe() -> Path:
    return ensp_home() / "eNSP_Client.exe"


def list_windows() -> list[dict]:
    found: list[dict] = []
    pids = _client_pids()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # GW_OWNER：排除弹窗
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pids:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value
        if "eNSP" in title:
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            found.append({
                "hwnd": int(hwnd),
                "pid": pid.value,
                "title": title,
                "left": rect.left,
                "top": rect.top,
                "right": rect.right,
                "bottom": rect.bottom,
            })
        return True

    user32.EnumWindows(callback, 0)
    return found


def _client_pids() -> set[int]:
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq eNSP_Client.exe", "/FO", "CSV", "/NH"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        capture_output=True,
        text=True,
        encoding="gbk",
        errors="replace",
        check=False, timeout=10,
    )
    if result.returncode:
        raise RuntimeError("无法确认 eNSP 进程状态。")
    return {
        int(row[1]) for row in csv.reader(result.stdout.splitlines())
        if len(row) >= 2 and row[0].lower() == "ensp_client.exe" and row[1].isdigit()
    }


def client_running() -> bool:
    return bool(_client_pids())


def close_client(device_ids=()) -> dict:
    """只关闭已确认的单个 eNSP 客户端，不按进程名前缀批量终止。"""
    from ensp_labdesk import startup

    pids = _client_pids()
    if len(pids) > 1:
        raise RuntimeError("有多个 eNSP 实例，请先手动关闭无关实例。")
    for pid in pids:
        result = subprocess.run(["taskkill", "/PID", str(pid), "/F", "/FI", "IMAGENAME eq eNSP_Client.exe"],
                                capture_output=True, timeout=15, check=False)
        if result.returncode:
            raise RuntimeError("未能关闭 eNSP 客户端，已取消重新加载。")
    deadline = time.monotonic() + 15
    while _client_pids():
        if time.monotonic() >= deadline:
            raise RuntimeError("eNSP 客户端未退出，已取消重新加载。")
        time.sleep(0.5)
    clones = startup.cleanup_clones(device_ids)
    if clones["leftover"] or clones["failed"]:
        raise RuntimeError("当前工程的克隆未清理完成，已停止重载。")
    return {"closed": True, "clones": clones}


def project_visible(title: str, path: Path) -> bool:
    """A suffix of another project's name is not evidence of the requested file."""
    if ".topo" not in title.casefold():
        return False
    if not re.search(r"(?<![\w.\-])" + re.escape(path.name) + r"(?![\w.\-])", title, re.I):
        raise RuntimeError("当前画布显示的是另一个工程。")
    return True


def _stop_spawned_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


def open_topo(path: Path, wait: float = 25.0, settle: float = 2.5) -> dict:
    exe = client_exe()
    if not exe.is_file():
        raise FileNotFoundError("找不到 eNSP 客户端，请检查 ENSP_HOME。")
    proc = subprocess.Popen([str(exe), str(path)], cwd=str(exe.parent))
    deadline = time.monotonic() + wait
    seen = None
    while time.monotonic() < deadline:
        windows = [w for w in list_windows() if w["pid"] == proc.pid]
        if len(windows) == 1:
            window = windows[0]
            try:
                ui_layout.check_window(window["hwnd"], proc.pid)
                frame = ui_layout.window_frame(window["hwnd"])
                if frame["clientWidth"] > 0 and frame["clientHeight"] > 0:
                    if seen == window["hwnd"]:
                        return {"opened": True, "windows": windows, "projectInTitle": project_visible(window["title"], path)}
                    seen = window["hwnd"]
                    time.sleep(settle)
                    continue
            except RuntimeError:
                pass
        seen = None
        time.sleep(0.4)
    _stop_spawned_process(proc)
    return {"opened": False, "windows": [], "pid": proc.pid,
            "detail": "启动超时：没有找到稳定可用的目标窗口，已回收本次启动的 eNSP 进程。"}


def reload_topo(path: Path) -> dict:
    from ensp_labdesk import topo
    root = topo.load(path)
    if not client_exe().is_file():
        raise FileNotFoundError("找不到客户端，未关闭现有窗口。")
    ids = [dev.get("id") for dev in root.findall("./devices/dev")]
    closed = close_client(ids)
    if not closed.get("closed"):
        raise RuntimeError("eNSP 关闭失败，取消重新加载。")
    return {"closed": closed, "opened": open_topo(path)}


def start_window() -> dict:
    windows = list_windows()
    if not windows:
        raise RuntimeError("没有找到 eNSP 窗口。请先调用 ensp_reload_topo 打开拓扑。")
    if len(windows) != 1:
        raise RuntimeError("找到多个 eNSP 主窗口，无法确定要启动哪个工程。")
    return windows[0]


def start_devices(
    x: int | None = None, y: int | None = None, *, workspace: Path | None = None, window: dict | None = None,
) -> dict:
    """显式坐标走定向窗口消息，否则优先使用 UIA。重试时绑定原窗口。"""
    window = window or start_window()
    hwnd, pid = window["hwnd"], window["pid"]
    ui_layout.check_window(hwnd, pid)
    point = _start_point(x, y)
    uia = "skipped" if point else ui_automation.invoke_start(hwnd, pid)
    if uia == "invoked":
        source, buttons = "uia", {}
    else:
        placement = ui_layout.ensure_buttons(workspace, hwnd, point)
        source, buttons = placement["source"], placement["buttons"]
        point = ui_layout.button_point(buttons, "start_devices")
        ui_layout.post_start(hwnd, pid, placement["frame"], point)
    return {
        "clicked": True,
        "mouse": False,
        "startMethod": "uia" if uia == "invoked" else "win32",
        "uia": uia,
        "buttonSource": source,
        "buttons": buttons,
        "window": window["title"],
        "point": buttons.get("start_devices"),
    }


def _start_point(x: int | None, y: int | None) -> tuple[int, int] | None:
    if x not in (None, -1) or y not in (None, -1):
        if x is None or y is None or x < 0 or y < 0:
            raise ValueError("start_x 和 start_y 必须同时提供非负坐标，或都为 -1。")
        return x, y
    raw = os.environ.get("ENSP_START_XY", "")
    if "," in raw:
        left, top = raw.split(",", 1)
        return int(left), int(top)
    return None
