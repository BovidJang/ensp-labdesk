"""在窗口原位置测量 eNSP 1.2 的自绘工具栏，定向发送非客户区消息。"""

from __future__ import annotations

import ctypes
import json
from ctypes import wintypes
from pathlib import Path

from ensp_labdesk.storage import atomic_write, task_file

_WINDLL = getattr(ctypes, "windll", None)
user32 = _WINDLL.user32 if _WINDLL is not None else None
gdi32 = _WINDLL.gdi32 if _WINDLL is not None else None

WM_NCMOUSEMOVE = 0x00A0
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
HTCAPTION = 2
HTNOWHERE = 0
LAYOUT_NAME = "ui-buttons.json"


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def layout_path(workspace: Path) -> Path:
    return task_file(workspace / LAYOUT_NAME)


def load_layout(workspace: Path) -> dict:
    path = layout_path(workspace)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_buttons(workspace: Path) -> dict:
    return load_layout(workspace).get("buttons") or {}


def save_buttons(workspace: Path, buttons: dict, frame: dict | None = None) -> Path:
    path = layout_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {"buttons": buttons}
    if frame is not None:
        data["frame"] = {
            "clientWidth": frame.get("clientWidth"),
            "clientHeight": frame.get("clientHeight"),
        }
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))
    return path


def check_window(hwnd: int, pid: int) -> None:
    owner = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
    if owner.value != pid or not user32.IsWindowVisible(hwnd):
        raise RuntimeError("eNSP 主窗口已关闭或变化，请重新打开拓扑。")
    if user32.IsIconic(hwnd):
        raise RuntimeError("eNSP 已最小化，请先还原窗口；可以让其他窗口遮挡它。")
    if not user32.IsWindowEnabled(hwnd) or user32.IsHungAppWindow(hwnd):
        raise RuntimeError("eNSP 主窗口不可用，请先处理弹窗或等待窗口恢复响应。")


def window_frame(hwnd: int) -> dict:
    rect = wintypes.RECT()
    client = wintypes.RECT()
    origin = wintypes.POINT()
    if not (user32.GetWindowRect(hwnd, ctypes.byref(rect))
            and user32.GetClientRect(hwnd, ctypes.byref(client))
            and user32.ClientToScreen(hwnd, ctypes.byref(origin))):
        raise RuntimeError("读取 eNSP 窗口尺寸失败。")
    return {
        "hwnd": hwnd,
        "left": rect.left,
        "top": rect.top,
        "right": rect.right,
        "bottom": rect.bottom,
        "clientWidth": client.right,
        "clientHeight": client.bottom,
        "clientTop": origin.y - rect.top,
    }


def _on_toolbar(frame: dict, x: int, y: int) -> bool:
    return 0 <= x < frame["right"] - frame["left"] and 28 <= y < min(88, frame["clientTop"])


def post_start(hwnd: int, pid: int, frame: dict, point: tuple[int, int]) -> None:
    """eNSP 1.2.00.510 把启动图标画在 HTCAPTION 中，没有独立按钮 HWND。"""
    check_window(hwnd, pid)
    current = window_frame(hwnd)
    if not _same_frame(frame, current) or not _on_toolbar(current, *point):
        raise RuntimeError("窗口尺寸变化或启动坐标不在工具栏内，未发送启动消息。")
    # 非客户区消息使用有符号的屏幕坐标。窗口可能在测量后被移动，不能复用旧原点。
    x, y = current["left"] + point[0], current["top"] + point[1]
    if not (-32768 <= x <= 32767 and -32768 <= y <= 32767):
        raise RuntimeError("eNSP 窗口超出 Win32 消息坐标范围。")
    coords = (x & 0xFFFF) | ((y & 0xFFFF) << 16)
    # 只通知目标窗口。按下时不使用 HTCAPTION，避免默认处理器进入标题栏拖动。
    for message, hit in ((WM_NCMOUSEMOVE, HTCAPTION), (WM_NCLBUTTONDOWN, HTNOWHERE), (WM_NCLBUTTONUP, HTNOWHERE)):
        if not user32.PostMessageW(hwnd, message, hit, coords):
            raise RuntimeError(f"eNSP 后台消息 0x{message:04X} 发送失败，请检查窗口状态和进程权限。")


def locate_toolbar(hwnd: int) -> dict[str, dict[str, int]]:
    # 启动按钮在标题栏下的工具栏上，属于窗口非客户区，客户区截图里没有它。
    frame = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(frame))
    width = frame.right - frame.left
    height = 100
    if width < 100:
        raise RuntimeError("eNSP 窗口还没有展开，无法测量工具栏按钮。")
    raw = _capture(hwnd, width, height)
    greens = [
        (x, y)
        for y in range(28, 88)
        for x in range(width)
        if _green(raw, width, x, y)
    ]
    # 1.2 的绿色三角形约 58 像素；不要在图标不可见时误选较小的绿色文件图标。
    start = _compact_center(greens, min_count=45)
    if start is None:
        raise RuntimeError("没有在工具栏上找到绿色的启动按钮。可以手动把按钮坐标传给 start_x、start_y。")
    reds = [
        (x, y)
        for y in range(start[1] - 16, min(height, start[1] + 18))
        for x in range(start[0] + 12, min(width, start[0] + 80))
        if _red(raw, width, x, y)
    ]
    buttons = {"start_devices": {"x": start[0], "y": start[1]}}
    stop = _compact_center(reds, min_count=8)
    if stop is not None:
        buttons["stop_devices"] = {"x": stop[0], "y": stop[1]}
    return buttons


