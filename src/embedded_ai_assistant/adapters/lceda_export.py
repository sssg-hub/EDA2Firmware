"""Normalize the official JLCEDA Pro schematic netlist JSON and BOM CSV exports."""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from typing import Any


class LcedaExportError(ValueError):
    """A vendor export is malformed or internally inconsistent."""


def _decode_text(value: str | bytes, label: str) -> str:
    if isinstance(value, str):
        return value.lstrip("\ufeff")
    if not isinstance(value, bytes):
        raise LcedaExportError(f"{label} must be text or bytes")
    encodings = (("utf-16", "utf-8-sig", "gb18030")
                 if value.startswith((b"\xff\xfe", b"\xfe\xff"))
                 else ("utf-8-sig", "gb18030"))
    for encoding in encodings:
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise LcedaExportError(f"{label} encoding is unsupported")


def parse_lceda_bom(data: str | bytes) -> dict[str, dict[str, str]]:
    """Read tab-delimited BOM rows and expand grouped designators."""
    text = _decode_text(data, "BOM")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    if not rows or not {"Designator", "Manufacturer Part", "Footprint"}.issubset(rows[0]):
        raise LcedaExportError("BOM headers do not match the observed JLCEDA CSV export")
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        refs = [ref.strip() for ref in (row.get("Designator") or "").split(",") if ref.strip()]
        if not refs:
            continue
        normalized = {str(key): str(value or "").strip() for key, value in row.items()
                      if key is not None}
        for ref in refs:
            if ref in result:
                raise LcedaExportError(f"BOM contains duplicate designator {ref}")
            result[ref] = normalized
    return result


def adapt_lceda_exports(netlist_data: str | bytes, bom_data: str | bytes) -> dict[str, Any]:
    """Create a deterministic device/net model from real EDA export formats.

    MCU family and board semantics are deliberately left unresolved. Callers can
    enrich and validate the result against an explicit target profile.
    """
    try:
        netlist = json.loads(_decode_text(netlist_data, "netlist"))
    except json.JSONDecodeError as exc:
        raise LcedaExportError("netlist is not valid JSON") from exc
    if not isinstance(netlist, dict) or not isinstance(netlist.get("components"), dict):
        raise LcedaExportError("netlist is missing the components object")
    if not isinstance(netlist.get("version"), str):
        raise LcedaExportError("netlist version is missing")

    bom = parse_lceda_bom(bom_data)
    components: dict[str, dict[str, Any]] = {}
    export_id_to_ref: dict[str, str] = {}
    for export_id, record in netlist["components"].items():
        if not isinstance(record, dict) or not isinstance(record.get("props"), dict):
            raise LcedaExportError(f"component {export_id} is missing props")
        props = record["props"]
        ref = props.get("Designator")
        if not isinstance(ref, str) or not ref.strip():
            raise LcedaExportError(f"component {export_id} has no designator")
        ref = ref.strip()
        if ref in components:
            raise LcedaExportError(f"netlist contains duplicate designator {ref}")
        pin_map = record.get("pinInfoMap", {})
        if not isinstance(pin_map, dict):
            raise LcedaExportError(f"component {ref} has an invalid pinInfoMap")
        pins = []
        for key, pin in pin_map.items():
            if not isinstance(pin, dict):
                raise LcedaExportError(f"component {ref} has an invalid pin record")
            number = str(pin.get("number", key)).strip()
            if not number:
                raise LcedaExportError(f"component {ref} has an unnumbered pin")
            net = str(pin.get("net") or "").strip()
            pins.append({"number": number, "name": str(pin.get("name") or "").strip(),
                         "net": net, "pin_class": str(pin.get("pinClass") or "").strip()})
        pins.sort(key=lambda pin: (pin["number"], pin["name"]))
        bom_row = bom.get(ref, {})
        part = (props.get("Manufacturer Part") or props.get("DeviceName")
                or props.get("Value") or "UNKNOWN")
        components[ref] = {
            "ref": ref,
            "part": str(part),
            "category": "unclassified",
            "footprint": str(props.get("FootprintName") or bom_row.get("Footprint") or ""),
            "pins": pins,
            "bom": {key: bom_row.get(key, "") for key in (
                "Quantity", "Comment", "Value", "Manufacturer Part", "Manufacturer",
                "Supplier Part", "Supplier")},
            "eda": {"device_uuid": str(props.get("Device") or ""),
                    "symbol_uuid": str(props.get("Symbol") or "")},
        }
        export_id_to_ref[str(export_id)] = ref

    unknown_bom_refs = sorted(set(bom) - set(components))
    if unknown_bom_refs:
        raise LcedaExportError("BOM designators missing from netlist: " + ", ".join(unknown_bom_refs))

    nets: dict[str, list[dict[str, str]]] = defaultdict(list)
    unconnected = []
    for ref, component in components.items():
        seen = set()
        for pin in component["pins"]:
            number, net = pin["number"], pin["net"]
            if not net:
                unconnected.append({"ref": ref, "pin": number, "name": pin["name"]})
                continue
            key = (number, net)
            if key in seen:
                continue
            seen.add(key)
            nets[net].append({"ref": ref, "pin": number, "name": pin["name"]})
    for endpoints in nets.values():
        endpoints.sort(key=lambda endpoint: (endpoint["ref"], endpoint["pin"]))
    unconnected.sort(key=lambda pin: (pin["ref"], pin["pin"]))

    return {"ir_version": "0.1", "source": "lceda-pro-schematic-netlist+tab-bom",
            "netlist_version": netlist["version"], "components": components,
            "nets": dict(sorted(nets.items())), "unconnected_pins": unconnected,
            "diagnostics": {"component_count": len(components), "net_count": len(nets),
                            "bom_designator_count": len(bom),
                            "unconnected_pin_count": len(unconnected),
                            "mcu_profile_required": True}}
