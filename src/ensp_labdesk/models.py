"""本机 eNSP 1.2.00.510 使用的型号和接口编号。

接口序号对应 .topo 中 interfacePair 的 srcIndex / tarIndex，从 0 开始连续编号。
命令行里的接口名按接口种类从各自的起始编号依次累加，与 eNSP 工程中的连线序号保持一致。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

KINDS = {
    "GE": ("GigabitEthernet", "GE", "Ethernet", "Copper"),
    "Ethernet": ("Ethernet", "Ethernet", "Ethernet", "Copper"),
    "Serial": ("Serial", "Serial", "Serial", "Serial"),
}


@dataclass(frozen=True)
class Port:
    index: int
    name: str
    short: str
    kind: str
    line_type: str


@dataclass(frozen=True)
class Model:
    name: str
    category: str
    groups: tuple[tuple[str, int], ...]
    first_number: int
    has_console: bool
    settings: str
    note: str = ""
    ports: tuple[Port, ...] = ()

    def port_by_token(self, token: str) -> Port:
        text = token.strip()
        if re.fullmatch(r"\d+", text):
            index = int(text)
            for port in self.ports:
                if port.index == index:
                    return port
            raise ValueError(f"{self.name} 没有序号 {index} 的接口")
        want = _normalise(text)
        for port in self.ports:
            if _normalise(port.name) == want or _normalise(port.short) == want:
                return port
        names = ", ".join(port.short for port in self.ports) or "无"
        raise ValueError(f"{self.name} 没有接口 {token!r}。可用接口：{names}")


def _normalise(token: str) -> str:
    text = token.strip().lower().replace(" ", "")
    text = re.sub(r"^gigabitethernet", "ge", text)
    text = re.sub(r"^gigabit", "ge", text)
    text = re.sub(r"^gi(?=\d)", "ge", text)
    text = re.sub(r"^g(?=\d)", "ge", text)
    text = re.sub(r"^eth(?=\d)", "ethernet", text)
    text = re.sub(r"^e(?=\d)", "ethernet", text)
    text = re.sub(r"^s(?=\d)", "serial", text)
    return text


def _build(name, category, groups, first, console, settings, note="") -> Model:
    ports: list[Port] = []
    counters: dict[str, int] = {}
    for kind, count in groups:
        full, short, _sz, line = KINDS[kind]
        for _ in range(count):
            number = counters.get(kind, first)
            counters[kind] = number + 1
            ports.append(
                Port(len(ports), f"{full}0/0/{number}", f"{short}0/0/{number}", kind, line)
            )
    return Model(name, category, tuple(groups), first, console, settings, note, tuple(ports))


MODELS: dict[str, Model] = {
    model.name: model
    for model in (
        _build("AR1220", "路由器", (("GE", 2), ("Ethernet", 8)), 0, True, "", "GE0/0/0 起，后面是 Ethernet0/0/0 起"),
        _build("AR2220", "路由器", (("GE", 1), ("GE", 2)), 0, True, "", "GE0/0/0 到 GE0/0/2"),
        _build("AR2240", "路由器", (("GE", 1), ("GE", 2)), 0, True, "", "GE0/0/0 到 GE0/0/2，与 AR2220 的接口排布相同"),
        _build("S5700", "交换机", (("GE", 24),), 1, True, "", "GE0/0/1 到 GE0/0/24"),
        _build("S3700", "交换机", (("Ethernet", 22), ("GE", 2)), 1, True, "", "Ethernet0/0/1 起，最后两个是 GE0/0/1 和 GE0/0/2"),
        _build("AC6005", "无线控制器", (("GE", 8),), 1, True, "", "无线配置在这台设备的命令行里完成"),
        _build("AP6050", "无线接入点", (("GE", 2),), 0, True, "ap", "GE0/0/0 起，需要填写 MAC 和序列号"),
        _build("USG5500", "防火墙", (("GE", 9),), 0, True, "", "GE0/0/0 起"),
        _build("PC", "终端", (("GE", 1),), 0, False, "pc", "基础配置写在拓扑参数里，没有命令行"),
        _build("Server", "终端", (("Ethernet", 1),), 0, False, "server", "基础配置写在拓扑参数里。DNS/HTTP/FTP 页面没有单独的文件接口"),
        _build("Client", "终端", (("Ethernet", 1),), 0, False, "client", "基础配置写在拓扑参数里，含 HTTP/FTP 客户端窗口"),
        _build("STA", "无线终端", (), 0, False, "sta", "无线终端不拉网线，地址写在拓扑参数里"),
        _build("Cloud", "其它", (("Ethernet", 3),), 0, False, "", "绑定真实网卡仍要在 Cloud 窗口里手工完成"),
    )
}


def get_model(name: str) -> Model:
    if name in MODELS:
        return MODELS[name]
    folded = {key.lower(): key for key in MODELS}
    if name.lower() in folded:
        return MODELS[folded[name.lower()]]
    raise ValueError(f"未知型号 {name!r}。可用型号：{', '.join(MODELS)}")


def port_ranges(ports) -> str:
    """把接口列表压缩成范围写法，例如 GE0/0/1-24。"""
    groups: list[list] = []
    for port in ports:
        match = re.match(r"^(.*?)(\d+)$", port.short)
        if not match:
            groups.append([port.short, None, None])
            continue
        prefix, number = match.group(1), int(match.group(2))
        if groups and groups[-1][0] == prefix and groups[-1][2] is not None and groups[-1][2] + 1 == number:
            groups[-1][2] = number
        else:
            groups.append([prefix, number, number])
    parts = []
    for prefix, start, end in groups:
        if start is None:
            parts.append(prefix)
        elif start == end:
            parts.append(f"{prefix}{start}")
        else:
            parts.append(f"{prefix}{start}-{end}")
    return ", ".join(parts)
