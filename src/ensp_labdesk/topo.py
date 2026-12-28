"""读写 eNSP 1.2 的 .topo 文件。"""

from __future__ import annotations

import ipaddress
import math
import random
import re
import uuid
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET

from ensp_labdesk.models import KINDS, get_model, port_ranges
from ensp_labdesk.storage import atomic_write, task_file

_RANDOM = random.SystemRandom()

_SERVER_FIELDS = {"ip": "ipaddr", "mask": "ipmask", "gateway": "gateway", "dns1": "ipv4dns"}
_TERMINAL_FIELDS = {
    "pc": {"ip": "simpc_ip", "mask": "simpc_mask", "gateway": "simpc_gateway",
           "dns1": "simpc_dns1", "dns2": "simpc_dns2", "dhcp": "simpc_dhcp_state"},
    "sta": {"ip": "simsta_ip", "mask": "simsta_mask", "gateway": "simsta_gateway"},
    "server": _SERVER_FIELDS,
    "client": _SERVER_FIELDS,
}


def new_mac(prefix: str) -> str:
    tail = "-".join(f"{_RANDOM.randrange(256):02X}" for _ in range(3))
    return f"{prefix}-{tail}"


def new_ap_sn() -> str:
    return "210235448310" + "".join(_RANDOM.choice("0123456789ABCDEF") for _ in range(8))


def load(path: Path) -> ET.Element:
    raw = path.read_bytes()
    last_error: Exception | None = None
    for encoding in ("utf-8", "utf-16", "gb18030"):
        try:
            text = raw.decode(encoding)
            return ET.fromstring(text.lstrip("\ufeff"))
        except (UnicodeDecodeError, ET.ParseError) as exc:
            last_error = exc
    raise ValueError(f"无法解析拓扑文件 {path}：{last_error}")


def save(path: Path, root: ET.Element) -> None:
    path = task_file(path)
    _indent(root)
    body = ET.tostring(root, encoding="unicode")
    text = '<?xml version="1.0" encoding="UNICODE" ?>\r\n' + body.replace("\n", "\r\n") + "\r\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    task_file(path.with_suffix(path.suffix + ".tmp"))  # reject unsafe legacy staging paths
    atomic_write(path, text)


def create(path: Path) -> ET.Element:
    root = ET.Element("topo", {"version": "1.2.00.510"})
    ET.SubElement(root, "devices")
    ET.SubElement(root, "lines")
    ET.SubElement(root, "shapes")
    ET.SubElement(root, "txttips")
    save(path, root)
    return root


