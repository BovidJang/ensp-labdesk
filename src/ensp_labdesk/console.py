"""通过 eNSP 本机 Console 端口下发命令。"""

from __future__ import annotations

import re
import socket
import subprocess
import time

from ensp_labdesk.privacy import redact

_ERROR = ("Error:", "Failed to ", " failed.", "Failure:", "Unsuccessful", "失败", "Ambiguous command", "Invalid input", "Permission denied", "错误", "Unrecognized command", "Incomplete command", "Wrong parameter", "Too many parameters")
_PROMPT = re.compile(r"(?:<[\w.\-/]+>|\[[\w.\-/]+\]|[A-Za-z0-9_.\-]+[>#])\s*$")
_MORE = re.compile(r"-{2,}\s*More\s*-{2,}|--More--")
_QUIET_SECONDS = 0.35
_MAX_PAGES = 30


class Console:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 8.0):
        self.port = port
        self.host = host
        self.timeout = timeout
        self.sock: socket.socket | None = None

    def __enter__(self) -> "Console":
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        try:
            self.sock.settimeout(0.3)
            self._read(1.2)
            self._send("")
            self._read(0.6)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_args) -> None:
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def run(self, command: str, wait: float = 8.0) -> str:
        """发送一条命令并读回显。提示符出现后立即返回，最长等待 wait 秒；遇到分页提示会自动翻页。"""
        self._send(command)
        output = self._read(wait)
        tail = output
        for _ in range(_MAX_PAGES):
            if not _MORE.search(tail[-60:]):
                break
            self._send(" ")
            chunk = self._read(wait)
            if not chunk:
                break
            output += chunk
            tail = chunk
        return output

    def push(self, commands: list[str], save: bool) -> dict:
        results = []
        result = {"ok": False, "applied": False, "saved": False, "results": results, "failedCommandIndex": None}
        try:
            self.run("return", 0.8)
            entered = self.run("system-view", 1.5)
            status = response_status(entered)
            if status != "ok" or not re.search(r"\[[\w.\-/]+\]\s*$", entered):
                return {**result, "status": "entry_failed" if status == "ok" else status, "entered": redact(entered)[-200:]}
            for index, command in enumerate(commands):
                result["failedCommandIndex"] = index
                output = self.run(command, 3.0)
                status = response_status(output)
                results.append({"command": command, "ok": status == "ok", "output": redact(output)[-400:]})
                if status != "ok":
                    if status == "rejected":
                        self.run("return", 0.8)
                    return {**result, "status": status, "partial": index > 0}
            result.update(applied=True, failedCommandIndex=None)
            leave = self.run("return", 0.8)
            if response_status(leave) != "ok" or not re.search(r"<[\w.\-/]+>\s*$", leave):
                return {**result, "status": "exit_unconfirmed"}
            if save:
                return {**result, **self.save()}
            return {**result, "ok": True, "status": "applied"}
        except OSError:
            return {**result, "status": "unknown", "partial": bool(results)}

    def save(self) -> dict:
        """Save without replaying configuration. Only report an explicit positive acknowledgement."""
        output = ""
        try:
            output = self.run("save", 4.0)
            deadline = time.monotonic() + 30
            idle = 0
            while time.monotonic() < deadline:
                if _failed(output) or re.search(r"\b(?:failed|unsuccessful|not saved)\b|未成功|不成功", output, re.I):
                    return {"ok": False, "saved": False, "saveOutput": redact(output)[-400:], "status": "save_failed"}
                confirm = re.search(r"\[Y/N\]|\(y/n\)|Y/N", output, re.I)
                filename = re.search(r"file name[^\r\n]*\[[^\]]*\]:", output, re.I)
                if confirm or filename:
                    match = confirm or filename
                    self._send("Y" if confirm else "")
                    output = output[:match.start()] + output[match.end():]
                    idle = 0
                elif re.search(r"successfully|成功", output, re.I):
                    return {"ok": True, "saved": True, "saveOutput": redact(output)[-400:], "status": "saved"}
                chunk = self._read(2.0)
                if not chunk:
                    idle += 1
                    if idle >= 2:
                        break
                else:
                    idle = 0
                    output += chunk
        except OSError:
            pass
        return {"ok": False, "saved": False, "saveOutput": redact(output)[-400:],
                "status": "save_failed" if _failed(output) else "save_unconfirmed"}

    def _send(self, command: str) -> None:
        if self.sock is None:
            raise RuntimeError("命令行未连接")
        self.sock.sendall((command + "\n").encode("gbk", errors="replace"))

    def _read(self, wait: float) -> str:
        if self.sock is None:
            raise RuntimeError("命令行未连接")
        end = time.monotonic() + wait
        data = b""
        quiet_at = time.monotonic()
        while time.monotonic() < end:
            try:
                chunk = self.sock.recv(8192)
            except socket.timeout:
                if data and time.monotonic() - quiet_at > _QUIET_SECONDS and _PROMPT.search(data.decode("gbk", "replace")):
                    break
                continue
            if not chunk:
                break
            data += chunk
            quiet_at = time.monotonic()
            text = data.decode("gbk", "replace")
            if _MORE.search(text[-40:]):
                break
        return data.decode("gbk", "replace")


def _failed(output: str) -> bool:
    folded = output.casefold()
    return any(token.casefold() in folded for token in _ERROR)


def response_status(output: str) -> str:
    if not output.strip():
        return "timeout"
    if _failed(output):
        return "rejected"
    if re.search(r"\[y/n\]\s*:?\s*$", output, re.I):
        return "unknown"
    return "ok" if _PROMPT.search(output) else "unknown"


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    sock = socket.socket()
    sock.settimeout(0.3)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def listening_ports(start: int = 2000, end: int = 2099) -> list[int]:
    """列出本机正在监听的命令行端口。优先用 netstat 一次读出，读取失败时再逐个探测。"""
    found = _listening_from_netstat()
    if found is not None:
        return [port for port in found if start <= port <= end]
    return [port for port in range(start, end + 1) if port_open(port)]


def _listening_from_netstat() -> list[int] | None:
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True,
            text=True,
            encoding="gbk",
            errors="replace",
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    ports: set[int] = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0].upper() != "TCP" or "LISTEN" not in parts[3].upper():
            continue
        _host, _, port = parts[1].rpartition(":")
        if port.isdigit():
            ports.add(int(port))
    return sorted(ports)
