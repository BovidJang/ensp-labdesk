"""设备启动后，判断命令行处于就绪、加载中还是未打开状态。"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import time
import uuid
from pathlib import Path

_PROMPT = re.compile(r"[<\[][\w.\-/]+[>\]]")
_CLONE_NAME = re.compile(
    r"(?:AR(?:1220|2220|2240)?|WLAN_AP|WLAN_AC|AP6050|AC6005|USG5500|USG|FW)"
    r"_Clone_([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I,
)
_LOG_PATTERNS = (
    ("Failed to create pipe", "eNSP 日志显示设备命令行管道没有建立（Failed to create pipe），多半是上一次 eNSP 会话或 VirtualBox 克隆虚拟机没有退干净，重新调用 ensp_reload_topo 通常可以恢复。"),
    ("Failed to upload resource cfg file", "eNSP 日志显示资源文件下发失败（Failed to upload resource cfg file），界面上通常显示错误代码 40。请检查 VirtualBox Host-Only 网卡是否为 192.168.56.1。"),
    ("Failed to start device", "eNSP 日志显示设备启动失败（Failed to start device）。"),
)


def explain_vbox_log(text: str) -> str:
    if "Raw-mode is unavailable" in text or "HYPER_V" in text:
        return "VirtualBox 报错 Raw-mode is unavailable courtesy of Hyper-V：Hyper-V 占用了 CPU 虚拟化功能，路由器会启动失败，界面上通常显示错误代码 40。"
    if "VERR_" in text or "VBoxManage.exe: error" in text:
        first = next((line.strip() for line in text.splitlines() if "error" in line.lower()), "")
        return f"VirtualBox 启动克隆虚拟机失败：{first}".strip()
    return ""


def console_status(port: int, host: str = "127.0.0.1") -> str:
    """返回 ready、loading 或 closed。"""
    try:
        sock = socket.create_connection((host, port), timeout=2)
    except OSError:
        return "closed"
    try:
        sock.settimeout(0.4)
        sock.sendall(b"\r\n")
        end = time.time() + 2.0
        data = b""
        while time.time() < end:
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                break
            data += chunk
            if _PROMPT.search(data.decode("gbk", "replace")):
                break
    finally:
        sock.close()
    text = data.decode("gbk", "replace").replace("\x00", "").strip()
    if _PROMPT.search(text):
        return "ready"
    return "loading"


def vbox_log_file(ensp_home: Path) -> Path:
    return ensp_home / "vboxserver" / "log" / "VBoxManage.log"


def vbox_log_size(ensp_home: Path) -> int:
    path = vbox_log_file(ensp_home)
    return path.stat().st_size if path.exists() else 0


def read_vbox_log_since(ensp_home: Path, offset: int) -> str:
    path = vbox_log_file(ensp_home)
    if not path.exists():
        return ""
    data = path.read_bytes()
    if len(data) < offset:
        offset = 0
    return data[max(offset, 0):].decode("utf-8", "replace")


def vbox_manage() -> Path | None:
    configured = os.environ.get("VBOX_MANAGE", "").strip()
    candidates = [Path(configured)] if configured else []
    candidates.extend(_vbox_from_registry())
    candidates.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Oracle" / "VirtualBox" / "VBoxManage.exe")
    return next((path for path in candidates if path.is_file()), None)


def _vbox_from_registry() -> list[Path]:
    try:
        import winreg
    except ImportError:
        return []
    found = []
    for hive, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Oracle\VirtualBox"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Oracle\VirtualBox"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                install, _ = winreg.QueryValueEx(key, "InstallDir")
        except OSError:
            continue
        found.append(Path(install) / "VBoxManage.exe")
    return found


def _owned(name: str, ids: set[str]) -> bool:
    match = _CLONE_NAME.fullmatch(name)
    return bool(match and match[1].lower() in ids)


def _device_ids(values) -> set[str]:
    result = set()
    for value in values:
        try:
            result.add(str(uuid.UUID(str(value))))
        except ValueError:
            continue
    return result


def running_clones() -> list[str]:
    return _listed_clones("runningvms")


def poweroff_clone(device_id: str) -> str:
    ids = _device_ids([device_id])
    if not ids or not vbox_manage():
        return ""
    names = [name for name in running_clones() if _owned(name, ids)]
    if len(names) != 1 or _vbox("controlvm", names[0], "poweroff").returncode:
        return ""
    return names[0] if names[0] not in running_clones() else ""


def _vbox(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    manage = vbox_manage()
    if manage is None:
        return subprocess.CompletedProcess(args, 1, "", "VBoxManage not found")
    try:
        return subprocess.run(
            [str(manage), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(args, 1, "", "VBoxManage failed")


def clone_names_from_text(text: str) -> list[str]:
    """从 VBoxManage list vms 的输出里挑出 eNSP 克隆虚拟机。"""
    names = []
    for line in text.splitlines():
        if not line.startswith('"'):
            continue
        name = line.split('"', 2)[1]
        if _CLONE_NAME.fullmatch(name):
            names.append(name)
    return names


def _listed_clones(kind: str) -> list[str]:
    result = _vbox("list", kind)
    if result.returncode:
        raise RuntimeError("无法核实 VirtualBox 虚拟机清单，已停止自动清理。")
    return clone_names_from_text(result.stdout)


def clone_vms() -> list[str]:
    return _listed_clones("vms")


def cleanup_clones(device_ids=(), wait: float = 20.0) -> dict:
    """Never act on a template, another project, or a clone with ambiguous ownership."""
    ids = _device_ids(device_ids)
    result = {"poweredOff": [], "removed": [], "leftover": [], "failed": []}
    if not ids or not vbox_manage():
        return result
    names = [n for n in clone_vms() if _owned(n, ids)]
    if len({n[-36:].lower() for n in names}) != len(names):
        raise RuntimeError("设备 UUID 对应多个克隆，无法确认归属，已取消清理。")
    if not names:
        return result
    running = set(running_clones()).intersection(names)
    for name in sorted(running):
        if _vbox("controlvm", name, "poweroff").returncode:
            result["failed"].append(name)
    deadline = time.monotonic() + wait
    leftover = set(running_clones()).intersection(names)
    while leftover and time.monotonic() < deadline and not result["failed"]:
        time.sleep(0.5)
        leftover = set(running_clones()).intersection(names)
    result["leftover"] = sorted(leftover)
    result["poweredOff"] = sorted(running - leftover - set(result["failed"]))
    if not leftover and not result["failed"]:
        for name in names:
            if _vbox("unregistervm", name, "--delete").returncode:
                result["failed"].append(name)
                break
            result["removed"].append(name)
    return result


def _log_dir(log_dir: Path | None = None) -> Path:
    if log_dir is not None:
        return log_dir
    return Path(os.environ.get("LOCALAPPDATA", "")) / "eNSP" / "Log"


def ensp_log_sizes(log_dir: Path | None = None) -> dict[str, int]:
    """记录 eNSP 日志当前大小，之后只看新增内容。"""
    root = _log_dir(log_dir)
    day = time.strftime("%Y-%m-%d")
    sizes = {}
    for name in (f"VBoxServer_{day}.log", f"Conserver_{day}.log"):
        path = root / name
        sizes[str(path)] = path.stat().st_size if path.exists() else 0
    return sizes


def ensp_log_hint(sizes: dict[str, int] | None = None, log_dir: Path | None = None) -> str:
    """从 eNSP 新增日志里提取一条已知的失败原因，没有就返回空字符串。"""
    root = _log_dir(log_dir)
    day = time.strftime("%Y-%m-%d")
    text = ""
    for name in (f"VBoxServer_{day}.log", f"Conserver_{day}.log"):
        path = root / name
        try:
            data = path.read_bytes()
        except OSError:
            continue
        offset = (sizes or {}).get(str(path), 0)
        if len(data) < offset:
            offset = 0
        text += data[offset:].decode("gbk", "replace")
    for token, hint in _LOG_PATTERNS:
        if token in text:
            return hint
    return ""
