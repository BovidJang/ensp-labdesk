"""从当前工程、本轮操作记录及可选设备回读生成一个独立的拓扑网页。"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

from ensp_labdesk import journal, plan, review_ui, topo
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import atomic_write, task_file

_BRIEF = re.compile(r"^[ \t]*(\S+)[ \t]+(\d+\.\d+\.\d+\.\d+/\d+)", re.M)


def terminal_address(settings: str) -> dict:
    """从终端的基础配置参数里取出 IP、掩码、网关。PC、STA、Server/Client 的参数名各不相同。"""
    ip = _field(settings, "simpc_ip") or _field(settings, "simsta_ip") or _field(settings, "ipaddr")
    mask = _field(settings, "simpc_mask") or _field(settings, "simsta_mask") or _field(settings, "ipmask")
    gateway = _field(settings, "simpc_gateway") or _field(settings, "simsta_gateway") or _field(settings, "gateway")
    if not ip or ip == "0.0.0.0":
        return {}
    return {"ip": ip, "mask": mask, "gateway": gateway, "text": _cidr(ip, mask)}


def _successful_config(records):
    """Only successful commands can supply fallback annotations. Batches start in system view."""
    by_name = {}
    for record in records:
        if record.get("historical") or record.get("kind") != "config" or not record.get("target"):
            continue
        lines = by_name.setdefault(record["target"], [])
        for item in record.get("commands", []):
            if isinstance(item, str):  # legacy journals
                lines.append(item)
            elif item.get("ok"):
                lines.append(item["command"])
        lines.append("return")
    return by_name


def _interface_addresses(lines):
    addresses = {}
    interface = ""
    for line in lines:
        text = " ".join(line.split())
        lower = text.lower()
        if lower.startswith("interface "):
            interface = short_interface(text[10:].replace(" ", ""))
        elif lower in ("quit", "return", "#"):
            interface = ""
        elif interface and lower.startswith("undo ip address"):
            addresses.pop(interface.lower(), None)
        elif interface and lower.startswith("ip address "):
            parts = text.split()
            if len(parts) >= 4:
                try:
                    address = ipaddress.IPv4Interface(f"{parts[2]}/{parts[3]}")
                except ValueError:
                    continue
                addresses[interface.lower()] = f"{interface} {address}"
    return list(addresses.values())


def addresses_from_records(records: list[dict]) -> dict[str, list[str]]:
    """从成功下发的配置还原接口地址，键是下发时的 target 设备名。"""
    return {name: _interface_addresses(lines) for name, lines in _successful_config(records).items()}


def addresses_from_brief(device: str, output: str) -> list[str]:
    labels = []
    for match in _BRIEF.finditer(output):
        name, cidr = match.group(1), match.group(2)
        if name.lower().startswith("inloop") or cidr.startswith("127."):
            continue
        labels.append(f"{name} {cidr}")
    return labels


def short_interface(name: str) -> str:
    name = re.sub(r"^(?:GigabitEthernet|Gigabit|gi|g)(?=\d)", "GE", name, flags=re.I)
    return re.sub(r"^(?:Ethernet|e)(?=\d)", "Eth", name, flags=re.I)


def _cidr(ip: str, mask: str) -> str:
    try:
        prefix = ipaddress.IPv4Network(f"{ip}/{mask}", strict=False).prefixlen
    except ValueError:
        return f"{ip} {mask}".strip()
    return f"{ip}/{prefix}"


def _field(settings: str, key: str) -> str:
    match = re.search(rf"-{key}\s+(\S+)", settings or "")
    return match.group(1) if match else ""


def _terminal_fields(device):
    """Only expose known terminal properties, never a raw eNSP settings string."""
    settings = device.get("settings", "")
    fields = {key: _field(settings, "simpc_" + key) or _field(settings, "simsta_" + key) or _field(settings, fallback)
              for key, fallback in (("ip", "ipaddr"), ("mask", "ipmask"), ("gateway", "gateway"))}
    fields["dns1"] = _field(settings, "simpc_dns1") or _field(settings, "ipv4dns")
    fields["dns2"] = _field(settings, "simpc_dns2")
    if device.get("model") == "PC":
        fields["dhcp"] = _field(settings, "simpc_dhcp_state") == "1"
    return {k: v for k, v in fields.items() if v not in ("", "0.0.0.0")}


def topology_state(root):
    """Use device IDs for edits across renames. Never persist raw XML or MACs."""
    view = topo.inspect(root)
    ids = {dev.get("name"): dev.get("id") for dev in root.findall("./devices/dev")}
    state = {ids[d["name"]]: {"name": d["name"], "model": d["model"],
                             "position": f"{d['x']:g}, {d['y']:g}", **_terminal_fields(d)}
             for d in view["devices"]}
    for link in view["links"]:
        for side, other in (("left", "right"), ("right", "left")):
            state[ids[link[side]]][link[side + "Interface"]] = f"{link[other]} · {link[other + 'Interface']}"
    return state


def topology_changes(before, after):
    changes = []
    for uid in dict.fromkeys([*before, *after]):
        old, new = before.get(uid, {}), after.get(uid, {})
        fields = [{"field": key, "before": old.get(key), "after": new.get(key)}
                  for key in dict.fromkeys([*old, *new]) if old.get(key) != new.get(key)]
        if fields:
            changes.append({"id": uid, "target": (new or old)["name"], "fields": fields,
                            "action": "新增设备" if not old else "移除设备" if not new else "修改设备"})
    return changes


def port_states(brief):
    """Read PHY/protocol columns in either the IP or layer-2 summary."""
    states = {}
    for line in brief.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        offset = 2 if re.fullmatch(r"(?:unassigned|[\d.]+/\d+)", parts[1], re.I) else 1
        pair = parts[offset:offset+2]
        if len(pair) == 2 and all(re.fullmatch(r"\*?(?:up|down)(?:\(\w+\))?", v, re.I) for v in pair):
            states[short_interface(parts[0]).lower()] = " / ".join(pair)
    return states


def _port_vlan(lines):
    """Extract only explicit port settings, not inferred VLANs from the plan."""
    ports, current = {}, None
    for raw in lines:
        text = " ".join(raw.lower().split())
        if text.startswith("interface "):
            name = short_interface(text[10:].replace(" ", "")).lower()
            current = ports.setdefault(name, {})
        elif text in ("#", "quit", "return"):
            current = None
        elif current is not None:
            for prefix, field in (("port link-type", "mode"), ("port default vlan", "vlan"),
                                  ("port trunk allow-pass vlan", "allow"), ("port trunk pvid vlan", "pvid"),
                                  ("port hybrid pvid vlan", "pvid"), ("port hybrid tagged vlan", "tagged"),
                                  ("port hybrid untagged vlan", "untagged")):
                if text.startswith(prefix + " "):
                    value = text[len(prefix)+1:]
                    if field in ("allow", "tagged", "untagged") and field in current:
                        value = current[field] + " " + value
                    current[field] = value
                elif text == "undo " + prefix or text.startswith("undo " + prefix + " "):
                    current.pop(field, None)
    return {port: " · ".join(filter(None, [v.get("mode", "").title(),
                                        "VLAN " + v["vlan"] if "vlan" in v else "",
                                        "PVID " + v["pvid"] if "pvid" in v else "",
                                        "允许 " + v["allow"] if "allow" in v else "",
                                        "Tagged " + v["tagged"] if "tagged" in v else "",
                                        "Untagged " + v["untagged"] if "untagged" in v else ""])) for port, v in ports.items()}


def _captions(plan_data, links):
    # Match by peer AND port, not by array position. A plan caption is never
    # evidence of the actual address, link state or configuration.
    expected = plan_data.get("expected", {}).get("links", [])
    specs = plan_data.get("drawing", {}).get("linkLabels", [])
    if plan_data.get("mermaid"):
        try:
            # Use the same resolved port aliases and Mermaid captions as the
            # reviewed scene, without treating planned IPs as observed ones.
            scene = review_ui.scene({"name": "", **plan_data})
        except (KeyError, ValueError):  # older plans may not be drawable
            pass
        else:
            expected = specs = scene["links"]
    for link in links:
        matches = []
        for spec, label in zip(expected, specs):
            if {link["left"], link["right"]} != {spec["left"], spec["right"]}:
                continue
            for end in ("left", "right"):
                side = "left" if spec["left"] == link[end] else "right"
                token = spec.get(side + "Port") or spec.get(side + "Interface")
                if token and short_interface(str(token).replace(" ", "")).lower() != link[end + "Port"].lower():
                    break
            else:
                matches.append(label.get("caption", ""))
        if len(matches) == 1 and matches[0]:
            link["caption"] = matches[0]


def _history(records, ids):
    # Walk backwards so a device renamed after a CLI operation still owns it.
    # A later device reusing the old name must never inherit the operation.
    owners = {name: uid for uid, name in ids.items()}
    events = []
    for record in reversed(records):
        previous = {"historical": True} if record.get("historical") else {}
        if record.get("kind") == "topology":
            for change in reversed(record["changes"]):
                uid = change["id"]
                for field in change["fields"]:
                    if field["field"] == "name":
                        owners.pop(field.get("after"), None)
                        if field.get("before"):
                            owners[field["before"]] = uid
                events.append({**previous, "kind": "topology", "time": record.get("time"), "target": change["target"],
                               "device": ids.get(uid), "action": change["action"], "fields": change["fields"]})
        else:
            # Leave internal task IDs, desktop diagnostics, VM paths and process data off the page.
            keys = ("kind", "time", "target", "key", "status", "saved", "commands", "reason", "ping", "reachable",
                    "ok", "checks", "matches", "expect", "passed", "rows", "allReady", "note", "skipped", "errorCode")
            event = {k: record[k] for k in keys if k in record}
            if "target" in event and ids:
                event["device"] = ids.get(owners.get(event["target"]))
            for field, allowed in (("failures", ("name", "reason")), ("restarts", ("name", "action", "after"))):
                if field in record:
                    event[field] = [{k: row[k] for k in allowed if k in row} for row in record[field]]
            events.append({**previous, **event})
    events.reverse()
    return events


def _latest_pings(records):
    current = {}
    for item in records:
        if item.get("kind") in ("invalidate", "config"):
            current.clear()
        elif item.get("kind") == "probe" and item.get("ping") and item.get("reachable") is not None:
            current[item.get("target"), item["ping"]] = None if item.get("errorCode") else item["reachable"]
    return [{"target": t, "ping": p, "reachable": passed} for (t, p), passed in current.items()]


def _device_data(device, live, recorded, configurations, states):
    name = device["name"]
    node = {k: device[k] for k in ("name", "model", "x", "y", "consolePort", "freeInterfaces") if k in device}
    node.update(_terminal_fields(device))
    node.update(label=name, icon=review_ui._kind(device.get("model"), name, name))
    if name in configurations:
        node["configuration"] = configurations[name]
        lines = configurations[name].splitlines()
    else:
        lines = recorded.get(name, [])
    processes = set()
    for line in lines:
        match = re.fullmatch(r"(undo )?(ospf(?:v3)?|isis|bgp|rip)(?: (\d+))?(?: router-id [\d.]+)?", line.strip(), re.I)
        if match:
            process = (match[2].upper(), match[3] or "1")
            if match[1]:
                processes.discard(process)
            else:
                processes.add(process)
    node["protocols"] = sorted({protocol for protocol, _ in processes})
    node["portVlans"] = _port_vlan(lines)
    node["portStates"] = states.get(name, {})
    if name in live:
        addresses, source = live[name], "设备回读"
    else:
        addresses = _interface_addresses(lines)
        if name in configurations:
            source = "配置回读"
        elif addresses:
            source = "成功命令"
        else:
            source = "工程参数" if node.get("ip") or node.get("dhcp") else "未采集"
    node["addresses"] = list(dict.fromkeys(short_interface(text.strip()) for text in addresses
                              if not re.search(r"\b127\.|InLoopBack", text, re.I)))
    node["addressSource"] = source
    return node


def build_model(topo_path, devices, links, records, problems, live_addresses=None, configurations=None,
                labels=None, states=None, ids=None, plan_data=None):
    if plan_data is None:
        path = plan.plan_path(topo_path)
        plan_data = plan.read(topo_path) if path.is_file() else {}
    drawing = plan_data.get("drawing") or {}
    events = _history(records, ids or {})
    current = [event for event in events if not event.get("historical")]
    recorded = _successful_config(current)
    nodes = {}
    for i, device in enumerate(devices):
        node = _device_data(device, live_addresses or {}, recorded, configurations or {}, states or {})
        name = node["name"]
        node.setdefault("x", 160 + (i % 4)*220)
        node.setdefault("y", 150 + (i // 4)*180)
        node["note"] = drawing.get("notes", {}).get(name, "")
        nodes[name] = node
    cables = []
    for link in links:
        cable = {"caption": "", "dashed": False}
        for end in ("left", "right"):
            name = link[end]
            port = short_interface(link[end + "Interface"])
            n = nodes[name]
            cable[end], cable[end + "Port"] = name, port
            cable[end + "Address"] = " · ".join(a.split(" ", 1)[1] for a in n["addresses"]
                                                   if a.lower().startswith(port.lower() + " "))
            cable[end + "Vlan"] = n["portVlans"].get(port.lower(), "")
            cable[end + "State"] = n["portStates"].get(port.lower(), "")
        cables.append(cable)
    _captions(plan_data, cables)
    zones = []
    for zone in drawing.get("zones", []):
        members = [n for n in zone["members"] if n in nodes]
        if members:
            zones.append({**zone, "members": members})
    verdict = plan_data.get("verification") or {}
    passed = plan_data.get("stage") in ("verified", "reported") and verdict.get("passed") is True
    expected = plan_data.get("expected") or {}
    report = {"verified": passed, "status": "验收通过" if passed else "未通过或尚未完成",
              "generatedAt": plan._now(), "outcomes": verdict.get("outcomes", {}), "problems": problems,
              "events": events, "pings": _latest_pings(current), "snapshots": plan_data.get("snapshots", []),
              "checks": expected.get("checks", []), "manual": expected.get("manual", [])}
    return redact({"name": topo_path.name, "title": drawing.get("title") or topo_path.stem,
                   "taskRequirements": plan_data.get("taskRequirements", ""), "summary": plan_data.get("summary", ""),
                   "assumptions": plan_data.get("assumptions", []), "nodes": list(nodes.values()), "links": cables,
                   "zones": zones, "labels": labels or [], "report": report})


def render(*args, **kwargs) -> str:
    return review_ui.render_page(build_model(*args, **kwargs))


def compose(topo_path: Path, **kwargs) -> str:
    root = topo.load(topo_path)
    view = topo.inspect(root)
    ids = {d.get("id"): d.get("name") for d in root.findall("./devices/dev")}
    return render(topo_path, view["devices"], view["links"], journal.read(topo_path, for_report=True),
                  labels=view["labels"], ids=ids, **kwargs)


def report_path(topo_path: Path) -> Path:
    return task_file(topo_path.with_suffix(".report.html"))


def delivery_fields(topo_path: Path) -> dict:
    target = report_path(topo_path)
    return {"report": str(target), "reportLink": f"[打开交互式拓扑报告](<{target.as_posix()}>)", "format": "html"}


def write(topo_path: Path, **kwargs) -> Path:
    return atomic_write(report_path(topo_path), compose(topo_path, **kwargs))
