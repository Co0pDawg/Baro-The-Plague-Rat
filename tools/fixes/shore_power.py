"""Fix A: smooth shore-power handoff with a latched battery charge gate and ramp tracking.

`G` (charge % > threshold) decides whether shore power carries the sub:

- `C` turns `G`'s output into its next threshold: 20 while on, 95 while off. A signal check
  answers within the same call, so `G` can never see an outdated threshold and flicker.
- `M` is the charge % times `E`, and `E` is 1 while docked and not locked out. Otherwise
  `G` sees a charge of 0 and stays off.

So shore power takes over once the shore battery is nearly full, and hands back to the
reactor at 20 %. `G` is then locked out until the sub undocks:

- `O` and `W` remember that `G` was on at some point during this docking.
- `Q` is 1 while `G` was on, or the reactor made power, within the last 5 s. That gives the
  reactor time to start. With a broken or switched-off reactor it ends the lockout, and
  shore power is tried again when the battery is full.
- `P` is `W` and `Q`; `L` sends 0 (locked out) while `P` is on and `G` is off, else 1.

Without the lockout, an outpost that supplies less than the load makes the reactor switch
back and forth every few seconds: the battery is small (100 kWmin), so two thresholds alone
do not help. The lockout needs `W` because the battery cannot recharge at sea: a sub that
arrives with it empty must still get shore power at a good outpost.
"""

from __future__ import annotations

from tools.xmltext import (
    IdAllocator,
    XmlEditError,
    add_pin_link,
    apply_replacements,
    clone_item_block,
    clone_wire_block,
    detect_newline,
    find_one,
    find_wire_between,
    insert_items_before_closing,
    iter_item_blocks,
    rect_center,
    remove_pin_link,
    route_wire,
    set_attr_in_tag,
    set_wire_nodes,
)

# Tidy 16 px grid near 256..320, 471..519, clear of existing items (shuttlebattery occupies y=506..568).
RECT_L = "256,487,15,13"
RECT_G = "272,487,15,13"
RECT_A = "288,487,16,16"
RECT_K = "256,471,15,12"
RECT_M1 = "272,471,15,12"
RECT_M2 = "288,471,15,12"
RECT_SB = "304,471,15,12"
RECT_P = "304,487,16,16"
RECT_Q = "320,487,15,13"
RECT_E = "320,471,16,16"
RECT_O = "336,487,15,13"
RECT_W = "336,471,16,16"
RECT_M = "352,487,15,12"
RECT_C = "352,471,15,13"

SHORE_DROP_PCT = "20"
SHORE_START_PCT = "95"
REACTOR_START_S = "5"

_NEW_POSITIONS = (
    (256, 487),
    (272, 487),
    (288, 487),
    (256, 471),
    (272, 471),
    (288, 471),
    (304, 471),
    (304, 487),
    (320, 487),
    (320, 471),
    (336, 487),
    (336, 471),
    (352, 487),
    (352, 471),
)


