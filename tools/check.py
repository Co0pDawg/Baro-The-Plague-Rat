"""Integrity, pin-limit, and power-link checker for Barotrauma `.sub`/`.xml` files."""

from __future__ import annotations

import collections
import json
import os
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import subfile
from tools import subnet

MAX_VALID_ID = 65530
POWER_PINS = frozenset({"power", "power_in", "power_out"})


def load_prefabs(prefabs_path: Path | str | None = None) -> dict[str, dict[str, object]]:
    """Load Barotrauma item prefab metadata from cache or game install.

    Args:
        prefabs_path: Optional explicit path to a prefabs JSON cache.

    Returns:
        Mapping from lowercase item identifier to prefab info dictionary.
    """
    cache_env = os.environ.get("PREFABS_CACHE")
    chosen = Path(prefabs_path) if prefabs_path is not None else (
        Path(cache_env) if cache_env else None
    )
    if chosen is not None and chosen.exists():
        with chosen.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return dict(data)
    return dict(subnet.prefabs(cache=None))


def _is_wire_item(elem: ET.Element) -> bool:
    """Return True if an `<Item>` is a standalone wire (not a docking port)."""
    return elem.find("Wire") is not None and elem.find("DockingPort") is None


def _has_jb_or_dock_tag(elem: ET.Element) -> bool:
    """Return True if an `<Item>` is tagged `junctionbox` or `dock`."""
    raw = (elem.get("Tags") or elem.get("tags") or "").lower()
    tags = {t.strip() for t in raw.split(",") if t.strip()}
    return "junctionbox" in tags or "dock" in tags


def _linked_ids(elem: ET.Element) -> list[str]:
    """Return non-empty entity IDs listed in an element's `linked` attribute."""
    return [ref for ref in (elem.get("linked") or "").split(",") if ref]


def _is_pump_item(elem: ET.Element) -> bool:
    """Return True if an `<Item>` is an actual pump (not a pipe weak point)."""
    if elem.tag != "Item":
        return False
    idf = (elem.get("identifier") or "").lower()
    if idf.startswith("pipeweakpoint"):
        return False
    return elem.find("Pump") is not None or idf in ("pump", "smallpump")


def _resolve_prefab_pins(
    identifier: str,
    prefabs: dict[str, dict[str, object]],
) -> dict[str, list[object]] | None:
    """Resolve prefab pin definitions, following `variantof` chains."""
    key = identifier.lower()
    if key not in prefabs:
        return None
    seen: set[str] = set()
    cur = key
    while cur in prefabs and cur not in seen:
        seen.add(cur)
        entry = prefabs[cur]
        pins = entry.get("pins")
        if isinstance(pins, dict) and pins:
            return pins
        parent = entry.get("variantof")
        if not isinstance(parent, str) or not parent:
            break
        cur = parent.lower()
    entry = prefabs.get(key, {})
    pins = entry.get("pins")
    return pins if isinstance(pins, dict) else {}


