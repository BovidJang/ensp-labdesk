"""Offline topology editing and deterministic comparison against a declared reference."""
from __future__ import annotations

import ipaddress
import re
from collections import defaultdict

from ensp_labdesk import models, report, topo


def move(root, device, x, y):
    x, y = topo._number(x, "x"), topo._number(y, "y")
    device.attrib.update(cx=f"{x:.6f}", cy=f"{y:.6f}", edit_left=str(int(x + 27)), edit_top=str(int(y + 54)))
    for line in root.findall("./lines/line"):
        pair = line.find("interfacePair")
        if pair is None:
            continue
        for key, side, offset in (("srcDeviceID", "src", 36), ("destDeviceID", "tar", -36)):
            if line.get(key) == device.get("id"):
                pair.set(f"{side}BoundRect_X", f"{x + offset:.6f}")
                pair.set(f"{side}BoundRect_Y", f"{y:.6f}")
                pair.set(f"{side}BoundRectIsMoved", "0")


def update(root, name, new_name=None, x=None, y=None, terminal=None):
    device = topo.find(root, name)
    if new_name is not None and new_name != name:
        if not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{1,32}", new_name):
            raise ValueError("设备名称不合法")
        if any(d.get("name") == new_name for d in root.findall("./devices/dev")):
            raise ValueError("设备名称重复")
        device.set("name", new_name)
    if x is not None or y is not None:
        move(root, device, device.get("cx", 0) if x is None else x, device.get("cy", 0) if y is None else y)
    if terminal:
        topo.set_terminal(root, device.get("name"), **terminal)
    return {"ok": True, "device": device.get("name")}


def disconnect(root, left, right, left_port, right_port):
    first, second = topo.find(root, left), topo.find(root, right)
    matches = []
    for line in root.findall("./lines/line"):
        src, dst = line.get("srcDeviceID"), line.get("destDeviceID")
        pair = line.find("interfacePair")
        if {src, dst} != {first.get("id"), second.get("id")} or pair is None:
            continue
        sides = ("srcIndex", "tarIndex") if src == first.get("id") else ("tarIndex", "srcIndex")
        if all(not token or models.get_model(dev.get("model")).port_by_token(token).index == int(pair.get(key))
               for dev, token, key in zip((first, second), (left_port, right_port), sides)):
            matches.append(line)
    if len(matches) != 1:
        raise ValueError("没有唯一匹配的连线，请核对设备及两端接口。")
    root.find("lines").remove(matches[0])
    return {"ok": True, "disconnected": [left, right]}


def remove(root, name):
    device = topo.find(root, name)
    lines = [line for line in root.findall("./lines/line")
             if device.get("id") in (line.get("srcDeviceID"), line.get("destDeviceID"))]
    for line in lines:
        root.find("lines").remove(line)
    root.find("devices").remove(device)
    return {"ok": True, "removed": name, "removedLinks": len(lines)}


def layout(root, columns):
    if not 1 <= columns <= 32:
        raise ValueError("columns 需在 1–32 之间")
    groups = defaultdict(list)
    for dev in root.findall("./devices/dev"):
        model = models.get_model(dev.get("model"))
        rank = 0 if model.name.startswith(("AR", "USG", "Cloud")) else (1 if model.has_console else 2)
        groups[rank].append(dev)
    y = 120
    for rank in sorted(groups):
        devices = groups[rank]
        for i in range(0, len(devices), columns):
            row = devices[i:i+columns]
            for col, dev in enumerate(row):
                move(root, dev, 140 + (col + (min(columns, max(map(len, groups.values()))) - len(row)) / 2) * 220, y)
            y += 180
    return {"ok": True, "moved": sum(map(len, groups.values()))}


