"""In-memory review decisions. There is deliberately no MCP argument, file or environment approval flag."""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ensp_labdesk import review_ui
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import atomic_write, task_file

_FIELDS = ("mermaid", "summary", "assumptions", "taskRequirements", "expected", "drawing")


@dataclass
class Ticket:
    binding: str
    expires: float
    child: subprocess.Popen | None
    state: str = "pending"


_pending: dict[Path, Ticket] = {}
_grants: dict[Path, str] = {}


def payload(path, data):
    return {"name": path.name, **redact({key: data.get(key, {}) for key in _FIELDS})}


def binding(path, data, run):
    fields = [str(path), data["taskId"], data.get("serverRunId"), run, *(data.get(k) for k in _FIELDS)]
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def preview_path(path: Path) -> Path:
    return task_file(path.with_suffix(".preview.html"))


def preview_fields(path: Path, data: dict) -> dict:
    target = preview_path(path)
    available = target.is_file()
    link = (f"[查看 eNSP 拓扑草图（只读网页）](<{target.as_posix()}>)" if available else
            "草图网页尚未生成，请先调用 task_status(refresh_preview=true)。")

    def plain(text):
        # These strings come from the task, not from the Markdown template.
        return re.sub(r"([\\`*_{}\[\]<>#|~])", r"\\\1", " ".join(text.splitlines()))

    assumptions = "\n".join(f"- {plain(item)}" for item in data.get("assumptions", [])) or "- 无"
    markdown = f"{link}\n\n**组网方案**：{plain(data.get('summary', ''))}\n\n**待核对的假设**\n\n{assumptions}"
    return {"previewHtml": str(target) if available else None, "previewMarkdown": markdown}


def export_preview(path: Path, data: dict) -> Path:
    return atomic_write(preview_path(path), review_ui.render(payload(path, data)))


def launch(path: Path, contents: dict) -> subprocess.Popen:
    # Serve a fresh in-memory rendering. The file copy cannot authorize the experiment.
    page = review_ui.render(contents, interactive=True).encode("utf-8")
    env = {**os.environ, **{key: str(path.parent) for key in ("TEMP", "TMP", "TMPDIR")}}
    child = subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).with_name("review_browser.py").resolve())],
                             cwd=path.parent, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        with child.stdin:
            child.stdin.write(page)
    except OSError:
        _close(child)
        raise
    return child


def _close(child):
    if child is not None:
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdout.close()


def revoke(path):
    _grants.pop(path, None)
    ticket = _pending.pop(path, None)
    if ticket:
        _close(ticket.child)


@atexit.register
def _shutdown():
    for path in list(_pending):
        revoke(path)


def status(path, data, run):
    ticket = _pending.get(path)
    if not ticket:
        return "required"
    if ticket.binding != binding(path, data, run):
        revoke(path)
        return "required"
    if time.monotonic() >= ticket.expires:
        _close(ticket.child)
        ticket.child, ticket.state = None, "expired"
    child = ticket.child
    if child is not None and child.poll() is not None:
        output = child.stdout.read(64).strip()
        _close(child)
        ticket.child = None
        ticket.state = "unavailable"
        if child.returncode == 0 and output in (b"approved", b"rejected", b"expired"):
            ticket.state = output.decode("ascii")
    return ticket.state


def request(path, data, run):
    current = status(path, data, run)
    if current in ("pending", "approved"):
        return current
    contents = payload(path, data)
    export_preview(path, data)
    child = launch(path, contents)
    _pending[path] = Ticket(binding(path, data, run), time.monotonic() + 600, child)
    return status(path, data, run)


def grant(path, data, run):
    # Called only by plan.confirm/resume after consuming a decision for the reviewed draft.
    _pending.pop(path, None)
    _grants[path] = binding(path, data, run)


def authorized(path, data, run):
    return (data.get("confirmed") is True and data.get("serverRunId") == run
            and _grants.get(path) == binding(path, data, run))
