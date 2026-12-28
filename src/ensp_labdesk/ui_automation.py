"""通过 Windows 自带的 UI Automation 调用 eNSP 启动按钮，不模拟桌面输入。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

# 在独立的 MTA 进程里调用 .NET UIAutomationClient，避免提供程序阻塞 MCP。
# 只有在确定没有调用 Invoke 时，才可以继续尝试自绘工具栏。
_INVOKE_START = r"""
$ErrorActionPreference = 'Stop'
try { Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes }
catch { return 'unavailable' }
$element = [System.Windows.Automation.AutomationElement]
$root = $element::FromHandle([IntPtr]$windowHandle)
if ($root.Current.ProcessId -ne $windowPid) { return 'changed' }
$condition = [System.Windows.Automation.PropertyCondition]::new(
    $element::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
$scope = [System.Windows.Automation.TreeScope]::Descendants
$buttons = @($root.FindAll($scope, $condition) | Where-Object {
    $info = $_.Current
    $label = $info.Name -replace '[&\s]', '' -replace '\([A-Z]\)$', ''
    $info.ProcessId -eq $windowPid -and
        $label -match '^(启动((全部|所有)?设备)?|全部启动|Start(All)?(Devices?)?)$'
})
if (!$buttons.Count) { return 'not_found' }
if ($buttons.Count -ne 1) { return 'ambiguous' }
$button = $buttons[0]
if (!$button.Current.IsEnabled -or $button.Current.IsOffscreen) { return 'disabled' }
$pattern = $null
if (!$button.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) {
    return 'unsupported'
}
$pattern.Invoke()
return 'invoked'
"""


def invoke_start(hwnd: int, pid: int) -> str:
    """返回 invoked 或确定未触发操作的原因。结果不明时禁止再发送一次启动。"""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = f"$windowHandle={int(hwnd)}; $windowPid={int(pid)};\n" + _INVOKE_START
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Mta", "-Command", script],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError:
        return "unavailable"
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("UI Automation 超时，无法确认是否已启动，未重复发送启动消息。") from exc
    status = result.stdout.decode("ascii", errors="replace").strip()
    if result.returncode == 0 and status in {"invoked", "not_found", "unsupported", "unavailable"}:
        return status
    if status == "ambiguous":
        raise RuntimeError("UI Automation 找到多个启动按钮，未执行操作。")
    if status == "disabled":
        raise RuntimeError("eNSP 启动按钮不可用，请先检查弹窗或窗口状态。")
    if status == "changed":
        raise RuntimeError("eNSP 窗口已变化，请重新打开拓扑。")
    raise RuntimeError("UI Automation 调用失败，无法确认是否已启动，未重复发送启动消息。")