def fix(text: str) -> str:
    """Apply Fix A (shore power handoff) to submarine XML text.

    Args:
        text: Unmodified (or pre-Fix-A) submarine XML text.

    Returns:
        Updated submarine XML text with shore-power handoff logic added.

    Raises:
        XmlEditError: If expected targets are missing, ambiguous, or already modified.
    """
    nl = detect_newline(text)
    blocks = iter_item_blocks(text)

    # Guard against double-application at the target grid coordinates.
    occupied = {b.xy for b in blocks if b.elem.find("Wire") is None}
    for pos in _NEW_POSITIONS:
        if pos in occupied:
            raise XmlEditError(
                f"Fix A already applied or position occupied at {pos}"
            )

    # Locate existing targets by content (identifier + rect).
    xor_dock = find_one(blocks, identifier="xorcomponent", xy=(240, 454), label="dock XOR")
    mul_turb = find_one(blocks, identifier="multiplycomponent", xy=(16, -152), label="turbine multiply")
    not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167), label="stealth NOT")
    shore_batt = find_one(blocks, identifier="shuttlebattery", xy=(224, 568), label="shore shuttlebattery")
    ramp_mem = find_one(blocks, identifier="memorycomponent", xy=(208, 487), label="ramp memory")
    div_load = find_one(blocks, identifier="dividecomponent", xy=(0, -136), label="load divide")
    reactor = find_one(blocks, identifier="reactor1", label="reactor")
    dock = find_one(blocks, identifier="dockinghatch", xy=(64, 481), label="docking hatch")

    # Locate template items by content.
    tpl_greater = find_one(blocks, identifier="greatercomponent", xy=(816, 215), label="greater template")
    tpl_and = find_one(blocks, identifier="andcomponent", xy=(208, 424), label="AND template")
    tpl_mem = ramp_mem
    tpl_check = find_one(blocks, identifier="signalcheckcomponent", xy=(-48, -168), label="signal check template")
    tpl_or = next((b for b in blocks if b.identifier == "orcomponent"), None)
    if tpl_or is None:
        raise XmlEditError("No OR component to clone")
    tpl_mul = find_one(blocks, identifier="multiplycomponent", xy=(224, 487), label="multiply template")
    tpl_sub = find_one(blocks, identifier="subtractcomponent", xy=(560, -40), label="subtract template")

    # Locate existing wires to re-end and use as wire colour templates.
    wire_xor_mul = find_wire_between(
        blocks,
        xor_dock,
        "signal_out",
        mul_turb,
        "signal_in2",
        label="XOR->multiply wire",
    )
    wire_load_div = find_wire_between(
        blocks,
        reactor,
        "load_value_out",
        div_load,
        "signal_in1",
        label="reactor load->divide wire",
    )
    # Visible bluewire template: wire_load_div (bluewire, HiddenInGame="False").
    tpl_blue_vis = wire_load_div.text
    # Hidden bluewire template: ramp oscillator -> ramp adder wire.
    ramp_osc = find_one(blocks, identifier="oscillator", xy=(240, 503), label="ramp oscillator")
    ramp_add = find_one(blocks, identifier="addercomponent", xy=(240, 487), label="ramp adder")
    tpl_blue_hid = find_wire_between(
        blocks,
        ramp_osc,
        "signal_out",
        ramp_add,
        "signal_in1",
        label="hidden bluewire template",
    ).text

    alloc = IdAllocator(text)

    # Allocate IDs for the 14 new hidden logic components.
    id_l = alloc.next_id()
    id_g = alloc.next_id()
    id_a = alloc.next_id()
    id_k = alloc.next_id()
    id_m1 = alloc.next_id()
    id_m2 = alloc.next_id()
    id_sb = alloc.next_id()
    id_p = alloc.next_id()
    id_q = alloc.next_id()
    id_e = alloc.next_id()
    id_o = alloc.next_id()
    id_w = alloc.next_id()
    id_m = alloc.next_id()
    id_c = alloc.next_id()

    # Allocate IDs for the new wires outside the threshold logic.
    w_not_mul = alloc.next_id()
    w_batt_m = alloc.next_id()
    w_g_a = alloc.next_id()
    w_ramp_m1 = alloc.next_id()
    w_k_m1 = alloc.next_id()
    w_m1_m2 = alloc.next_id()
    w_a_m2 = alloc.next_id()
    w_m2_sb = alloc.next_id()
    w_sb_div = alloc.next_id()
    w_dock_e = alloc.next_id()
    w_dock_w = alloc.next_id()
    w_reactor_q = alloc.next_id()
    # Wires between the threshold parts: (from part, to part, to pin) -> wire ID.
    gate_wires = {
        link: alloc.next_id()
        for link in (
            ("G", "C", "signal_in"),
            ("C", "G", "signal_in2"),
            ("G", "O", "signal_in1"),
            ("W", "O", "signal_in2"),
            ("O", "W", "signal_in2"),
            ("G", "Q", "signal_in1"),
            ("W", "P", "signal_in1"),
            ("Q", "P", "signal_in2"),
            ("P", "L", "signal_in1"),
            ("G", "L", "signal_in2"),
            ("L", "E", "signal_in2"),
            ("E", "M", "signal_in2"),
            ("M", "G", "signal_in1"),
        )
    }

    def link_gate_part(block_text: str, part: str) -> str:
        """Add the links of every `gate_wires` wire that starts or ends at `part`."""
        for (src, dst, dst_pin), wire_id in gate_wires.items():
            if src == part:
                block_text = add_pin_link(block_text, "signal_out", wire_id, nl)
            if dst == part:
                block_text = add_pin_link(block_text, dst_pin, wire_id, nl)
        return block_text

    # 1. Flip XOR 240,454 outputs: Output "0" -> "1", FalseOutput "1" -> "0".
    xor_new = set_attr_in_tag(xor_dock.text, "XorComponent", "Output", "1", expected_old="0")
    xor_new = set_attr_in_tag(xor_new, "XorComponent", "FalseOutput", "0", expected_old="1")

    # 2. Re-end wire_xor_mul: remove from mul_turb.signal_in2, route to A.signal_in1.
    mul_turb_new = remove_pin_link(mul_turb.text, "signal_in2", wire_xor_mul.item_id)
    wire_xor_mul_new = set_wire_nodes(
        wire_xor_mul.text,
        route_wire(xor_dock.center, rect_center(RECT_A)),
    )

    # 3. Connect NOT 896,167 signal_out -> mul_turb signal_in2.
    not_stealth_new = add_pin_link(not_stealth.text, "signal_out", w_not_mul, nl)
    mul_turb_new = add_pin_link(mul_turb_new, "signal_in2", w_not_mul, nl)

    # 4. Wire existing pins to new shore-power components.
    shore_batt_new = add_pin_link(shore_batt.text, "charge_%", w_batt_m, nl)
    dock_new = add_pin_link(dock.text, "state_out", w_dock_e, nl)
    dock_new = add_pin_link(dock_new, "state_out", w_dock_w, nl)
    reactor_new = add_pin_link(reactor.text, "power_value_out", w_reactor_q, nl)
    ramp_mem_new = add_pin_link(ramp_mem.text, "signal_out", w_ramp_m1, nl)

    # Re-end reactor load_value_out -> divide 0,-136 signal_in1 to Sb.signal_in1,
    # and connect Sb.signal_out -> divide 0,-136 signal_in1.
    div_load_new = remove_pin_link(div_load.text, "signal_in1", wire_load_div.item_id)
    div_load_new = add_pin_link(div_load_new, "signal_in1", w_sb_div, nl)
    wire_load_div_new = set_wire_nodes(
        wire_load_div.text,
        route_wire(reactor.center, rect_center(RECT_SB)),
    )

    # Build the 14 new hidden item blocks.
    def gate_part(part: str, template: str, part_id: int, rect: str, tag: str, **attrs: str) -> str:
        """Clone one threshold part and link it to the others."""
        block_text = clone_item_block(
            template,
            new_id=part_id,
            new_rect=rect,
            item_attrs={"HiddenInGame": "True"},
            component_attrs={tag: attrs},
        )
        return link_gate_part(block_text, part)

    on_off = {"Output": "1", "FalseOutput": "0"}
    blk_l = gate_part(
        "L", tpl_greater.text, id_l, RECT_L, "GreaterComponent",
        Output="0", FalseOutput="1", TimeFrame="0",
    )
    blk_c = gate_part(
        "C", tpl_check.text, id_c, RECT_C, "SignalCheckComponent",
        TargetSignal="1", Output=SHORE_DROP_PCT, FalseOutput=SHORE_START_PCT,
    )
    blk_e = gate_part("E", tpl_and.text, id_e, RECT_E, "AndComponent", TimeFrame="0", **on_off)
    blk_e = add_pin_link(blk_e, "signal_in1", w_dock_e, nl)
    blk_m = gate_part("M", tpl_mul.text, id_m, RECT_M, "MultiplyComponent", TimeFrame="0")
    blk_m = add_pin_link(blk_m, "signal_in1", w_batt_m, nl)
    blk_o = gate_part("O", tpl_or.text, id_o, RECT_O, "OrComponent", TimeFrame="0", **on_off)
    blk_w = gate_part("W", tpl_and.text, id_w, RECT_W, "AndComponent", TimeFrame="0", **on_off)
    blk_w = add_pin_link(blk_w, "signal_in1", w_dock_w, nl)
    blk_q = gate_part(
        "Q", tpl_or.text, id_q, RECT_Q, "OrComponent", TimeFrame=REACTOR_START_S, **on_off
    )
    blk_q = add_pin_link(blk_q, "signal_in2", w_reactor_q, nl)
    blk_p = gate_part("P", tpl_and.text, id_p, RECT_P, "AndComponent", TimeFrame="0", **on_off)

    blk_g = clone_item_block(
        tpl_greater.text,
        new_id=id_g,
        new_rect=RECT_G,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"GreaterComponent": {"Output": "1", "FalseOutput": "0", "TimeFrame": "0"}},
    )
    # Until `C` first answers, use the normal start threshold. Without it `G` could compare
    # with 0 on the first frame, switch on at a low charge, drop, and lock itself out.
    if blk_g.count("<GreaterComponent ") != 1 or "Value2=" in blk_g:
        raise XmlEditError("Greater template does not have the expected attributes")
    blk_g = blk_g.replace("<GreaterComponent ", f'<GreaterComponent Value2="{SHORE_START_PCT}" ', 1)
    blk_g = add_pin_link(blk_g, "signal_out", w_g_a, nl)
    blk_g = link_gate_part(blk_g, "G")

    blk_a = clone_item_block(
        tpl_and.text,
        new_id=id_a,
        new_rect=RECT_A,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"AndComponent": {"Output": "1", "FalseOutput": "0", "TimeFrame": "0"}},
    )
    blk_a = add_pin_link(blk_a, "signal_in1", wire_xor_mul.item_id, nl)
    blk_a = add_pin_link(blk_a, "signal_in2", w_g_a, nl)
    blk_a = add_pin_link(blk_a, "signal_out", w_a_m2, nl)

    blk_k = clone_item_block(
        tpl_mem.text,
        new_id=id_k,
        new_rect=RECT_K,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"MemoryComponent": {"Value": "36"}},
    )
    blk_k = add_pin_link(blk_k, "signal_out", w_k_m1, nl)

    blk_m1 = clone_item_block(
        tpl_mul.text,
        new_id=id_m1,
        new_rect=RECT_M1,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"MultiplyComponent": {"TimeFrame": "0"}},
    )
    blk_m1 = add_pin_link(blk_m1, "signal_in1", w_ramp_m1, nl)
    blk_m1 = add_pin_link(blk_m1, "signal_in2", w_k_m1, nl)
    blk_m1 = add_pin_link(blk_m1, "signal_out", w_m1_m2, nl)

    blk_m2 = clone_item_block(
        tpl_mul.text,
        new_id=id_m2,
        new_rect=RECT_M2,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"MultiplyComponent": {"TimeFrame": "0"}},
    )
    blk_m2 = add_pin_link(blk_m2, "signal_in1", w_m1_m2, nl)
    blk_m2 = add_pin_link(blk_m2, "signal_in2", w_a_m2, nl)
    blk_m2 = add_pin_link(blk_m2, "signal_out", w_m2_sb, nl)

    blk_sb = clone_item_block(
        tpl_sub.text,
        new_id=id_sb,
        new_rect=RECT_SB,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"SubtractComponent": {"ClampMin": "0", "TimeFrame": "0"}},
    )
    blk_sb = add_pin_link(blk_sb, "signal_in1", wire_load_div.item_id, nl)
    blk_sb = add_pin_link(blk_sb, "signal_in2", w_m2_sb, nl)
    blk_sb = add_pin_link(blk_sb, "signal_out", w_sb_div, nl)

    gate_rects = {
        "G": RECT_G,
        "L": RECT_L,
        "C": RECT_C,
        "E": RECT_E,
        "O": RECT_O,
        "W": RECT_W,
        "Q": RECT_Q,
        "P": RECT_P,
        "M": RECT_M,
    }

    # Build the new wire blocks.
    new_wires = [
        clone_wire_block(
            tpl_blue_vis,
            new_id=w_not_mul,
            pos_a=not_stealth.center,
            pos_b=mul_turb.center,
            hidden=False,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_batt_m,
            pos_a=shore_batt.center,
            pos_b=rect_center(RECT_M),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_g_a,
            pos_a=rect_center(RECT_G),
            pos_b=rect_center(RECT_A),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_ramp_m1,
            pos_a=ramp_mem.center,
            pos_b=rect_center(RECT_M1),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_k_m1,
            pos_a=rect_center(RECT_K),
            pos_b=rect_center(RECT_M1),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_m1_m2,
            pos_a=rect_center(RECT_M1),
            pos_b=rect_center(RECT_M2),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_a_m2,
            pos_a=rect_center(RECT_A),
            pos_b=rect_center(RECT_M2),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_m2_sb,
            pos_a=rect_center(RECT_M2),
            pos_b=rect_center(RECT_SB),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_sb_div,
            pos_a=rect_center(RECT_SB),
            pos_b=div_load.center,
            hidden=True,
        ),
        *(
            clone_wire_block(
                tpl_blue_hid,
                new_id=wire_id,
                pos_a=item.center,
                pos_b=rect_center(rect),
                hidden=True,
            )
            for wire_id, item, rect in (
                (w_dock_e, dock, RECT_E),
                (w_dock_w, dock, RECT_W),
                (w_reactor_q, reactor, RECT_Q),
            )
        ),
        *(
            clone_wire_block(
                tpl_blue_hid,
                new_id=wire_id,
                pos_a=rect_center(gate_rects[src]),
                pos_b=rect_center(gate_rects[dst]),
                hidden=True,
            )
            for (src, dst, _), wire_id in gate_wires.items()
        ),
    ]

    replacements = [
        (xor_dock.start, xor_dock.end, xor_new),
        (mul_turb.start, mul_turb.end, mul_turb_new),
        (not_stealth.start, not_stealth.end, not_stealth_new),
        (shore_batt.start, shore_batt.end, shore_batt_new),
        (ramp_mem.start, ramp_mem.end, ramp_mem_new),
        (dock.start, dock.end, dock_new),
        (reactor.start, reactor.end, reactor_new),
        (div_load.start, div_load.end, div_load_new),
        (wire_xor_mul.start, wire_xor_mul.end, wire_xor_mul_new),
        (wire_load_div.start, wire_load_div.end, wire_load_div_new),
    ]
    updated = apply_replacements(text, replacements)
    new_blocks = [
        *(blk_l, blk_g, blk_a, blk_k, blk_m1, blk_m2, blk_sb),
        *(blk_p, blk_q, blk_e, blk_o, blk_w, blk_m, blk_c),
        *new_wires,
    ]
    return insert_items_before_closing(updated, new_blocks)
