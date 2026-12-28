"""Task-scoped append-only history. A torn final line cannot poison the next append."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ensp_labdesk import plan
from ensp_labdesk.privacy import redact
from ensp_labdesk.storage import task_file


def journal_path(topo_path: Path) -> Path:
    return task_file(topo_path.with_suffix(".journal.jsonl"))


def _scope(topo_path):
    return plan.read(topo_path) if plan.plan_path(topo_path).exists() else {}


def append(topo_path: Path, kind: str, **fields) -> None:
    path = journal_path(topo_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _scope(topo_path)
    record = {**fields, "taskId": data.get("taskId"), "epoch": data.get("epoch", 0),
              "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind}
    line = (json.dumps(redact(record), ensure_ascii=False) + "\n").encode()
    with path.open("a+b") as handle:
        end = handle.tell()
        if end:
            handle.seek(end - 1)
            if handle.read(1) != b"\n":
                handle.seek(0)
                last = handle.read().rsplit(b"\n", 1)[-1]
                try:
                    json.loads(last)
                except (ValueError, UnicodeError):
                    handle.truncate(end - len(last))
                else:
                    handle.write(b"\n")
        handle.write(line)


def read(topo_path: Path, *, for_report: bool = False) -> list[dict]:
    path = journal_path(topo_path)
    if not path.exists():
        return []
    data = _scope(topo_path)
    ids = {data.get("taskId"), *data.get("previousIds", [])}
    epoch = data.get("epoch", 0)
    first = data.get("reportFromEpoch", epoch) if for_report else epoch
    records = []
    with path.open("rb") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
                if not isinstance(item, dict):
                    raise ValueError
            except ValueError as exc:
                if not line.endswith(b"\n"):
                    break
                raise ValueError(f"任务日志第 {number} 行损坏；请先修复。") from exc
            if item.get("taskId") in ids and first <= item.get("epoch", 0) <= epoch:
                if item.get("epoch", 0) != epoch:
                    item["historical"] = True
                records.append(redact(item))
    return records