def add_device(root, model_name, name, *, ip=None, mask=None, gateway=None, dns1=None, dns2=None, dhcp=False, x=None, y=None):
    model = get_model(model_name)
    if not isinstance(dhcp, bool):
        raise ValueError("dhcp 必须是布尔值")
    if model.settings not in _TERMINAL_FIELDS:
        supplied = (ip, mask, gateway, dns1, dns2)
        if any(value not in (None, "") for value in supplied) or dhcp:
            raise ValueError(f"{model.name} 不支持在建图时写入终端地址，请使用 device_push_config 配置设备接口")
    else:
        for field, value in (("dns1", dns1), ("dns2", dns2), ("dhcp", dhcp)):
            if value and field not in _TERMINAL_FIELDS[model.settings]:
                raise ValueError(f"{model.name} 不支持参数 {field}")
    devices = _devices(root)
    if any(item.get("name") == name for item in devices.findall("dev")):
        raise ValueError(f"已有同名设备 {name}")
    if not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{1,32}", name):
        raise ValueError("设备名只能包含字母、数字、下划线、短横线或中文，最长 32 个字符")
    ip = _ipv4(ip, "ip")
    mask = _mask(mask)
    gateway = _ipv4(gateway, "gateway")
    dns1 = _ipv4(dns1, "dns1")
    dns2 = _ipv4(dns2, "dns2")
    index = len(devices.findall("dev"))
    cx = 160.0 + (index % 4) * 220.0 if x is None else _number(x, "x")
    cy = 150.0 + (index // 4) * 180.0 if y is None else _number(y, "y")
    mac = _mac_for(model)
    port = 0 if not model.has_console else _next_console(devices)
    device = ET.SubElement(devices, "dev", {
        "id": str(uuid.uuid4()).upper(),
        "name": name,
        "poe": "0",
        "model": model.name,
        "settings": _settings(model, mac, ip, mask, gateway, dns1, dns2, dhcp),
        "system_mac": "" if model.name == "Cloud" else mac,
        "com_port": str(port),
        "bootmode": "0",
        "cx": f"{cx:.6f}",
        "cy": f"{cy:.6f}",
        "edit_left": str(int(cx + 27)),
        "edit_top": str(int(cy + 54)),
    })
    slot = ET.SubElement(device, "slot", {"number": "slot17", "isMainBoard": "1"})
    for kind, count in model.groups:
        _full, iface_name, sztype, _line = KINDS[kind]
        ET.SubElement(slot, "interface", {"sztype": sztype, "interfacename": iface_name, "count": str(count)})
    return describe_device(device)


def set_terminal(root, name, *, ip=None, mask=None, gateway=None, dns1=None, dns2=None, dhcp=None):
    device = find(root, name)
    model = get_model(device.get("model", ""))
    if model.settings not in _TERMINAL_FIELDS:
        raise ValueError(f"{name} 是 {model.name}，基础配置只适用于 PC、Server、Client、STA")
    keys = _TERMINAL_FIELDS[model.settings]
    values = {"ip": ip, "mask": mask, "gateway": gateway, "dns1": dns1, "dns2": dns2, "dhcp": dhcp}
    settings = device.get("settings", "")
    for label, value in values.items():
        if value is None:
            continue
        key = keys.get(label)
        if key is None:
            raise ValueError(f"{model.name} 不支持参数 {label}")
        if label == "dhcp":
            if not isinstance(value, bool):
                raise ValueError("dhcp 必须是布尔值")
            new = str(int(value))
        else:
            new = (_mask(value) if label == "mask" else _ipv4(value, label)) or "0.0.0.0"
        settings, count = re.subn(rf"(?<!\S)-{key}\s+\S+", f"-{key} {new}", settings)
        if not count:
            settings += f" -{key} {new} "
    device.set("settings", settings)
    return describe_device(device)


def connect(root, left, right, left_port, right_port):
    src = find(root, left)
    dst = find(root, right)
    if src.get("id") == dst.get("id"):
        raise ValueError("不能把设备连到它自己")
    src_model = get_model(src.get("model", ""))
    dst_model = get_model(dst.get("model", ""))
    if "sta" in {src_model.settings, dst_model.settings}:
        raise ValueError("STA 是无线终端，不能拉网线")
    used = used_ports(root)
    src_iface = pick(src, src_model, left_port, used)
    dst_iface = pick(dst, dst_model, right_port, used)
    if src_iface.line_type != dst_iface.line_type:
        raise ValueError(
            f"接口类型不匹配：{left} 的 {src_iface.name} 是 {src_iface.line_type} 接口，"
            f"{right} 的 {dst_iface.name} 是 {dst_iface.line_type} 接口，两者不能直接连线"
        )
    line_type = src_iface.line_type
    sx, sy = float(src.get("cx", "0")), float(src.get("cy", "0"))
    dx, dy = float(dst.get("cx", "0")), float(dst.get("cy", "0"))
    lines = root.find("lines")
    if lines is None:
        lines = ET.SubElement(root, "lines")
    line = ET.SubElement(lines, "line", {"srcDeviceID": src.get("id", ""), "destDeviceID": dst.get("id", "")})
    ET.SubElement(line, "interfacePair", {
        "lineName": line_type,
        "srcIndex": str(src_iface.index),
        "srcBoundRectIsMoved": "0",
        "srcBoundRect_X": f"{sx + 36:.6f}",
        "srcBoundRect_Y": f"{sy:.6f}",
        "srcOffset_X": "0.000000",
        "srcOffset_Y": "0.000000",
        "tarIndex": str(dst_iface.index),
        "tarBoundRectIsMoved": "0",
        "tarBoundRect_X": f"{dx - 36:.6f}",
        "tarBoundRect_Y": f"{dy:.6f}",
        "tarOffset_X": "0.000000",
        "tarOffset_Y": "0.000000",
    })
    return {"left": left, "leftInterface": src_iface.name, "right": right, "rightInterface": dst_iface.name, "line": line_type}


def labels(root):
    return [{"text": item.get("content", ""), "x": int(float(item.get("left", "0"))),
             "y": int(float(item.get("top", "0")))} for item in root.findall("./txttips/txttip")]


def add_label(root, text, x, y):
    left, top = int(_number(x, "x")), int(_number(y, "y"))
    label = {"text": text, "x": left, "y": top}
    if label in labels(root):
        return label
    tips = root.find("txttips")
    if tips is None:
        tips = ET.SubElement(root, "txttips")
    cells = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)
    ET.SubElement(tips, "txttip", left=str(left), top=str(top), right=str(left + 12 + cells*8), bottom=str(top+22),
                  content=text, fontname="Consolas", fontstyle="0", editsize="100", txtcolor="-16777216",
                  txtbkcolor="-128", charset="1")
    return label


