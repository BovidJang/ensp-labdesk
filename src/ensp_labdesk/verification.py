"""Fixed, read-only checks for a confirmed, loaded eNSP topology."""
from __future__ import annotations

import ipaddress
import math
import re
from concurrent.futures import ThreadPoolExecutor

from ensp_labdesk import console, journal, models, plan, report, topo
from ensp_labdesk.privacy import redact

CHECKS = {"interface": "display ip interface brief", "route": "display ip routing-table",
          "vlan": "display vlan", "arp": "display arp", "config": "display current-configuration"}
ZERO_LOSS = re.compile(r"(?<![\d.])0\.0+%\s*packet loss", re.I)
LOSS = re.compile(r"(\d+(?:\.\d+)?)%\s*packet loss", re.I)


def validate_reference(expected):
    if not isinstance(expected, dict):
        raise ValueError("expected 必须是对象。")
    if set(expected) - {"devices", "links", "checks", "manual"}:
        raise ValueError("expected 仅支持 devices、links、checks、manual 四项。")
    if any(not isinstance(value, list) for value in expected.values()):
        raise ValueError("expected 的各字段必须是列表。")
    if "links" in expected and not expected.get("devices"):
        raise ValueError("比较连线时还需提供 expected.devices。")
    if "devices" in expected and not expected["devices"]:
        raise ValueError("expected.devices 不可为空。")

    names = set()
    device_models = {}
    for item in expected.get("devices", []):
        if (not isinstance(item, dict) or not isinstance(item.get("name"), str)
                or not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]{1,32}", item["name"])
                or item["name"] in names):
            raise ValueError("预期设备必须提供唯一、合法的名称。")
        if set(item) - {"name", "model", "ip", "mask", "gateway", "x", "y"}:
            raise ValueError("不支持的预期设备属性。")
        if "model" in item:
            if not isinstance(item["model"], str) or not item["model"].strip():
                raise ValueError("预期设备的 model 必须是非空字符串。")
            device_models[item["name"]] = models.get_model(item["model"])
        for key in ("ip", "gateway"):
            if key not in item:
                continue
            if not isinstance(item[key], str):
                raise ValueError(f"预期设备的 {key} 必须是 IPv4 字符串。")
            try:
                ipaddress.IPv4Address(item[key])
            except ValueError:
                raise ValueError(f"预期设备的 {key} 不是合法的 IPv4 地址：{item[key]!r}") from None
        if "mask" in item:
            if isinstance(item["mask"], bool):
                raise ValueError("预期设备的 mask 不能是布尔值。")
            try:
                value = str(item["mask"]).strip()
                if value.isdigit():
                    prefix = int(value)
                    if not 0 <= prefix <= 32:
                        raise ValueError
                else:
                    ipaddress.IPv4Network(f"0.0.0.0/{value}")
            except (ValueError, TypeError):
                raise ValueError(f"预期设备的 mask 不合法：{item['mask']!r}") from None
        for key in ("x", "y"):
            if key not in item:
                continue
            try:
                if isinstance(item[key], bool) or not math.isfinite(float(item[key])):
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(f"预期设备的 {key} 必须是有限数字。") from None
        names.add(item["name"])

    for link in expected.get("links", []):
        if not isinstance(link, dict) or link.get("left") not in names or link.get("right") not in names:
            raise ValueError("预期连线端点必须在 devices 中声明。")
        if link.get("left") == link.get("right"):
            raise ValueError("预期连线不能连接设备自身。")
        if set(link) - {"left", "right", "leftPort", "rightPort", "leftInterface", "rightInterface"}:
            raise ValueError("不支持的预期连线属性。")
        for side in ("left", "right"):
            model = device_models.get(link[side])
            for field in (side + "Port", side + "Interface"):
                token = link.get(field)
                if token is None:
                    continue
                if not isinstance(token, str) or not token.strip():
                    raise ValueError("预期连线接口必须是非空字符串。")
                if model is not None:
                    model.port_by_token(token)

    for item in expected.get("checks", []):
        if (not isinstance(item, dict) or not isinstance(item.get("target"), str) or not item["target"].strip()
                or set(item) - {"target", "ping", "expect"} or not (item.get("ping") or item.get("expect"))):
            raise ValueError("每个检查项应有 target 和至少一项 ping / expect。")
        if item.get("ping"):
            if not isinstance(item["ping"], str):
                raise ValueError("检查项 ping 必须是 IPv4 字符串。")
            ipaddress.IPv4Address(item["ping"])
        check_expect(item.get("expect", {}))
    for value in expected.get("manual", []):
        if not isinstance(value, str) or not value.strip() or redact(value) != value:
            raise ValueError("请提供非空、不含敏感信息的人工验收项名称。")


