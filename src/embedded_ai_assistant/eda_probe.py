"""只读解析已观测的嘉立创 EDA Pro SQLite .eprj2 样例。

这不是 .eprj3 API，也不会修改工程。新版客户端的 CLI/扩展 API 仍须以
本机 ``--help``、``doc api`` 和实际导出结果为准。
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any


class EdaProbeError(ValueError):
    pass


def _connect(path: Path) -> sqlite3.Connection:
    path = path.resolve()
    if not path.is_file():
        raise EdaProbeError("输入工程不存在或不是文件")
    if path.suffix.lower() != ".eprj2":
        raise EdaProbeError("当前探针只接受已观测的 .eprj2 文件，未实现 .eprj3 直读")
    try:
        conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        return conn
    except sqlite3.Error as exc:
        raise EdaProbeError("工程不是可读取的 SQLite .eprj2") from exc


def _rows(raw: str) -> list[list[Any]]:
    result = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (TypeError, ValueError) as exc:
            raise EdaProbeError("工程文档包含无法解析的 JSON 行") from exc
        if isinstance(row, list) and row:
            result.append(row)
    return result


def _documents(conn: sqlite3.Connection) -> dict[int, list[list[Any]]]:
    try:
        values = conn.execute("SELECT docType,dataStr FROM documents ORDER BY docType").fetchall()
    except sqlite3.Error as exc:
        if "not a database" in str(exc).lower():
            raise EdaProbeError("工程不是可读取的 SQLite .eprj2") from exc
        raise EdaProbeError("缺少可识别的 documents 表") from exc
    return {int(doc_type): _rows(data) for doc_type, data in values if isinstance(data, str)}


def _attrs(rows: list[list[Any]], *, pcb: bool = False) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = defaultdict(dict)
    for row in rows:
        if row and row[0] == "ATTR":
            # SCH: ATTR, id, component_id, key, value
            # PCB: ATTR, id, ..., component_id, ..., key, value
            if pcb:
                if len(row) > 8 and isinstance(row[3], str):
                    result[str(row[3])][str(row[7])] = row[8]
            elif len(row) > 4:
                result[str(row[2])][str(row[3])] = row[4]
    return result


def _device_catalog(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    values: dict[str, dict[str, Any]] = defaultdict(dict)
    try:
        for device_uuid, key, value in conn.execute(
                "SELECT device_uuid,key,value FROM attributes"):
            values[str(device_uuid)][str(key)] = value
    except sqlite3.Error as exc:
        raise EdaProbeError("缺少可识别的器件属性表") from exc
    return values


def _symbols(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    try:
        records = conn.execute(
            "SELECT uuid,dataStr FROM components WHERE docType=2").fetchall()
    except sqlite3.Error as exc:
        raise EdaProbeError("缺少符号组件库表") from exc
    for uuid, raw in records:
        pins: list[dict[str, Any]] = []
        by_id: dict[str, dict[str, Any]] = {}
        for row in _rows(raw):
            if row[0] == "PIN" and len(row) > 1:
                item = {"id": str(row[1])}
                if len(row) > 5:
                    item["position"] = [row[4], row[5]]
                by_id[str(row[1])] = item
                pins.append(item)
            elif row[0] == "ATTR" and len(row) > 4 and str(row[2]) in by_id:
                key = str(row[3])
                if key in {"NAME", "NUMBER"}:
                    by_id[str(row[2])][key.lower()] = row[4]
        result[str(uuid)] = pins
    return result


def _schematic_components(rows: list[list[Any]], catalog: dict[str, dict[str, Any]],
                         symbols: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    attrs = _attrs(rows)
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not row or row[0] != "COMPONENT" or len(row) < 3:
            continue
        item = attrs.get(str(row[1]), {})
        ref = item.get("Designator")
        if not isinstance(ref, str) or not ref:
            continue
        entry = grouped.setdefault(ref, {
            "ref": ref, "parts": [], "attributes": {},
        })
        entry["parts"].append({"title": row[2], "position": list(row[3:6])})
        for key in ("Device", "Symbol", "Footprint", "Value", "LCSC Part Name", "Description"):
            if key in item:
                entry["attributes"][key] = item[key]
        device = catalog.get(str(item.get("Device")), {})
        if device:
            entry["catalog"] = {
                key: device[key] for key in ("Manufacturer Part", "Supplier Part", "Datasheet")
                if key in device
            }
        if item.get("Symbol") in symbols:
            entry["symbol_pin_count"] = len(symbols[item["Symbol"]])
    return list(grouped.values())


def _pcb_summary(rows: list[list[Any]]) -> dict[str, Any]:
    attrs = _attrs(rows, pcb=True)
    components = []
    for row in rows:
        if row and row[0] == "COMPONENT" and len(row) > 1:
            item = attrs.get(str(row[1]), {})
            if item.get("Designator"):
                components.append({"ref": item["Designator"], "attributes": {
                    key: item[key] for key in ("Device", "Footprint") if key in item
                }})
    pads: dict[str, list[dict[str, Any]]] = defaultdict(list)
    nets: set[str] = set()
    for row in rows:
        if row and row[0] == "PAD_NET" and len(row) > 3:
            ref = attrs.get(str(row[1]), {}).get("Designator")
            net = str(row[3])
            nets.add(net)
            if ref:
                pads[str(ref)].append({"pad": str(row[2]), "net": net})
    return {"components": components, "pad_nets": dict(pads), "nets": sorted(nets)}


def probe_eprj2(path: Path) -> dict[str, Any]:
    """读取工程事实并返回可序列化摘要。输入始终以只读 immutable 方式打开。"""
    conn = _connect(path)
    try:
        documents = _documents(conn)
        catalog = _device_catalog(conn)
        symbols = _symbols(conn)
        schematic = documents.get(1, [])
        pcb = documents.get(3, [])
        attrs = _attrs(schematic)
        schematic_net_labels = sorted({str(row[4]) for row in schematic
                                       if row and row[0] == "ATTR" and len(row) > 4
                                       and row[3] == "NET"})
        return {
            "format": ".eprj2-sqlite-observed-v1",
            "input": {"suffix": path.suffix.lower(), "file_name": path.name},
            "document_types": sorted(documents),
            "schematic": {
                "component_count": sum(row[0] == "COMPONENT" for row in schematic),
                "designator_count": len({v.get("Designator") for v in attrs.values()
                                         if v.get("Designator")}),
                "wire_count": sum(row[0] == "WIRE" for row in schematic),
                "net_labels": schematic_net_labels,
                "components": _schematic_components(schematic, catalog, symbols),
            },
            "pcb": _pcb_summary(pcb),
            "library": {"device_count": len(catalog), "symbol_count": len(symbols)},
            "limitations": [
                "本探针没有把原理图几何线段提升为完整电气网表",
                "PCB PAD_NET 与原理图 NET 标签分别记录，跨文档一致性需单独核对",
                ".eprj3 目录和 CLI 以新版客户端帮助与实际导出为准，当前未直读",
            ],
        }
    finally:
        conn.close()