def inspect(root):
    used = used_ports(root)
    devices = []
    id_model = {}
    id_name = {}
    for device in _devices(root).findall("dev"):
        model = get_model(device.get("model", ""))
        item = {
            "name": device.get("name", ""),
            "model": model.name,
            "consolePort": int(device.get("com_port", "0") or 0),
            "x": float(device.get("cx", "0")), "y": float(device.get("cy", "0")),
            "freeInterfaces": port_ranges([port for port in model.ports if (device.get("id"), port.index) not in used]),
        }
        settings = device.get("settings", "")
        if settings:
            item["settings"] = settings
        devices.append(item)
        id_model[device.get("id")] = model
        id_name[device.get("id")] = device.get("name")
    links = []
    for line in root.findall("./lines/line"):
        pair = line.find("interfacePair")
        src_id, dst_id = line.get("srcDeviceID", ""), line.get("destDeviceID", "")
        if pair is None or src_id not in id_model or dst_id not in id_model:
            continue
        links.append({
            "left": id_name[src_id],
            "leftInterface": port_name(id_model[src_id], int(pair.get("srcIndex", "0"))),
            "right": id_name[dst_id],
            "rightInterface": port_name(id_model[dst_id], int(pair.get("tarIndex", "0"))),
        })
    return {"devices": devices, "links": links, "labels": labels(root)}


def describe_device(device):
    model = get_model(device.get("model", ""))
    return {
        "name": device.get("name", ""),
        "model": model.name,
        "category": model.category,
        "consolePort": int(device.get("com_port", "0") or 0),
        "hasConsole": model.has_console,
        "settings": device.get("settings", ""),
        "interfaces": [port.name for port in model.ports],
    }


def console_port(root, name):
    device = find(root, name)
    port = int(device.get("com_port", "0") or 0)
    if port <= 0:
        raise ValueError(f"{name} 没有命令行端口")
    return port


def find(root, name):
    for device in _devices(root).findall("dev"):
        if device.get("name") == name:
            return device
    raise ValueError(f"拓扑里没有设备 {name}")


def _devices(root):
    devices = root.find("devices")
    if devices is None:
        devices = ET.SubElement(root, "devices")
    return devices


def _next_console(devices):
    used = {int(device.get("com_port", "0") or 0) for device in devices.findall("dev")}
    port = 2000
    while port in used:
        port += 1
    if port > 2099:
        raise ValueError("当前工程的 Console 端口已用完")
    return port


