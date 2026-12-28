"""统一约束 eNSP 任务的拓扑、派生文件和运行时工作目录。"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path


def _project_root() -> Path:
    package = Path(__file__).resolve().parent
    if package.parent.name == "src":
        return package.parent.parent
    for parent in package.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "src" / "ensp_labdesk").is_dir():
            return parent
    # 非可编辑安装没有仓库标记，至少保护安装目录。
    return package.parent if package.parent.name == "site-packages" else package


PROJECT = _project_root()
_local_lock = threading.RLock()


def workspace() -> Path:
    """显式配置优先；从源码目录启动时，默认用仓库旁边而非仓库内的 labs。"""
    configured = os.environ.get("ENSP_WORKSPACE", "").strip()
    if configured:
        root = Path(configured).expanduser().resolve()
    else:
        base = Path.cwd().resolve()
        if base.is_relative_to(PROJECT):
            base = PROJECT.parent
        root = (base if base.name.lower() == "labs" else base / "labs").resolve()
    if root.is_relative_to(PROJECT) or PROJECT.is_relative_to(root):
        raise RuntimeError("ENSP_WORKSPACE 必须是独立的实验目录，不能位于 MCP 目录内，也不能包含 MCP 目录。")
    if sys.prefix != sys.base_prefix and root.is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("实验目录不能放在 MCP 的 Python 虚拟环境内。")
    return root


def task_file(path: Path) -> Path:
    """每个实际写入目标单独校验，包括已存在的旁文件、链接和临时文件。"""
    root = workspace()
    candidate = root / path
    target = candidate.resolve()
    if root not in target.parents or target.is_relative_to(PROJECT):
        raise ValueError(f"任务文件只能放在实验目录内：{root}")
    if candidate.is_symlink() or (target.exists() and (not target.is_file() or target.stat().st_nlink > 1)):
        raise ValueError(f"任务文件必须是独立的普通文件，不能是目录或链接：{candidate}")
    return target


def topology_path(value: str) -> Path:
    raw = Path(value).expanduser()
    if raw.suffix.lower() != ".topo" or raw.stem in {".", ".."} or ".." in raw.parts:
        raise ValueError("请使用以 .topo 结尾且不含上级目录的拓扑路径。")
    path = task_file(raw)
    # 新任务按拓扑名分目录；保留已有平铺工程和已创建计划的原始路径。
    if path.parent == workspace() and not path.exists() and not path.with_suffix(".plan.json").exists():
        path = task_file(path.parent / path.stem / path.name)
    return path


def configure_runtime() -> None:
    """只改变 MCP 子进程，避免相对路径和临时文件落在源码目录里。"""
    root = workspace()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["ENSP_WORKSPACE"] = str(root)
    os.chdir(root)
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PIP_NO_CACHE_DIR"] = "1"
    for key in ("TMP", "TEMP", "TMPDIR"):
        os.environ[key] = str(root)
    tempfile.tempdir = str(root)


def atomic_write(path: Path, data: str | bytes) -> Path:
    """Flush a private sibling, then replace the target on the same volume."""
    import uuid
    path = task_file(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = task_file(path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp"))
    handle = temp.open("xb")
    try:
        with handle:
            handle.write(data.encode("utf-8") if isinstance(data, str) else data)
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(task_file(path))
    finally:
        temp.unlink(missing_ok=True)
    return path


@contextmanager
def task_lock(path: Path | None):
    """Nonblocking inter-process guard; None serializes interaction with the single desktop."""
    key = str(path).casefold() if path else "ensp-desktop"
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        name = "Local\\ensp-labdesk-" + hashlib.sha256(key.encode()).hexdigest()
        handle = kernel.CreateMutexW(None, False, name)
        if not handle:
            raise OSError("无法创建任务锁")
        try:
            if kernel.WaitForSingleObject(handle, 0) not in (0, 0x80):
                raise BlockingIOError("任务或桌面正在使用，请稍后重试。")
            try:
                yield
            finally:
                kernel.ReleaseMutex(handle)
        finally:
            kernel.CloseHandle(handle)
    else:
        # Non-Windows development/test environments: no desktop backend or lock files.
        with _local_lock:
            yield
