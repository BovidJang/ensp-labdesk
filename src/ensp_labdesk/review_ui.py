"""Build the same self-contained topology page for file previews and interactive review."""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict, deque
from pathlib import Path

from ensp_labdesk import models


_NODE = re.compile(r'([\w]+(?:-[\w]+)*)(?:\[([^\[\]]+)\]|\(\(([^()]+)\)\)|\(([^()]+)\)|\{([^{}]+)\})?')
_EDGE = re.compile(r'(<-->|-->|---|==>|-\.->|-\.-)\s*(?:\|([^|]+)\|)?|--\s+(.+?)\s+(-->|---)')


def parse(diagram: str):
    """Parse complete simple Mermaid flows. Do not silently drop unsupported rows or endpoints."""
    nodes, links, direction = {}, [], "LR"
    for row in re.split(r"[;\n]", diagram):
        row = row.strip()
        if not row or row.startswith("%%"):
            continue
        head = re.fullmatch(r"(?:graph|flowchart)\s+(LR|RL|TB|TD|BT)", row)
        if head:
            direction = head[1]
            continue
        previous = edge = None
        while True:
            node = _NODE.match(row)
            if not node or node[1] in {"subgraph", "end", "style", "classDef", "graph", "flowchart"}:
                raise ValueError("unsupported node")
            name = node[1]
            label = next((v for v in node.groups()[1:] if v), None)
            if label:
                nodes[name] = re.sub(r"<br\s*/?>", " / ", label.strip().strip('"'), flags=re.I)
            else:
                nodes.setdefault(name, name)
            if previous is not None:
                if previous == name:
                    raise ValueError("self link")
                links.append((previous, name, edge[1] or edge[4], edge[2] or edge[3] or ""))
            row = row[node.end():].strip()
            if not row:
                break
            edge = _EDGE.match(row)
            if not edge:
                raise ValueError("unsupported edge")
            previous, row = name, row[edge.end():].strip()
    if not nodes:
        raise ValueError("empty graph")
    return direction, nodes, links


def layout(graph):
    direction, nodes, links = graph
    adjacent, incoming = defaultdict(list), set()
    for a, b, _, _ in links:
        adjacent[a].append(b)
        adjacent[b].append(a)
        incoming.add(b)
    # Start all upstream devices on the same tier, including redundant gateways
    # with a common downstream switch. A disconnected ring has no source.
    rank = {}

    def visit(roots):
        queue = deque(roots)
        rank.update(dict.fromkeys(queue, 0))
        while queue:
            node = queue.popleft()
            for peer in adjacent[node]:
                if peer not in rank:
                    rank[peer] = rank[node] + 1
                    queue.append(peer)

    visit(n for n in nodes if n not in incoming)
    for root in nodes:
        if root not in rank:
            visit([root])
    layers = defaultdict(list)
    for name in nodes:
        layers[rank[name]].append(name)
    # Keep children below their respective parents even when the device list was
    # supplied in inventory order. Centre narrower tiers across the entire span.
    widest = max(map(len, layers.values()))
    positions = {}
    order = {}
    for level in sorted(layers):
        members = layers[level]
        if level:
            def parent_order(node):
                parents = [order[p] for p in adjacent[node] if rank[p] == level - 1]
                return sum(parents) / len(parents)
            members.sort(key=parent_order)
        primary = max(layers) - level if direction in {"RL", "BT"} else level
        for i, node in enumerate(members):
            other = (i + .5) * widest / len(members) - .5
            order[node] = other
            x, y = (primary, other) if direction in {"LR", "RL"} else (other, primary)
            positions[node] = (130 + x*270, 80 + y*200)
    return positions


def from_expected(expected):
    """Use the structured acceptance graph as a single source when Mermaid was omitted."""
    devices = expected.get("devices", [])
    if not devices or "links" not in expected:
        raise ValueError("未填写 Mermaid 时请同时提供 expected.devices 和 expected.links。")
    rows = ["flowchart TB"]
    for item in devices:
        name = item["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,32}", name):
            raise ValueError("草图设备名称须为 1–32 个字母、数字、汉字、下划线或短横线。")
        rows.append(name)
    rows.extend(f"{item['left']} --- {item['right']}" for item in expected["links"])
    return "\n".join(rows)


def _kind(model, name, label):
    # The fallback only selects an icon. Never claim an inferred model or port as declared.
    text = (model or f"{name} {label}").upper()
    for pattern, icon in ((r"USG|FW|防火墙", "firewall"), (r"CLOUD|云", "cloud"),
                          (r"SERVER|SRV|服务器", "server"), (r"STA|笔记本", "laptop"),
                          (r"AC\d|控制器", "ac"), (r"AP\d|无线接入", "ap"),
                          (r"CLIENT|客户端", "client"), (r"[端主]机|PC|终端", "pc"), (r"SW|S\d|交换", "switch"),
                          (r"AR\d|R\d|ROUTER|路由", "router")):
        if re.search(pattern, text):
            return icon
    return "device"