def ensure_buttons(workspace: Path | None, hwnd: int, point: tuple[int, int] | None = None) -> dict:
    """仅在窗口尺寸匹配时复用工具栏坐标，不改变窗口大小和前台焦点。"""
    frame = window_frame(hwnd)
    layout = load_layout(workspace) if workspace else {}
    buttons = layout.get("buttons")
    saved = buttons.get("start_devices") if isinstance(buttons, dict) else None
    if point is not None:
        source = "given"
        buttons = {"start_devices": {"x": point[0], "y": point[1]}}
    elif (isinstance(saved, dict) and isinstance(layout.get("frame"), dict)
          and _same_frame(layout["frame"], frame)
          and isinstance(saved.get("x"), int) and isinstance(saved.get("y"), int)
          and _on_toolbar(frame, saved["x"], saved["y"])):
        source = "saved"
    else:
        source = "measured"
        buttons = locate_toolbar(hwnd)
    if not _on_toolbar(frame, *button_point(buttons, "start_devices")):
        raise ValueError("启动按钮坐标必须在 eNSP 工具栏内，且相对窗口外框左上角。")
    if workspace and source != "saved":
        save_buttons(workspace, buttons, frame)
    return {"source": source, "frame": frame, "buttons": buttons,
            "path": str(layout_path(workspace)) if workspace else None}


def _same_frame(saved: dict, frame: dict) -> bool:
    return (
        saved.get("clientWidth") == frame.get("clientWidth")
        and saved.get("clientHeight") == frame.get("clientHeight")
    )


def button_point(buttons: dict, name: str) -> tuple[int, int]:
    item = buttons.get(name)
    if not item:
        raise RuntimeError(f"还没有记录按钮 {name} 的位置。")
    return int(item["x"]), int(item["y"])


def _green(raw: bytes, width: int, x: int, y: int) -> bool:
    blue, green, red = _pixel(raw, width, x, y)
    return green >= 190 and green >= blue + 50 and green >= red + 10 and blue < 190


def _red(raw: bytes, width: int, x: int, y: int) -> bool:
    blue, green, red = _pixel(raw, width, x, y)
    return red > 150 and red > green + 30 and blue < 80


def _pixel(raw: bytes, width: int, x: int, y: int) -> tuple[int, int, int]:
    index = (y * width + x) * 4
    return raw[index], raw[index + 1], raw[index + 2]


def _compact_center(points: list[tuple[int, int]], min_count: int = 12) -> tuple[int, int] | None:
    best: list[tuple[int, int]] | None = None
    for group in _components(points):
        xs = [item[0] for item in group]
        ys = [item[1] for item in group]
        if len(group) < min_count or max(xs) - min(xs) > 48 or max(ys) - min(ys) > 36:
            continue
        if best is None or len(group) > len(best):
            best = group
    if not best:
        return None
    xs = [item[0] for item in best]
    ys = [item[1] for item in best]
    return (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2


def _components(points: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    remaining = set(points)
    groups = []
    while remaining:
        seed = remaining.pop()
        stack = [seed]
        group = [seed]
        while stack:
            x, y = stack.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nxt = (x + dx, y + dy)
                    if nxt in remaining:
                        remaining.remove(nxt)
                        stack.append(nxt)
                        group.append(nxt)
        groups.append(group)
    return groups


def _capture(hwnd: int, width: int, height: int) -> bytes:
    # 让 eNSP 绘制自己的窗口，避免把遮挡它的其他应用的像素识别为启动按钮。
    hdc = user32.GetWindowDC(hwnd)
    memory = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    try:
        if not hdc or not memory or not bitmap:
            raise RuntimeError("无法创建 eNSP 工具栏位图。")
        previous = gdi32.SelectObject(memory, bitmap)
        try:
            if not previous or not user32.PrintWindow(hwnd, memory, 0):
                raise RuntimeError("无法在后台读取 eNSP 工具栏。")
        finally:
            gdi32.SelectObject(memory, previous)
        info = BITMAPINFOHEADER()
        info.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.biWidth = width
        info.biHeight = -height
        info.biPlanes = 1
        info.biBitCount = 32
        buffer = ctypes.create_string_buffer(width * height * 4)
        if gdi32.GetDIBits(memory, bitmap, 0, height, buffer, ctypes.byref(info), 0) != height:
            raise RuntimeError("读取 eNSP 工具栏像素失败。")
        return buffer.raw
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(hwnd, hdc)
