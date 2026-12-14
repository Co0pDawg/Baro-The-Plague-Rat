"""Fix D: door motion detectors ignore dead bodies, fix vent link, drop dead signalcheck."""

from __future__ import annotations

from tools.xmltext import (
    ItemBlock,
    XmlEditError,
    apply_replacements,
    build_wire_index,
    find_items,
    find_one,
    iter_item_blocks,
    remove_block_span,
    remove_pin_link,
    set_attr_in_tag,
)


def _peers(
    block: ItemBlock,
    pin_name: str,
    wire_endpoints: dict[int, list[tuple[ItemBlock, str, str]]],
) -> list[tuple[ItemBlock, str, int]]:
    """Return `(other_item, other_pin, wire_id)` connected to `(block, pin_name)`."""
    cp = block.elem.find("ConnectionPanel")
    if cp is None:
        return []
    result: list[tuple[ItemBlock, str, int]] = []
    for pin in cp:
        if pin.tag not in ("input", "output") or pin.get("name") != pin_name:
            continue
        for link in pin.findall("link"):
            raw_w = link.get("w")
            if raw_w is None:
                continue
            wid = int(raw_w)
            for other, other_pin, _ in wire_endpoints.get(wid, ()):
                if other.item_id == block.item_id and other_pin == pin_name:
                    continue
                result.append((other, other_pin, wid))
    return result


def _feeds_door_and(
    block: ItemBlock,
    wire_endpoints: dict[int, list[tuple[ItemBlock, str, str]]],
) -> bool:
    """Return True if a motion detector's `state_out` feeds a door-closing AND."""
    for peer, _, _ in _peers(block, "state_out", wire_endpoints):
        if peer.identifier != "andcomponent":
            continue
        for and_target, _, _ in _peers(peer, "signal_out", wire_endpoints):
            if and_target.elem.find("Door") is not None:
                return True
    return False


def fix(text: str) -> str:
    """Apply Fix D (motion detectors, vent link, unused signalcheck cleanup).

    Args:
        text: Submarine XML text.

    Returns:
        Updated submarine XML text.

    Raises:
        XmlEditError: If expected targets are missing, ambiguous, or already modified.
    """
    blocks = iter_item_blocks(text)
    wires_by_id, wire_endpoints = build_wire_index(blocks)

    # 1. The 9 motion detectors whose state_out feeds a door's AND.
    detectors = find_items(
        blocks,
        identifier="motiondetector",
        predicate=lambda b: _feeds_door_and(b, wire_endpoints),
        expected=9,
        label="door motion detectors",
    )

    # 2. Vent whose linked attribute is "19,2".
    bad_vent = find_one(
        blocks,
        identifier="vent",
        predicate=lambda b: b.elem.get("linked") == "19,2",
        label="vent with linked=19,2",
    )

    # 3. Unused signalcheck at 544,-72 (no output wire) and the one wire into it.
    dead_sc = find_one(
        blocks,
        identifier="signalcheckcomponent",
        xy=(544, -72),
        label="unused signalcheck at 544,-72",
    )
    out_peers = _peers(dead_sc, "signal_out", wire_endpoints)
    if out_peers:
        raise XmlEditError(
            f"Expected no output wire on signalcheck@544,-72, found {len(out_peers)}"
        )
    in_peers = _peers(dead_sc, "signal_in", wire_endpoints)
    if len(in_peers) != 1:
        raise XmlEditError(
            f"Expected 1 input wire on signalcheck@544,-72, found {len(in_peers)}"
        )
    adder_block, adder_pin, dead_wire_id = in_peers[0]
    if adder_block.identifier != "addercomponent":
        raise XmlEditError(
            f"Expected signalcheck@544,-72 input from addercomponent, got {adder_block.identifier}"
        )
    if dead_wire_id not in wires_by_id:
        raise XmlEditError(f"Wire {dead_wire_id} into signalcheck@544,-72 not found")
    dead_wire = wires_by_id[dead_wire_id]

    replacements: list[tuple[int, int, str]] = []
    for det in detectors:
        updated_det = set_attr_in_tag(
            det.text,
            "MotionSensor",
            "IgnoreDead",
            "True",
            expected_old="False",
        )
        replacements.append((det.start, det.end, updated_det))

    updated_vent = set_attr_in_tag(
        bad_vent.text,
        "Item",
        "linked",
        "2",
        expected_old="19,2",
    )
    replacements.append((bad_vent.start, bad_vent.end, updated_vent))

    updated_adder = remove_pin_link(adder_block.text, adder_pin, dead_wire_id)
    replacements.append((adder_block.start, adder_block.end, updated_adder))
    replacements.append(remove_block_span(text, dead_wire))
    replacements.append(remove_block_span(text, dead_sc))

    return apply_replacements(text, replacements)