def used_ports(root):
    used = set()
    for line in root.findall("./lines/line"):
        pair = line.find("interfacePair")
        if pair is None:
            continue
        used.add((line.get("srcDeviceID", ""), int(pair.get("srcIndex", "0"))))
        used.add((line.get("destDeviceID", ""), int(pair.get("tarIndex", "0"))))
    return used


def pick(device, model, token, used):
    if token:
        port = model.port_by_token(token)
        if (device.get("id"), port.index) in used:
            raise ValueError(f"{device.get('name')} 的 {port.name} 已经连过线")
        return port
    for port in model.ports:
        if (device.get("id"), port.index) not in used:
            return port
    raise ValueError(f"{device.get('name')} 没有空闲接口")


def port_name(model, index):
    for port in model.ports:
        if port.index == index:
            return port.short
    return str(index)


def _mac_for(model):
    if model.name == "Cloud":
        return ""
    if model.name.startswith("S"):
        return new_mac("4C-1F-CC")
    if model.settings in {"pc", "server", "client", "sta"}:
        return new_mac("54-89-98")
    return new_mac("00-E0-FC")


def _settings(model, mac, ip, mask, gateway, dns1, dns2, dhcp):
    ip = ip or "0.0.0.0"
    mask = mask or "0.0.0.0"
    gateway = gateway or "0.0.0.0"
    dns1 = dns1 or "0.0.0.0"
    dns2 = dns2 or "0.0.0.0"
    if model.settings == "pc":
        return (
            f" -simpc_ip {ip}  -simpc_mask {mask}  -simpc_gateway {gateway} "
            f" -simpc_mac {mac}  -simpc_mc_dstip 0.0.0.0  -simpc_mc_dstmac 00-00-00-00-00-00 "
            f" -simpc_dns1 {dns1}  -simpc_dns2 {dns2}  -simpc_ipv6 ::  -simpc_prefix 128 "
            f" -simpc_gatewayv6 ::  -simpc_dhcp_state {1 if dhcp else 0}  -simpc_dhcpv6_state 0 "
            f" -simpc_dns_auto_state 0 "
        )
    if model.settings in {"server", "client"}:
        return (
            f"-domain 0 -eth {mac} -ipaddr {ip} -ipmask {mask} -gateway {gateway} "
            f"-ipv6addr 2000::2 -ipv6gateway 2000::1 -prefixlen 64 -ipv4dns {dns1} "
            "-ipv6dns 3000::1 -dnslist NULL"
        )
    if model.settings == "sta":
        return f" -simsta_ip {ip}  -simsta_mask {mask}  -simsta_gateway {gateway}  -simsta_mac {mac}  -simsta_check 0 "
    if model.settings == "ap":
        return f" -apMac {mac} -apSN {new_ap_sn()}"
    return ""



def _ipv4(value, label: str) -> str | None:
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    try:
        return str(ipaddress.IPv4Address(text))
    except ValueError:
        raise ValueError(f"{label} 不是合法的 IPv4 地址：{value!r}") from None


def _mask(value) -> str | None:
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    if text.isdigit():
        prefix = int(text)
        if not 0 <= prefix <= 32:
            raise ValueError(f"掩码不合法：{value!r}，前缀长度应在 0 到 32 之间")
        text = str(prefix)
    try:
        return str(ipaddress.IPv4Network(f"0.0.0.0/{text}").netmask)
    except ValueError:
        raise ValueError(f"掩码不合法：{value!r}，应为 255.255.255.0 这样的子网掩码或 0–32 的前缀长度") from None


def _number(value, label: str) -> float:
    try:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError
        return number
    except (TypeError, ValueError):
        raise ValueError(f"{label} 必须是数字：{value!r}") from None


def _indent(element, level=0):
    pad = "\n" + "    " * level
    if len(element):
        if not element.text or not element.text.strip():
            element.text = pad + "    "
        for child in element:
            _indent(child, level + 1)
        if not element.tail or not element.tail.strip():
            element.tail = pad
    elif level and (not element.tail or not element.tail.strip()):
        element.tail = pad
