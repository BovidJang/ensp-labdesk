"""Offline checkpoints and task-local evidence. No VM memory, credentials or desktop capture."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import struct
import uuid
import zlib
from html import escape
from pathlib import Path

from ensp_labdesk import ensp_app, plan, topo, ui_layout
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import atomic_write, task_file


def checkpoint(path, data, title):
    key = uuid.uuid4().hex
    topo.load(path)
    content = path.read_bytes()
    copy = atomic_write(path.with_suffix(f".checkpoint-{key}.topo"), content)
    entry = {"checkpointId": key, "title": redact(title), "createdAt": plan._now(),
             "digest": hashlib.sha256(content).hexdigest()}
    data.setdefault("checkpoints", []).append(entry)
    plan.store(path, data)
    return {"ok": True, "checkpointId": key, "file": str(copy)}


def restore(path, data, checkpoint_id=None):
    entry = None
    content = None
    if checkpoint_id is not None:
        entry = next((item for item in data.get("checkpoints", []) if item["checkpointId"] == checkpoint_id), None)
        if not entry or uuid.UUID(checkpoint_id).hex != checkpoint_id:
            raise ValueError("找不到属于本任务的检查点。")
        copy = task_file(path.with_suffix(f".checkpoint-{checkpoint_id}.topo"))
        content = copy.read_bytes()
        if hashlib.sha256(content).hexdigest() != entry["digest"]:
            raise ValueError("检查点已变化，取消恢复。")
        topo.load(copy)

    original_topo = path.read_bytes() if path.is_file() else None
    original_plan = plan.plan_path(path).read_bytes()
    backup = checkpoint(path, data, "自动保护：恢复或重置之前") if path.is_file() else None
    next_data = plan.prepare_transition(
        deepcopy(data), "topology", epoch=data.get("epoch", 0) + 1, snapshots=[]
    )
    try:
        if entry:
            atomic_write(path, content)
        else:
            topo.create(path)
        plan.store(path, next_data)
    except Exception:
        try:
            if original_topo is None:
                task_file(path).unlink(missing_ok=True)
            else:
                atomic_write(path, original_topo)
            atomic_write(plan.plan_path(path), original_plan)
            if backup and backup.get("file"):
                task_file(Path(backup["file"])).unlink(missing_ok=True)
        except Exception as rollback_error:
            raise RuntimeError("恢复检查点失败，且自动回滚失败；请检查磁盘和文件权限。") from rollback_error
        raise
    return {"ok": True, "stage": "topology", "backup": backup, "next": "仅磁盘拓扑已变化，重新加载后再配置和验收。"}


def window_for(data):
    window = ensp_app.start_window()
    binding = data.get("window")
    if not binding or any(binding.get(k) != window[k] for k in ("pid", "hwnd")):
        raise plan.LabError("WINDOW_NOT_READY", "窗口不属于本次加载，需重新加载工程。")
    try:
        ensp_app.project_visible(window.get("title", ""), Path(data["topo"]))
    except RuntimeError as exc:
        raise plan.LabError("WINDOW_NOT_READY", "窗口显示的工程已经变化，请重新加载。") from exc
    ui_layout.check_window(window["hwnd"], window["pid"])
    return window


def _png(window):
    hwnd = window["hwnd"]
    frame = ui_layout.window_frame(hwnd)
    w = frame["right"] - frame["left"]
    h = frame["bottom"] - frame["top"]
    if w < 1 or h < 1 or w * h > 24_000_000:
        raise ValueError("窗口尺寸不适合截图")
    raw = ui_layout._capture(hwnd, w, h)
    ui_layout.check_window(hwnd, window["pid"])
    if frame != ui_layout.window_frame(hwnd):
        raise RuntimeError("截图期间窗口发生变化，请重试。")
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    pixels = bytearray()
    for offset in range(0, len(raw), 4*w):
        row = raw[offset:offset+4*w]
        rgb = bytearray(w*3)
        rgb[::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[::4]
        pixels.extend(b"\0" + rgb)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def annotated_svg(view, labels):
    positions = {d["name"]: (d["x"], d["y"]) for d in view["devices"]}
    points = list(positions.values()) + [(l["x"], l["y"]) for l in labels] + [(0, 0)]
    xs, ys = zip(*points)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{min(xs)-100} {min(ys)-60} {max(xs)-min(xs)+400} {max(ys)-min(ys)+140}">',
             '<rect x="-100%" y="-100%" width="300%" height="300%" fill="white"/>']
    for link in view["links"]:
        x, y = positions[link["left"]]
        x2, y2 = positions[link["right"]]
        parts.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="#64809e" stroke-width="2"/>')
    for name, (x, y) in positions.items():
        parts.append(f'<rect x="{x-72}" y="{y-22}" width="144" height="44" rx="9" fill="#154b69"/>')
        parts.append(f'<text x="{x}" y="{y+5}" text-anchor="middle" fill="white">{escape(name)}</text>')
    for label in labels:
        parts.append(f'<text x="{label["x"]}" y="{label["y"]}" fill="#983b0a">{escape(label["text"])}</text>')
    return "\n".join(parts + ["</svg>"])


def snapshot(path: Path, data: dict, screenshot=False):
    view = topo.inspect(topo.load(path))
    for device in view["devices"]:
        device.pop("settings", None)
    prefix = ".snapshot-" + uuid.uuid4().hex
    labels = redact(view["labels"])
    meta = {"time": plan._now(), "taskId": data["taskId"], "stage": data["stage"],
            "verification": data.get("verification"), **view}
    if screenshot and data.get("pendingProject"):
        raise plan.LabError("CONFIRMATION_REQUIRED", "在确认目标工程前不能截图。")
    image = _png(window_for(data)) if screenshot else None
    files = {"state": str(atomic_write(path.with_suffix(prefix+".json"), json.dumps(redact(meta), ensure_ascii=False, indent=2))),
             "diagram": str(atomic_write(path.with_suffix(prefix+".svg"), annotated_svg(view, labels)))}
    if image:
        files["screenshot"] = str(atomic_write(path.with_suffix(prefix+".png"), image))
    data.setdefault("snapshots", []).append({k: Path(v).name for k, v in files.items()})
    plan.store(path, data)
    return {"ok": True, **files}