def check_xml(
    xml_text: str,
    *,
    prefabs: dict[str, dict[str, object]] | None = None,
) -> tuple[list[str], dict[str, int]]:
    """Run integrity, prefab pin-limit, and power-link checks on submarine XML.

    Args:
        xml_text: Decompressed submarine XML text.
        prefabs: Optional pre-loaded prefab dictionary.

    Returns:
        Tuple `(failures, stats)` where `failures` is a list of failure reasons
        and `stats` holds summary counts.
    """
    failures: list[str] = []
    try:
        root = ET.fromstring(xml_text.lstrip("\ufeff"))
    except ET.ParseError as err:
        return ([f"XML parse error: {err}"], {})

    by_id: dict[str, ET.Element] = {}
    for elem in root:
        raw_id = elem.get("ID")
        if raw_id is None:
            continue
        if raw_id in by_id:
            failures.append(f"duplicate ID {raw_id}")
        by_id[raw_id] = elem
        try:
            num_id = int(raw_id)
        except ValueError:
            failures.append(f"non-integer ID {raw_id!r} on <{elem.tag}>")
        else:
            if num_id <= 0 or num_id > MAX_VALID_ID:
                failures.append(f"ID {num_id} out of valid range 1..{MAX_VALID_ID}")

    ids = set(by_id)
    items = [e for e in root if e.tag == "Item"]

    # Reference integrity: linked, contained, waypoint refs.
    contained_counts: collections.Counter[str] = collections.Counter()
    for elem in root:
        elem_label = f"#{elem.get('ID')} {elem.get('identifier') or elem.tag}"
        for ref in (elem.get("linked") or "").split(","):
            if ref and ref not in ids:
                failures.append(f"bad linked ref {ref} on {elem_label}")
        if elem.tag == "WayPoint":
            for attr, val in elem.attrib.items():
                if (attr.startswith("linkedto") or attr in ("ladders", "gap")) and val != "0" and val not in ids:
                    failures.append(f"bad WayPoint #{elem.get('ID')} {attr}={val}")
        for child in elem:
            contained_raw = child.get("contained")
            if contained_raw is not None:
                for ref in re.split("[,;]", contained_raw):
                    if not ref:
                        continue
                    if ref not in ids:
                        failures.append(f"bad contained ref {ref} on {elem_label}")
                    contained_counts[ref] += 1

    for cid, count in sorted(contained_counts.items()):
        if count > 1:
            failures.append(f"item #{cid} contained in {count} containers")

    # Wires and <link w="..."> references.
    wires: dict[str, ET.Element] = {
        e.get("ID") or "": e for e in items if _is_wire_item(e)
    }
    wire_ends: dict[str, list[tuple[ET.Element, str, str]]] = collections.defaultdict(list)
    for item in items:
        cp = item.find("ConnectionPanel")
        if cp is None:
            continue
        for pin in cp:
            if pin.tag not in ("input", "output"):
                continue
            pin_name = pin.get("name") or ""
            for link in pin.findall("link"):
                wid = link.get("w")
                if wid is None:
                    failures.append(
                        f"missing w attribute on link in #{item.get('ID')} {item.get('identifier')}.{pin_name}"
                    )
                    continue
                if wid not in wires:
                    failures.append(
                        f"link w={wid} on #{item.get('ID')} {item.get('identifier')}.{pin_name} "
                        "does not resolve to a wire"
                    )
                wire_ends[wid].append((item, pin_name, pin.tag))

    spare_wires = 0
    for wid, wire_elem in wires.items():
        end_count = len(wire_ends.get(wid, ()))
        if end_count == 2:
            continue
        if end_count == 0 and contained_counts[wid] > 0:
            spare_wires += 1
            continue
        failures.append(
            f"wire #{wid} ({wire_elem.get('identifier')}) has {end_count} end(s) "
            f"({'contained' if contained_counts[wid] else 'loose'})"
        )

    # Pin limits against prefab maxwires.
    prefab_map = prefabs if prefabs is not None else load_prefabs()
    unknown_ids: collections.Counter[str] = collections.Counter()
    if not prefab_map:
        failures.append("prefabs unavailable: set BAROTRAUMA_DIR or PREFABS_CACHE")
    else:
        for item in items:
            idf = item.get("identifier") or ""
            pins = _resolve_prefab_pins(idf, prefab_map)
            if pins is None:
                unknown_ids[idf.lower()] += 1
                continue
            cp = item.find("ConnectionPanel")
            if cp is None:
                continue
            for pin in cp:
                if pin.tag not in ("input", "output"):
                    continue
                pin_name = pin.get("name") or ""
                link_count = len(pin.findall("link"))
                if pin_name not in pins:
                    if link_count > 0:
                        failures.append(
                            f"pin {pin_name!r} not in prefab for #{item.get('ID')} {idf} ({link_count} wires)"
                        )
                    continue
                expected_kind, max_wires = pins[pin_name]
                if expected_kind != pin.tag:
                    failures.append(
                        f"pin kind mismatch on #{item.get('ID')} {idf}.{pin_name}: "
                        f"expected {expected_kind}, got {pin.tag}"
                    )
                if isinstance(max_wires, int) and link_count > max_wires:
                    failures.append(
                        f"pin #{item.get('ID')} {idf}.{pin_name} has {link_count} wires > maxwires {max_wires}"
                    )

    # Power-link rule: power wire joins output to input unless one end is tagged junctionbox or dock.
    for wid, ends in wire_ends.items():
        if len(ends) != 2:
            continue
        (item_a, pin_a, kind_a), (item_b, pin_b, kind_b) = ends
        a_power = pin_a in POWER_PINS
        b_power = pin_b in POWER_PINS
        if a_power or b_power:
            if not (a_power and b_power):
                failures.append(
                    f"power<->signal wire #{wid}: #{item_a.get('ID')} {item_a.get('identifier')}.{pin_a} "
                    f"<-> #{item_b.get('ID')} {item_b.get('identifier')}.{pin_b}"
                )
                continue
            if kind_a == kind_b and not (_has_jb_or_dock_tag(item_a) or _has_jb_or_dock_tag(item_b)):
                failures.append(
                    f"invalid power link wire #{wid}: #{item_a.get('ID')} {item_a.get('identifier')}.{pin_a}({kind_a}) "
                    f"<-> #{item_b.get('ID')} {item_b.get('identifier')}.{pin_b}({kind_b})"
                )

    # Pipe valve and weak-point linking rule:
    # every `valve` links to at least one pump, every `pipeweakpoint*` links to
    # exactly one `valve`, and each valve <-> weak-point and valve <-> pump link
    # is present on both ends.
    for item in items:
        item_id = item.get("ID") or ""
        idf = (item.get("identifier") or "").lower()
        links = _linked_ids(item)
        if idf == "valve":
            linked_targets = [by_id[ref] for ref in links if ref in by_id]
            if not any(_is_pump_item(target) for target in linked_targets):
                failures.append(
                    f"valve #{item_id} does not link to any pump (linked={item.get('linked')!r})"
                )
            for ref in links:
                target = by_id.get(ref)
                if target is None:
                    continue
                t_idf = (target.get("identifier") or "").lower()
                if t_idf.startswith("pipeweakpoint") and item_id not in _linked_ids(target):
                    failures.append(
                        f"valve #{item_id} links to {t_idf} #{ref}, but #{ref} does not link back"
                    )
                if _is_pump_item(target) and item_id not in _linked_ids(target):
                    failures.append(
                        f"valve #{item_id} links to pump #{ref}, but pump #{ref} does not link back"
                    )
        elif idf.startswith("pipeweakpoint"):
            linked_valves = [
                ref
                for ref in links
                if ref in by_id and (by_id[ref].get("identifier") or "").lower() == "valve"
            ]
            if len(linked_valves) != 1:
                failures.append(
                    f"{idf} #{item_id} must link to exactly 1 valve, found {len(linked_valves)} "
                    f"(linked={item.get('linked')!r})"
                )
            else:
                valve_id = linked_valves[0]
                if item_id not in _linked_ids(by_id[valve_id]):
                    failures.append(
                        f"{idf} #{item_id} links to valve #{valve_id}, but valve #{valve_id} does not link back"
                    )
        elif _is_pump_item(item):
            for ref in links:
                target = by_id.get(ref)
                if target is None:
                    continue
                t_idf = (target.get("identifier") or "").lower()
                if t_idf == "valve" and item_id not in _linked_ids(target):
                    failures.append(
                        f"pump #{item_id} links to valve #{ref}, but valve #{ref} does not link back"
                    )

    stats = {
        "entities": len(by_id),
        "items": len(items),
        "wires": len(wires),
        "spare_wires": spare_wires,
        "unknown_prefab_items": sum(unknown_ids.values()),
    }
    return failures, stats


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `tools/check.py <sub or xml>`.

    Args:
        argv: Optional CLI argument list (defaults to `sys.argv[1:]`).

    Returns:
        0 if all checks pass, 1 on any failure.
    """
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("FAIL usage: python -I tools/check.py <sub or xml>", file=sys.stderr)
        return 1
    target = Path(args[0])
    try:
        xml_text = subfile.read_sub_or_xml(target)
    except subfile.SubfileError as err:
        print(f"FAIL {err}")
        return 1

    failures, stats = check_xml(xml_text)
    for reason in failures:
        print(f"FAIL {reason}")
    if failures:
        return 1
    print(
        f"OK {target} (entities={stats['entities']}, items={stats['items']}, "
        f"wires={stats['wires']}, spare_wires={stats['spare_wires']}, "
        f"unknown_skipped={stats['unknown_prefab_items']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
