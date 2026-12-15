"""Fix B: switch backup batteries on automatically when the reactor is dead
and hold them off while shore power is supplying outside stealth."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from tools.xmltext import (
    IdAllocator,
    XmlEditError,
    add_pin_link,
    apply_replacements,
    build_wire_index,
    clone_item_block,
    clone_wire_block,
    detect_newline,
    find_one,
    find_wire_between,
    insert_items_before_closing,
    iter_item_blocks,
    rect_center,
)

# Visible components placed right below the existing battery logic at -64..-16, -168.
RECT_E = "-64,-184,15,13"
RECT_N = "-48,-184,15,13"
RECT_B2 = "-32,-184,15,14"
RECT_OFF = "-16,-184,15,14"

_NEW_POSITIONS = (
    (-64, -184),
    (-48, -184),
    (-32, -184),
    (-16, -184),
)

_EXPECTED_NOT_STEALTH_OUT_PINS = 5
_EXPECTED_SHORE_AND_OUT_PINS = 3
_EXPECTED_BATT_RELAY_SET_STATE_PINS = 4


def _count_pin_links(block_text: str, pin_name: str) -> int:
    """Count `<link>` children on `pin_name` inside an `<Item>` block."""
    elem = ET.fromstring(block_text)
    cp = elem.find("ConnectionPanel")
    if cp is None:
        raise XmlEditError(f"Item {elem.get('identifier')} missing ConnectionPanel")
    for pin in cp:
        if pin.tag in ("input", "output") and pin.get("name") == pin_name:
            return len(pin.findall("link"))
    raise XmlEditError(f"Pin {pin_name!r} not found on {elem.get('identifier')}")


def fix(text: str) -> str:
    """Apply Fix B (backup battery auto-on on dead reactor) to submarine XML text.

    Requires Fix A to have been applied so the shore-mode AND (`A`) exists.

    Args:
        text: Submarine XML text (with Fix A already applied).

    Returns:
        Updated submarine XML text with dead-reactor battery enable logic added.

    Raises:
        XmlEditError: If prerequisites are missing, ambiguous, or Fix B is already applied.
    """
    nl = detect_newline(text)
    blocks = iter_item_blocks(text)

    # Guard against double-application at target coordinates.
    occupied = {b.xy for b in blocks if b.elem.find("Wire") is None}
    for pos in _NEW_POSITIONS:
        if pos in occupied:
            raise XmlEditError(
                f"Fix B already applied or position occupied at {pos}"
            )

    reactor = find_one(blocks, identifier="reactor1", label="reactor")
    batt_relay = find_one(blocks, identifier="relaycomponent", xy=(-335, 56), label="battery output relay")
    xor_dock = find_one(blocks, identifier="xorcomponent", xy=(240, 454), label="dock XOR")
    not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167), label="not-stealth NOT")

    # Locate Fix A's shore-mode AND (`A`) by content: hidden AND fed by dock XOR on signal_in1.
    _, wire_endpoints = build_wire_index(blocks)
    xor_out_wires: set[int] = set()
    xor_cp = xor_dock.elem.find("ConnectionPanel")
    if xor_cp is not None:
        for pin in xor_cp:
            if pin.tag == "output" and pin.get("name") == "signal_out":
                for link in pin.findall("link"):
                    raw_w = link.get("w")
                    if raw_w is not None:
                        xor_out_wires.add(int(raw_w))

    shore_and_candidates = []
    for wid in sorted(xor_out_wires):
        for endpoint, pin_name, _ in wire_endpoints.get(wid, ()):
            if (
                endpoint.identifier == "andcomponent"
                and endpoint.elem.get("HiddenInGame") == "True"
                and pin_name == "signal_in1"
            ):
                shore_and_candidates.append(endpoint)
    if len(shore_and_candidates) != 1:
        raise XmlEditError(
            f"Expected 1 shore-mode AND (from Fix A), found {len(shore_and_candidates)}"
        )
    shore_and = shore_and_candidates[0]

    # Templates named in spec.
    existing_sigcheck = find_one(
        blocks,
        identifier="signalcheckcomponent",
        xy=(-48, -168),
        label="existing reactor power signalcheck",
    )
    tpl_not = find_one(blocks, identifier="notcomponent", xy=(-352, 56), label="NOT template")
    tpl_and = find_one(blocks, identifier="andcomponent", xy=(-64, -168), label="AND template")

    # Visible bluewire template: existing reactor power_value_out -> signalcheck -48,-168 wire.
    tpl_blue_vis = find_wire_between(
        blocks,
        reactor,
        "power_value_out",
        existing_sigcheck,
        "signal_in",
        label="visible bluewire template",
    ).text

    alloc = IdAllocator(text)
    id_e = alloc.next_id()
    id_n = alloc.next_id()
    id_b2 = alloc.next_id()
    id_off = alloc.next_id()

    w_rx_e = alloc.next_id()
    w_a_n = alloc.next_id()
    w_e_b2 = alloc.next_id()
    w_n_b2 = alloc.next_id()
    w_b2_relay = alloc.next_id()
    w_a_off = alloc.next_id()
    w_ns_off = alloc.next_id()
    w_off_relay = alloc.next_id()

    # Update existing items' pins.
    reactor_new = add_pin_link(reactor.text, "power_value_out", w_rx_e, nl)
    shore_and_new = add_pin_link(shore_and.text, "signal_out", w_a_n, nl)
    shore_and_new = add_pin_link(shore_and_new, "signal_out", w_a_off, nl)
    not_stealth_new = add_pin_link(not_stealth.text, "signal_out", w_ns_off, nl)
    batt_relay_new = add_pin_link(batt_relay.text, "set_state", w_b2_relay, nl)
    batt_relay_new = add_pin_link(batt_relay_new, "set_state", w_off_relay, nl)

    # Assert exact pin counts mandated by the spec.
    ns_count = _count_pin_links(not_stealth_new, "signal_out")
    if ns_count != _EXPECTED_NOT_STEALTH_OUT_PINS:
        raise XmlEditError(
            f"NOT 896,167 signal_out expected {_EXPECTED_NOT_STEALTH_OUT_PINS} wires, got {ns_count}"
        )
    a_count = _count_pin_links(shore_and_new, "signal_out")
    if a_count != _EXPECTED_SHORE_AND_OUT_PINS:
        raise XmlEditError(
            f"Shore AND signal_out expected {_EXPECTED_SHORE_AND_OUT_PINS} wires, got {a_count}"
        )
    relay_count = _count_pin_links(batt_relay_new, "set_state")
    if relay_count != _EXPECTED_BATT_RELAY_SET_STATE_PINS:
        raise XmlEditError(
            f"Battery relay set_state expected {_EXPECTED_BATT_RELAY_SET_STATE_PINS} wires, got {relay_count}"
        )

    # Create E (continuous NOT so broken reactor sending no signal still outputs "1"), N, B2, OFF.
    blk_e = clone_item_block(
        tpl_not.text,
        new_id=id_e,
        new_rect=RECT_E,
        item_attrs={"HiddenInGame": "False"},
        component_attrs={"NotComponent": {"ContinuousOutput": "True"}},
    )
    blk_e = add_pin_link(blk_e, "signal_in", w_rx_e, nl)
    blk_e = add_pin_link(blk_e, "signal_out", w_e_b2, nl)

    blk_n = clone_item_block(
        tpl_not.text,
        new_id=id_n,
        new_rect=RECT_N,
        item_attrs={"HiddenInGame": "False"},
        component_attrs={"NotComponent": {"ContinuousOutput": "False"}},
    )
    blk_n = add_pin_link(blk_n, "signal_in", w_a_n, nl)
    blk_n = add_pin_link(blk_n, "signal_out", w_n_b2, nl)

    blk_b2 = clone_item_block(
        tpl_and.text,
        new_id=id_b2,
        new_rect=RECT_B2,
        item_attrs={"HiddenInGame": "False"},
        component_attrs={
            "AndComponent": {
                "Output": "1",
                "FalseOutput": "",
                "TimeFrame": "0",
            }
        },
    )
    blk_b2 = add_pin_link(blk_b2, "signal_in1", w_e_b2, nl)
    blk_b2 = add_pin_link(blk_b2, "signal_in2", w_n_b2, nl)
    blk_b2 = add_pin_link(blk_b2, "signal_out", w_b2_relay, nl)

    blk_off = clone_item_block(
        tpl_and.text,
        new_id=id_off,
        new_rect=RECT_OFF,
        item_attrs={"HiddenInGame": "False"},
        component_attrs={
            "AndComponent": {
                "Output": "0",
                "FalseOutput": "",
                "TimeFrame": "0",
            }
        },
    )
    blk_off = add_pin_link(blk_off, "signal_in1", w_a_off, nl)
    blk_off = add_pin_link(blk_off, "signal_in2", w_ns_off, nl)
    blk_off = add_pin_link(blk_off, "signal_out", w_off_relay, nl)

    new_wires = [
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_rx_e,
            pos_a=reactor.center,
            pos_b=rect_center(RECT_E),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_a_n,
            pos_a=shore_and.center,
            pos_b=rect_center(RECT_N),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_e_b2,
            pos_a=rect_center(RECT_E),
            pos_b=rect_center(RECT_B2),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_n_b2,
            pos_a=rect_center(RECT_N),
            pos_b=rect_center(RECT_B2),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_b2_relay,
            pos_a=rect_center(RECT_B2),
            pos_b=batt_relay.center,
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_a_off,
            pos_a=shore_and.center,
            pos_b=rect_center(RECT_OFF),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_ns_off,
            pos_a=not_stealth.center,
            pos_b=rect_center(RECT_OFF),
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_off_relay,
            pos_a=rect_center(RECT_OFF),
            pos_b=batt_relay.center,
            hidden=False,
        ),
    ]

    replacements = [
        (reactor.start, reactor.end, reactor_new),
        (shore_and.start, shore_and.end, shore_and_new),
        (not_stealth.start, not_stealth.end, not_stealth_new),
        (batt_relay.start, batt_relay.end, batt_relay_new),
    ]
    updated = apply_replacements(text, replacements)
    return insert_items_before_closing(updated, [blk_e, blk_n, blk_b2, blk_off, *new_wires])