def validate(root):
    errors, warnings = [], []
    devices, addresses, consoles, names, used = {}, {}, set(), set(), set()
    if root.tag != "topo" or not root.findall("./devices/dev"):
        errors.append("工程没有设备或不是 eNSP 拓扑")
    for device in root.findall("./devices/dev"):
        name, uid = device.get("name"), device.get("id")
        if not name or name in names or not uid or uid in devices:
            errors.append(f"{name} 名称或设备 ID 缺失/重复")
        names.add(name)
        try:
            model = models.get_model(device.get("model", ""))
            devices[uid] = model
            port = int(device.get("com_port") or 0)
            if (model.has_console and (not 2000 <= port <= 2099 or port in consoles)) or (not model.has_console and port):
                errors.append(f"{name} 的命令行端口不合法或重复")
            consoles.add(port)
            cfg = device.get("settings", "")
            address = report.terminal_address(cfg)
            if not address or report._field(cfg, "simpc_dhcp_state") == "1":
                if model.settings in {"pc", "server", "client", "sta"}:
                    warnings.append(f"{name} 没有可静态验证的 IPv4 地址")
                continue
            ip = address["ip"]
            network = ipaddress.IPv4Interface(f"{ip}/{address['mask']}").network
            if ip in addresses:
                errors.append(f"{name} 与 {addresses[ip]} IPv4 地址重复：{ip}")
            addresses[ip] = name
            if network.prefixlen < 31 and ipaddress.IPv4Address(ip) in (network.network_address, network.broadcast_address):
                errors.append(f"{name} 使用了网络或广播地址")
            gateway = address["gateway"]
            if gateway and gateway != "0.0.0.0" and (ipaddress.IPv4Address(gateway) not in network or gateway == ip):
                errors.append(f"{name} 网关与主机相同或不在本子网")
        except (ValueError, TypeError) as exc:
            errors.append(f"{name} 设备或地址异常：{exc}")
    for index, line in enumerate(root.findall("./lines/line"), 1):
        pair = line.find("interfacePair")
        src, dst = line.get("srcDeviceID"), line.get("destDeviceID")
        if pair is None or src == dst or src not in devices or dst not in devices:
            errors.append(f"连线 {index} 缺失端点、自连或没有接口对")
            continue
        types = set()
        for uid, key in ((src, "srcIndex"), (dst, "tarIndex")):
            number = pair.get(key, "")
            if not number.isdecimal() or int(number) >= len(devices[uid].ports):
                errors.append(f"连线 {index} 接口不存在")
                continue
            endpoint = (uid, int(number))
            if endpoint in used:
                errors.append(f"连线 {index} 重复占用接口")
            used.add(endpoint)
            types.add(devices[uid].ports[int(number)].line_type)
        if len(types) > 1:
            errors.append(f"连线 {index} 接口类型不匹配")
    linked = {uid for uid, _ in used}
    for dev in root.findall("./devices/dev"):
        if dev.get("id") not in linked and dev.get("model") != "STA":
            warnings.append(f"{dev.get('name')} 没有有线连接")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "deviceCount": len(devices), "linkCount": len(root.findall('./lines/line'))}


def reference_from_mermaid(text):
    """Strict simple graph subset. Never interpret a partially parsed diagram as the whole reference."""
    names, links = {}, []
    for row in re.split(r"[;\n]", text):
        row = row.strip()
        if not row or re.fullmatch(r"(?:flowchart|graph)\s+(?:LR|RL|TD|TB|BT)", row):
            continue
        if not re.fullmatch(r"[\w]+(?:\s*(?:-->|---|==>)\s*[\w]+)*", row):
            raise ValueError("该 Mermaid 含复杂标注，请传结构化 expected.devices 和 expected.links。")
        nodes = re.split(r"\s*(?:-->|---|==>)\s*", row)
        names.update(dict.fromkeys(nodes))
        links.extend({"left": a, "right": b} for a, b in zip(nodes, nodes[1:]))
    return {"devices": [{"name": name} for name in names], "links": links}


def diff(root, expected):
    actual = topo.inspect(root)
    by_name = {d["name"]: d for d in actual["devices"]}
    if not isinstance(expected.get("devices"), list) or not expected["devices"]:
        raise ValueError("expected.devices 需为非空设备列表")
    wanted = {d["name"]: d for d in expected["devices"]}
    if len(wanted) != len(expected["devices"]):
        raise ValueError("expected.devices 有重名设备")
    changed = []
    for name in sorted(wanted.keys() & by_name.keys()):
        device = by_name[name]
        addr = report.terminal_address(device.get("settings", ""))
        for key in ("model", "ip", "mask", "gateway", "x", "y"):
            if key not in wanted[name]:
                continue
            value = wanted[name][key]
            if key == "mask":
                value = topo._mask(value)
            elif key == "model":
                value = models.get_model(value).name
            elif key in ("x", "y"):
                value = float(f"{float(value):.6f}")  # eNSP stores coordinates at six decimal places
            found = device.get(key, addr.get(key))
            if value != found:
                changed.append({"name": name, "field": key, "expected": value, "actual": found})
    remaining = list(actual["links"]) if "links" in expected else []
    missing = []

    def endpoint_matches(link, target, side, key):
        name = link[side]
        if name != target[key]:
            return False
        token = target.get(key + "Port") or target.get(key + "Interface")
        if not token:
            return True
        model = models.get_model(by_name[name]["model"])
        try:
            return model.port_by_token(token).short == link[side + "Interface"]
        except ValueError:
            return False  # the actual device may be a different model

    def matches(link, target):
        for left, right in (("left", "right"), ("right", "left")):
            if endpoint_matches(link, target, left, "left") and endpoint_matches(link, target, right, "right"):
                return True
        return False
    for target in sorted(expected.get("links", []), key=lambda link: -len(link)):
        found = next((link for link in remaining if matches(link, target)), None)
        if found:
            remaining.remove(found)
        else:
            missing.append(target)
    delta = {"missingDevices": sorted(wanted.keys()-by_name.keys()), "extraDevices": sorted(by_name.keys()-wanted.keys()),
             "changedDevices": changed, "missingLinks": missing, "extraLinks": remaining}
    return {"ok": not any(delta.values()), **delta}