def check_expect(expect):
    if not isinstance(expect, dict) or set(expect) - CHECKS.keys() or not all(
            isinstance(v, str) and v.strip() and redact(v) == v for v in expect.values()):
        raise ValueError("expect 必须由支持的检查项映射到非空、非敏感的预期文本。")


def partial_loss(output):
    match = LOSS.search(output)
    return bool(match) and 0 < float(match.group(1)) < 100


def checked_ip(path, value):
    ip = ipaddress.IPv4Address(value)
    if ip.is_multicast or ip.is_unspecified or ip.is_loopback or int(ip) == 0xffffffff:
        raise ValueError("请指定本实验内单个终端或接口的 IPv4 地址。")
    if path.exists():
        devices = topo.inspect(topo.load(path))["devices"]
        allowed = {report.terminal_address(d.get("settings", "")).get("ip") for d in devices}
        for labels in report.addresses_from_records(journal.read(path)).values():
            allowed.update(label.rsplit(" ", 1)[-1].split("/")[0] for label in labels)
        expected = plan.read(path).get("expected", {})
        allowed.update(item.get("ip") for item in expected.get("devices", []))
        allowed.update(item.get("ping") for item in expected.get("checks", []))
        if str(ip) not in allowed:
            raise ValueError("探测目标不在当前终端、成功配置或已确认的 expected.checks 中。")
    return str(ip)


def run(port, ping="", checks=None, expect=None):
    checks = list(dict.fromkeys(checks or []))
    expect = expect or {}
    if not ping and not checks and not expect:
        raise ValueError("至少指定 ping 或检查项")
    check_expect(expect)
    keys = list(dict.fromkeys(checks + list(expect)))
    if any(key not in CHECKS for key in keys):
        raise ValueError("检查项仅支持：" + ", ".join(CHECKS))
    outputs, matches = [], {}
    reachable = None
    with console.Console(port) as session:
        if ping:
            command = f"ping -c 3 {ping}"
            raw = session.run(command, 15)
            outputs.append({"command": command, "output": redact(raw)[-3000:]})
            if partial_loss(raw):
                raw = session.run(command, 15)
                outputs.append({"command": command + "（重试）", "output": redact(raw)[-3000:]})
            reachable = bool(ZERO_LOSS.search(raw)) and console.response_status(raw) == "ok"
        for key in keys:
            raw = session.run(CHECKS[key], 8)
            ok = console.response_status(raw) == "ok"
            if key in expect:
                ok = ok and expect[key] in redact(raw)
            matches[key] = ok
            outputs.append({"command": CHECKS[key], "output": redact(raw)[-3000:]})
    return {"ok": reachable is not False and all(matches.values()), "port": port, "ping": ping,
            "reachable": reachable, "checks": keys, "matches": matches, "outputs": outputs,
            "asserted": bool(ping or expect)}


def record(path, data, run_id, task_id, results, *, complete=False):
    """Keep earlier failures until that same assertion is rechecked or configuration changes."""
    previous = data.get("verification", {})
    outcomes = {} if complete else dict(previous.get("outcomes", {}))
    for item in results:
        if item.get("asserted", True):
            outcomes[item["key"]] = item["ok"]
    full_required = bool(data.get("expected")) or bool(previous.get("complete"))
    passed = bool(outcomes) and all(outcomes.values()) and (complete or not full_required or previous.get("passed", False))
    pending = any(item.get("pending") for item in results)
    verdict = {"passed": passed, "outcomes": outcomes, "complete": complete and not pending,
               "status": "passed" if passed else ("pending" if pending or False not in outcomes.values() else "failed")}
    if passed:
        plan.advance_stage(path, task_id, run_id, "verified", verification=verdict)
        return "verified", verdict
    stage = data["stage"] if data["stage"] != "verified" else "configured"
    data["stage"] = stage
    data["verification"] = verdict
    plan.store(path, data)
    return stage, verdict


def keyed(target, ping, expect):
    return f"{target}|{ping}|" + repr(sorted((expect or {}).items()))


def batch(items, worker):
    """Bound concurrency while serializing all requests to the same console."""
    groups = {}
    for index, item in enumerate(items):
        groups.setdefault(item["port"], []).append((index, item))
    if not groups:
        return []
    def process(group):
        return [(index, worker(item)) for index, item in group]
    with ThreadPoolExecutor(max_workers=min(len(groups), 4)) as pool:
        ordered = [row for group in pool.map(process, groups.values()) for row in group]
    return [value for _, value in sorted(ordered)]
