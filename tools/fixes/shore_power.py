"""Fix A: smooth shore-power handoff with battery charge gate and ramp tracking."""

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
RECT_T = "256,487,15,12"
RECT_G = "272,487,15,13"
RECT_A = "288,487,16,16"
RECT_K = "256,471,15,12"
RECT_M1 = "272,471,15,12"
RECT_M2 = "288,471,15,12"
RECT_SB = "304,471,15,12"

_NEW_POSITIONS = (
    (256, 487),
    (272, 487),
    (288, 487),
    (256, 471),
    (272, 471),
    (288, 471),
    (304, 471),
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

    # Locate template items by content.
    tpl_greater = find_one(blocks, identifier="greatercomponent", xy=(816, 215), label="greater template")
    tpl_and = find_one(blocks, identifier="andcomponent", xy=(208, 424), label="AND template")
    tpl_mem = ramp_mem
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

    # Allocate IDs for the 7 new hidden logic components.
    id_t = alloc.next_id()
    id_g = alloc.next_id()
    id_a = alloc.next_id()
    id_k = alloc.next_id()
    id_m1 = alloc.next_id()
    id_m2 = alloc.next_id()
    id_sb = alloc.next_id()

    # Allocate IDs for the 10 new wires.
    w_not_mul = alloc.next_id()
    w_batt_g = alloc.next_id()
    w_t_g = alloc.next_id()
    w_g_a = alloc.next_id()
    w_ramp_m1 = alloc.next_id()
    w_k_m1 = alloc.next_id()
    w_m1_m2 = alloc.next_id()
    w_a_m2 = alloc.next_id()
    w_m2_sb = alloc.next_id()
    w_sb_div = alloc.next_id()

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
    shore_batt_new = add_pin_link(shore_batt.text, "charge_%", w_batt_g, nl)
    ramp_mem_new = add_pin_link(ramp_mem.text, "signal_out", w_ramp_m1, nl)

    # Re-end reactor load_value_out -> divide 0,-136 signal_in1 to Sb.signal_in1,
    # and connect Sb.signal_out -> divide 0,-136 signal_in1.
    div_load_new = remove_pin_link(div_load.text, "signal_in1", wire_load_div.item_id)
    div_load_new = add_pin_link(div_load_new, "signal_in1", w_sb_div, nl)
    wire_load_div_new = set_wire_nodes(
        wire_load_div.text,
        route_wire(reactor.center, rect_center(RECT_SB)),
    )

    # Build the 7 new hidden item blocks.
    blk_t = clone_item_block(
        tpl_mem.text,
        new_id=id_t,
        new_rect=RECT_T,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"MemoryComponent": {"Value": "20"}},
    )
    blk_t = add_pin_link(blk_t, "signal_out", w_t_g, nl)

    blk_g = clone_item_block(
        tpl_greater.text,
        new_id=id_g,
        new_rect=RECT_G,
        item_attrs={"HiddenInGame": "True"},
        component_attrs={"GreaterComponent": {"Output": "1", "FalseOutput": "0", "TimeFrame": "0"}},
    )
    blk_g = add_pin_link(blk_g, "signal_in1", w_batt_g, nl)
    blk_g = add_pin_link(blk_g, "signal_in2", w_t_g, nl)
    blk_g = add_pin_link(blk_g, "signal_out", w_g_a, nl)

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

    # Build the 10 new wire blocks.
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
            new_id=w_batt_g,
            pos_a=shore_batt.center,
            pos_b=rect_center(RECT_G),
            hidden=True,
        ),
        clone_wire_block(
            tpl_blue_hid,
            new_id=w_t_g,
            pos_a=rect_center(RECT_T),
            pos_b=rect_center(RECT_G),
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
    ]

    replacements = [
        (xor_dock.start, xor_dock.end, xor_new),
        (mul_turb.start, mul_turb.end, mul_turb_new),
        (not_stealth.start, not_stealth.end, not_stealth_new),
        (shore_batt.start, shore_batt.end, shore_batt_new),
        (ramp_mem.start, ramp_mem.end, ramp_mem_new),
        (div_load.start, div_load.end, div_load_new),
        (wire_xor_mul.start, wire_xor_mul.end, wire_xor_mul_new),
        (wire_load_div.start, wire_load_div.end, wire_load_div_new),
    ]
    updated = apply_replacements(text, replacements)
    new_blocks = [blk_t, blk_g, blk_a, blk_k, blk_m1, blk_m2, blk_sb, *new_wires]
    return insert_items_before_closing(updated, new_blocks)