def _drawing_config(config, names, link_count):
    if not isinstance(config, dict) or set(config) - {"title", "zones", "notes", "linkLabels"}:
        raise ValueError("drawing 仅支持 title、zones、notes、linkLabels。")
    title = config.get("title", "")
    notes = config.get("notes", {})
    zones = config.get("zones", [])
    if not isinstance(title, str) or not isinstance(notes, dict) or not isinstance(zones, list):
        raise ValueError("drawing.title 为文字，notes 为设备名到说明的映射，zones 为区域列表。")
    if set(notes) - names or not all(isinstance(note, str) for note in notes.values()):
        raise ValueError("drawing.notes 只能标注图中现有的设备。")
    for zone in zones:
        if (not isinstance(zone, dict) or set(zone) - {"name", "members", "subnet"}
                or not isinstance(zone.get("name"), str) or not zone["name"].strip()
                or not isinstance(zone.get("subnet", ""), str)
                or not isinstance(zone.get("members"), list) or not zone["members"]
                or any(not isinstance(name, str) or name not in names for name in zone["members"])):
            raise ValueError("每个区域需提供 name、非空 members，成员必须是图中设备，可附 subnet。")
    labels = config["linkLabels"] if "linkLabels" in config else [{} for _ in range(link_count)]
    if not isinstance(labels, list) or len(labels) != link_count:
        raise ValueError("drawing.linkLabels 须与 expected.links 同序且等长，无标注的链路填 {}。")
    for item in labels:
        if (not isinstance(item, dict) or set(item) - {"caption", "leftAddress", "rightAddress"}
                or any(not isinstance(value, str) for value in item.values())):
            raise ValueError("链路标注仅支持 caption、leftAddress、rightAddress 三个文本字段。")
    return title.strip(), notes, zones, labels


def _position(device, fallback):
    x, y = (float(device.get(key, default)) for key, default in zip(("x", "y"), fallback))
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("设备坐标需要使用有限数值。")
    return x, y


def scene(contents):
    try:
        graph = parse(contents["mermaid"])
    except ValueError as exc:
        raise ValueError("草图含无法完整绘制的语法。可传空 mermaid，并用 expected.devices 和 expected.links 描述拓扑。") from exc
    _, names, edges = graph
    expected = contents.get("expected") or {}
    devices = {d["name"]: d for d in expected.get("devices", [])}
    if devices and devices.keys() != names.keys():
        raise ValueError("Mermaid 节点 ID 必须与 expected.devices 的设备名一致。也可传空 mermaid 自动绘制。")
    cables = expected.get("links", [])
    title, notes, zones, labels = _drawing_config(contents.get("drawing", {}), set(names), len(cables))
    positions = layout(graph)
    nodes, centres = [], {}
    for name, label in names.items():
        device = devices.get(name, {})
        x, y = _position(device, positions[name])
        if (x, y) in centres:
            raise ValueError(f"{name} 与 {centres[x, y]} 的草图坐标重合，请调整 x/y 或留空自动布局。")
        centres[x, y] = name
        model = device.get("model", "")
        nodes.append({**device, "name": name, "label": label, "model": model, "x": x, "y": y,
                      "note": notes.get(name, ""), "icon": _kind(model, name, label)})
    # Parallel cables each consume one edge. Preserve the port at each end even for reversed links.
    specs = defaultdict(deque)
    for link, annotation in zip(cables, labels):
        specs[tuple(sorted((link["left"], link["right"])))].append((link, annotation))
    links = []
    for left, right, edge, caption in edges:
        pair = tuple(sorted((left, right)))
        if "links" in expected and not specs[pair]:
            raise ValueError("Mermaid 和 expected.links 的连线不一致，请核对端点及平行连线数量。")
        link, annotation = specs[pair].popleft() if specs[pair] else ({}, {})
        if caption and annotation.get("caption") and caption != annotation["caption"]:
            raise ValueError("Mermaid 和 drawing.linkLabels 的链路标注不一致。")
        cable = {"left": left, "right": right, "caption": caption or annotation.get("caption", ""),
                 "dashed": "." in edge}
        for end, name in (("left", left), ("right", right)):
            side = "left" if name == link.get("left") else "right"
            raw = link.get(side + "Port") or link.get(side + "Interface") or ""
            model = devices.get(name, {}).get("model")
            if raw and model:
                raw = models.get_model(model).port_by_token(str(raw)).short
            cable[end + "Port"] = str(raw)
            cable[end + "Address"] = annotation.get(side + "Address", "")
        links.append(cable)
    if any(specs.values()):
        raise ValueError("Mermaid 缺少 expected.links 中的连线，请补全后再审阅。")
    return {"title": title or Path(contents["name"]).stem, "nodes": nodes, "links": links, "zones": zones}


def render(contents, *, interactive=False):
    return render_page({**contents, **scene(contents), "interactive": interactive})


def render_page(model):
    """One offline template, with different controls for review and delivery."""
    page = Path(__file__).with_name("review_template.html").read_text(encoding="utf-8")
    if "report" in model:
        model = {**model, "interactive": False}
        page = re.sub(r"<!--review-only-->.*?<!--/review-only-->", "", page, flags=re.S)
        page = page.replace("connect-src 'self'", "connect-src 'none'")
        page = page.replace("/*__REPORT_UI__*/", Path(__file__).with_name("report_ui.js").read_text(encoding="utf-8"))
    data = json.dumps(model, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # JSON is text, never a script or markup. The template uses textContent for all task strings.
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return page.replace("__LABDESK_DATA__", data)
