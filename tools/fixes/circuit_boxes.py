"""Move 99 loose logic components into six circuit boxes without changing behaviour.

All targets are matched strictly by content (`identifier` and `rect` origin),
never by entity ID. Box XML structure matches Barotrauma's game-saved format
(a sub saved by the game, `CircuitBox.cs`, `ItemContainer.cs`, `Connection.cs`).
"""

from __future__ import annotations

import collections
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re
from xml.sax.saxutils import escape as xml_escape

from tools.xmltext import (
    IdAllocator,
    ItemBlock,
    XmlEditError,
    apply_replacements,
    build_wire_index,
    detect_newline,
    find_one,
    insert_items_before_closing,
    iter_item_blocks,
    remove_block_span,
    remove_pin_link,
    route_wire,
    set_attr_in_tag,
    set_wire_nodes,
)

BOX_WIDTH = 32
BOX_HEIGHT = 32
COMP_CONTAINER_SLOTS = 64
WIRE_CONTAINER_SLOTS = 10
WIRE_CONTAINER_STACK = 32
MAX_BOX_PINS = 10
MAX_OUTSIDE_WIRES_PER_PIN = 5

GRID_DX = 360
GRID_DY = 320
IO_MARGIN_X = 480
LABEL_OFFSET_Y = 380

_CIRCUITBOX_PANEL_PINS: tuple[tuple[str, str], ...] = (
    ("input", "signal_in1"),
    ("input", "signal_in2"),
    ("input", "signal_in3"),
    ("input", "signal_in4"),
    ("input", "signal_in5"),
    ("input", "signal_in6"),
    ("input", "signal_in7"),
    ("input", "signal_in8"),
    ("output", "signal_out1"),
    ("output", "signal_out2"),
    ("output", "signal_out3"),
    ("output", "signal_out4"),
    ("output", "signal_out5"),
    ("output", "signal_out6"),
    ("output", "signal_out7"),
    ("output", "signal_out8"),
    ("input", "signal_in0"),
    ("input", "signal_in9"),
    ("output", "signal_out0"),
    ("output", "signal_out9"),
)


@dataclass(frozen=True)
class BoxSpec:
    """Content-based specification of one circuit box to create."""

    code: str
    name: str
    summary: str
    anchor: tuple[str, tuple[int, int]]
    parts: tuple[tuple[str, tuple[int, int]], ...]
    input_labels: tuple[tuple[tuple[str, tuple[int, int], str], str], ...]
    output_labels: tuple[tuple[tuple[str, tuple[int, int], str], str], ...]


BOX_SPECS: tuple[BoxSpec, ...] = (
    BoxSpec(
        code="A",
        name="Reactor control",
        summary="Reactor turbine/fission math, meltdown shutdown, and shore power ramp handoff.",
        anchor=("multiplycomponent", (16, -152)),
        parts=(
            ("memorycomponent", (-15, -136)),
            ("dividecomponent", (0, -136)),
            ("dividecomponent", (0, -152)),
            ("multiplycomponent", (17, -136)),
            ("multiplycomponent", (16, -152)),
            ("multiplycomponent", (0, -169)),
            ("memorycomponent", (-15, -169)),
            ("signalcheckcomponent", (-32, -169)),
            ("xorcomponent", (240, 454)),
            ("relaycomponent", (224, 455)),
            ("multiplycomponent", (224, 487)),
            ("addercomponent", (240, 487)),
            ("oscillator", (240, 503)),
            ("memorycomponent", (208, 487)),
            ("greatercomponent", (256, 487)),
            ("greatercomponent", (272, 487)),
            ("andcomponent", (288, 487)),
            ("memorycomponent", (256, 471)),
            ("multiplycomponent", (272, 471)),
            ("multiplycomponent", (288, 471)),
            ("subtractcomponent", (304, 471)),
            ("andcomponent", (304, 487)),
            ("orcomponent", (320, 487)),
            ("andcomponent", (320, 471)),
            ("orcomponent", (336, 487)),
            ("andcomponent", (336, 471)),
            ("multiplycomponent", (352, 487)),
            ("signalcheckcomponent", (352, 471)),
        ),
        input_labels=(
            (("reactor1", (-309, -31), "load_value_out"), "Reactor load"),
            (("reactor1", (-309, -31), "fuel_out"), "Reactor fuel"),
            (("reactor1", (-309, -31), "meltdown_warning"), "Meltdown warn"),
            (("notcomponent", (896, 167), "signal_out"), "Not stealth"),
            (("dockinghatch", (64, 481), "state_out"), "Docked"),
            (("switch", (-112, -57), "signal_out"), "Hold reactor"),
            (("shuttlebattery", (224, 568), "charge_%"), "Shore charge %"),
            (("reactor1", (-309, -31), "power_value_out"), "Reactor power"),
        ),
        output_labels=(
            (("reactor1", (-309, -31), "set_turbineoutput"), "Turbine target"),
            (("reactor1", (-309, -31), "set_fissionrate"), "Fission target"),
            (("reactor1", (-309, -31), "shutdown"), "Shutdown"),
            (("shuttlebattery", (224, 568), "set_rate"), "Shore rate"),
            (("andcomponent", (288, 487), "signal_out"), "Shore active"),
        ),
    ),
    BoxSpec(
        code="B",
        name="Backup power and stealth",
        summary="Backup battery relay control, stealth inverter, aux battery rate, and stealth engine limit.",
        anchor=("andcomponent", (-64, -168)),
        parts=(
            ("notcomponent", (896, 167)),
            ("signalcheckcomponent", (-320, 56)),
            ("andcomponent", (-64, -168)),
            ("signalcheckcomponent", (-48, -168)),
            ("notcomponent", (-64, -184)),
            ("notcomponent", (-48, -184)),
            ("andcomponent", (-32, -184)),
            ("andcomponent", (-16, -184)),
            ("multiplycomponent", (16, 200)),
            ("memorycomponent", (16, 215)),
            ("signalcheckcomponent", (-1136, -73)),
            ("multiplycomponent", (-1168, -72)),
        ),
        input_labels=(
            (("reactor1", (-309, -31), "power_value_out"), "Reactor power"),
            (("relaycomponent", (896, 152), "state_out"), "Stealth state"),
            (("andcomponent", (288, 487), "signal_out"), "Shore active"),
            (("navterminal", (912, 151), "velocity_x_out"), "Nav thrust X"),
        ),
        output_labels=(
            (("notcomponent", (896, 167), "signal_out"), "Not stealth"),
            (("relaycomponent", (-335, 56), "set_state"), "Backup relay"),
            (("shuttlebattery", (48, 167), "set_rate"), "Aux batt rate"),
            (("largeengine", (-1663, -40), "set_force"), "Engine force"),
        ),
    ),
    BoxSpec(
        code="C",
        name="Battery charge rate",
        summary="Averages the five backup batteries' charge % and computes charge rate and % label.",
        anchor=("addercomponent", (416, -72)),
        parts=(
            ("addercomponent", (272, -72)),
            ("addercomponent", (288, -72)),
            ("addercomponent", (304, -72)),
            ("addercomponent", (320, -72)),
            ("memorycomponent", (336, -56)),
            ("dividecomponent", (336, -72)),
            ("roundcomponent", (353, -71)),
            ("concatcomponent", (369, -71)),
            ("memorycomponent", (369, -56)),
            ("multiplycomponent", (384, -72)),
            ("memorycomponent", (384, -57)),
            ("addercomponent", (416, -72)),
            ("memorycomponent", (416, -57)),
        ),
        input_labels=(
            (("battery", (-370, 39), "charge_%"), "Batt 1 charge %"),
            (("battery", (-307, 39), "charge_%"), "Batt 2 charge %"),
            (("battery", (-243, 39), "charge_%"), "Batt 3 charge %"),
            (("battery", (-179, 39), "charge_%"), "Batt 4 charge %"),
            (("battery", (-115, 39), "charge_%"), "Batt 5 charge %"),
        ),
        output_labels=(
            (("concatcomponent", (369, -71), "signal_out"), "Charge % text"),
            (("battery", (-370, 39), "set_rate"), "Batt charge rate"),
        ),
    ),
    BoxSpec(
        code="D",
        name="Battery monitor",
        summary="Estimates backup runtime MM:SS, switches bridge battery text display, and drives charge relay.",
        anchor=("multiplycomponent", (592, -40)),
        parts=(
            ("addercomponent", (496, -40)),
            ("addercomponent", (512, -40)),
            ("addercomponent", (528, -40)),
            ("addercomponent", (544, -40)),
            ("subtractcomponent", (560, -40)),
            ("delaycomponent", (544, -57)),
            ("dividecomponent", (576, -40)),
            ("multiplycomponent", (592, -40)),
            ("memorycomponent", (592, -57)),
            ("dividecomponent", (608, -40)),
            ("memorycomponent", (624, -40)),
            ("floorcomponent", (608, -56)),
            ("modulocomponent", (640, -40)),
            ("modulocomponent", (672, -40)),
            ("concatcomponent", (624, -72)),
            ("concatcomponent", (672, -72)),
            ("floorcomponent", (672, -56)),
            ("memorycomponent", (624, -57)),
            ("dividecomponent", (656, -57)),
            ("memorycomponent", (656, -41)),
            ("memorycomponent", (720, -57)),
            ("relaycomponent", (704, -57)),
            ("relaycomponent", (736, -57)),
            ("delaycomponent", (720, -41)),
            ("floorcomponent", (640, -56)),
            ("concatcomponent", (640, -72)),
            ("notcomponent", (720, -72)),
            ("relaycomponent", (800, -56)),
            ("notcomponent", (816, -56)),
            ("relaycomponent", (832, -56)),
            ("signalcheckcomponent", (-304, 56)),
            ("notcomponent", (-352, 56)),
        ),
        input_labels=(
            (("battery", (-370, 39), "charge"), "Batt 1 charge"),
            (("battery", (-307, 39), "charge"), "Batt 2 charge"),
            (("battery", (-243, 39), "charge"), "Batt 3 charge"),
            (("battery", (-179, 39), "charge"), "Batt 4 charge"),
            (("battery", (-115, 39), "charge"), "Batt 5 charge"),
            (("relaycomponent", (-335, 56), "state_out"), "Backup state"),
            (("concatcomponent", (369, -71), "signal_out"), "Charge % text"),
        ),
        output_labels=(
            (("relaycomponent", (-368, 56), "set_state"), "Charge relay"),
            (("textdisplay", (864, 154), "set_text"), "Status text"),
            (("textdisplay", (928, 154), "set_text"), "Monitor text"),
        ),
    ),
    BoxSpec(
        code="E",
        name="Periscope cameras",
        summary="Switches bridge periscope control between upper and lower cameras by aim angle.",
        anchor=("sincomponent", (832, 216)),
        parts=(
            ("sincomponent", (832, 216)),
            ("greatercomponent", (816, 215)),
            ("greatercomponent", (849, 215)),
            ("memorycomponent", (816, 199)),
            ("memorycomponent", (848, 199)),
            ("relaycomponent", (865, 215)),
            ("relaycomponent", (800, 215)),
            ("orcomponent", (849, 232)),
            ("orcomponent", (816, 232)),
        ),
        input_labels=(
            (("periscope", (801, 168), "position_out"), "Periscope pos"),
        ),
        output_labels=(
            (("camera", (1254, -435), "control_in"), "Lower camera"),
            (("camera", (502, 327), "control_in"), "Upper camera"),
        ),
    ),
    BoxSpec(
        code="F",
        name="Docking hatch",
        summary="Sequences docking hatch and inner hatch opening/closing on nav toggle.",
        anchor=("andcomponent", (208, 424)),
        parts=(
            ("delaycomponent", (192, 424)),
            ("notcomponent", (208, 440)),
            ("delaycomponent", (193, 440)),
            ("andcomponent", (224, 440)),
            ("andcomponent", (208, 424)),
        ),
        input_labels=(
            (("navterminal", (912, 151), "toggle_docking"), "Toggle docking"),
            (("dockinghatch", (64, 481), "state_out"), "Dock state"),
        ),
        output_labels=(
            (("dockinghatch", (64, 481), "set_state"), "Dock set state"),
            (("hatch", (64, 449), "set_state"), "Hatch set state"),
        ),
    ),
)


@dataclass(frozen=True)
class _DirectedWire:
    """Directed signal wire extracted from the pre-box submarine."""

    wire_id: int
    wire_block: ItemBlock
    src_id: int
    src_pin: str
    dst_id: int
    dst_pin: str


@dataclass
class _BoxBuildPlan:
    """Resolved construction plan for one circuit box."""

    spec: BoxSpec
    box_id: int
    box_xy: tuple[int, int]
    box_center: tuple[float, float]
    part_blocks: list[ItemBlock]
    part_cb_id: dict[int, int]
    # Input pins: list of (pin_name, label, (src_id, src_pin), [(dst_id, dst_pin, wire_color)])
    input_pins: list[tuple[str, str, tuple[int, str], list[tuple[int, str, str]]]]
    # Output pins: list of (pin_name, label, [(src_id, src_pin, wire_color)], [outside_wire_id])
    output_pins: list[tuple[str, str, list[tuple[int, str, str]], list[int]]]
    # External wire IDs attached to each box ConnectionPanel pin
    panel_links: dict[str, list[int]]
    # Component-to-component internal wires: (src_id, src_pin, dst_id, dst_pin, prefab)
    internal_edges: list[tuple[int, str, int, str, str]]


def _parse_wire_nodes(wire_block: ItemBlock) -> list[tuple[float, float]]:
    """Parse a wire's `nodes` attribute into a list of `(x, y)` coordinates."""
    wire_elem = wire_block.elem.find("Wire")
    if wire_elem is None:
        return []
    raw = wire_elem.get("nodes") or ""
    if not raw:
        return []
    vals = [float(tok) for tok in raw.split(";") if tok]
    if len(vals) < 4 or len(vals) % 2 != 0:
        return []
    return [(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]


def _dist2(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Return squared Euclidean distance between two 2D points."""
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return dx * dx + dy * dy


def _update_single_end_nodes(
    wire_block: ItemBlock,
    moved_center: tuple[float, float],
    fixed_center: tuple[float, float],
    new_box_center: tuple[float, float],
) -> list[tuple[float, float]]:
    """Move only the endpoint of a wire's `nodes` closest to `moved_center`."""
    pts = _parse_wire_nodes(wire_block)
    if len(pts) < 2:
        return route_wire(new_box_center, fixed_center)
    start_matches_moved = (
        _dist2(pts[0], moved_center) + _dist2(pts[-1], fixed_center)
        <= _dist2(pts[-1], moved_center) + _dist2(pts[0], fixed_center)
    )
    updated = list(pts)
    bx = round(new_box_center[0], 1)
    by = round(new_box_center[1], 1)
    if start_matches_moved:
        updated[0] = (bx, by)
    else:
        updated[-1] = (bx, by)
    return updated


def _strip_holdable_attached(block_text: str) -> str:
    """Remove `Attached="True"` from `<Holdable ...>` on a moved component."""
    holdable_re = re.compile(r"<Holdable\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
    matches = list(holdable_re.finditer(block_text))
    if not matches:
        return block_text
    if len(matches) != 1:
        raise XmlEditError(f"Expected 1 <Holdable> tag, found {len(matches)}")
    m = matches[0]
    tag = m.group(0)
    new_tag = re.sub(r'\sAttached="[^"]*"', "", tag, count=1)
    return block_text[: m.start()] + new_tag + block_text[m.end() :]


def _rewrite_component_panel_links(
    block_text: str,
    pin_links: Mapping[str, Sequence[tuple[int, int]]],
    newline: str,
) -> str:
    """Replace all `<link>` children in a moved component's `<ConnectionPanel>`.

    Clears every previous link (loose or old internal) and writes exact
    `<link w="wid" i="idx" />` entries for internal backing wires.
    """
    cp_re = re.compile(r"(<ConnectionPanel\b[^>]*>)(.*?)(</ConnectionPanel>)", re.S)
    cp_matches = list(cp_re.finditer(block_text))
    if len(cp_matches) != 1:
        raise XmlEditError(f"Expected 1 <ConnectionPanel>, found {len(cp_matches)}")
    cp_m = cp_matches[0]
    cp_body = cp_m.group(2)

    pin_re = re.compile(
        r'^(?P<indent>[ \t]*)<(?P<tag>input|output)\s+name="(?P<name>[^"]+)"'
        r"(?:\s*/>|>(?P<body>.*?)</(?P=tag)>)",
        re.M | re.S,
    )

    def _replace_pin(m: re.Match[str]) -> str:
        indent = m.group("indent")
        tag = m.group("tag")
        name = m.group("name")
        entries = pin_links.get(name, ())
        if not entries:
            return f'{indent}<{tag} name="{name}" />'
        link_lines = [
            f'{indent}  <link w="{wid}" i="{conn_idx}" />'
            for wid, conn_idx in sorted(entries, key=lambda item: item[0])
        ]
        joined = newline.join(link_lines)
        return f'{indent}<{tag} name="{name}">{newline}{joined}{newline}{indent}</{tag}>'

    new_body = pin_re.sub(_replace_pin, cp_body)
    return block_text[: cp_m.start(2)] + new_body + block_text[cp_m.end(2) :]


def _make_contained_wire_block(
    template_text: str,
    *,
    new_id: int,
    box_xy: tuple[int, int],
) -> str:
    """Clone a wire block for placement inside a circuit box's WireContainer."""
    cloned = set_attr_in_tag(template_text, "Item", "ID", str(new_id))
    cloned = set_attr_in_tag(cloned, "Item", "rect", f"{box_xy[0]},{box_xy[1]},42,16")
    cloned = set_attr_in_tag(cloned, "Item", "HiddenInGame", "False")
    # Contained wires carry no world-space `nodes` attribute (as the game saves them).
    wire_re = re.compile(r"<Wire\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
    matches = list(wire_re.finditer(cloned))
    if len(matches) != 1:
        raise XmlEditError(f"Expected 1 <Wire> tag on wire template, found {len(matches)}")
    m = matches[0]
    new_wire_tag = re.sub(r'\snodes="[^"]*"', "", m.group(0))
    return cloned[: m.start()] + new_wire_tag + cloned[m.end() :]


def _compute_grid_layout(
    part_ids: Sequence[int],
    internal_edges: Sequence[tuple[int, str, int, str, str]],
) -> tuple[dict[int, tuple[int, int]], int, int, int]:
    """Compute a deterministic left-to-right signal-order grid layout inside a box.

    Args:
        part_ids: Ordered sequence of contained component item IDs.
        internal_edges: Internal component-to-component `(src, src_pin, dst, dst_pin, prefab)`.

    Returns:
        Tuple `(positions, min_x, max_x, max_y)` where `positions[item_id]` is
        a unique `(x, y)` integer grid point.
    """
    preds: dict[int, set[int]] = {pid: set() for pid in part_ids}
    succs: dict[int, set[int]] = {pid: set() for pid in part_ids}
    for src_id, _, dst_id, _, _ in internal_edges:
        if src_id != dst_id and src_id in preds and dst_id in preds:
            preds[dst_id].add(src_id)
            succs[src_id].add(dst_id)

    # Topological layering with cycle-breaking (pick lowest-in-degree unplaced node).
    order_index = {pid: idx for idx, pid in enumerate(part_ids)}
    remaining = set(part_ids)
    placed_col: dict[int, int] = {}

    while remaining:
        ready = sorted(
            (pid for pid in remaining if not (preds[pid] & remaining)),
            key=lambda pid: order_index[pid],
        )
        if not ready:
            # Break cycle cleanly by picking node with fewest unplaced predecessors.
            best = min(
                remaining,
                key=lambda pid: (len(preds[pid] & remaining), order_index[pid]),
            )
            ready = [best]
        for pid in ready:
            placed_preds = [p for p in preds[pid] if p in placed_col]
            col = (max(placed_col[p] for p in placed_preds) + 1) if placed_preds else 0
            placed_col[pid] = col
            remaining.remove(pid)

    # Pull pure-source nodes (e.g. constant MemoryComponents) close to their consumers.
    for pid in part_ids:
        if not preds[pid] and succs[pid]:
            min_succ = min(placed_col[s] for s in succs[pid])
            if min_succ > 1:
                placed_col[pid] = min_succ - 1

    columns: dict[int, list[int]] = collections.defaultdict(list)
    for pid in part_ids:
        columns[placed_col[pid]].append(pid)

    col_keys = sorted(columns)
    col_remap = {c: idx for idx, c in enumerate(col_keys)}
    num_cols = len(col_keys)
    x_offset = -((num_cols - 1) * GRID_DX) // 2

    positions: dict[int, tuple[int, int]] = {}
    max_y = 0
    for old_c in col_keys:
        c_idx = col_remap[old_c]
        x = x_offset + c_idx * GRID_DX
        col_nodes = columns[old_c]
        n_rows = len(col_nodes)
        y_top = ((n_rows - 1) * GRID_DY) // 2
        if y_top > max_y:
            max_y = y_top
        for r_idx, pid in enumerate(col_nodes):
            y = y_top - r_idx * GRID_DY
            positions[pid] = (x, y)

    min_x = x_offset
    max_x = x_offset + (num_cols - 1) * GRID_DX
    return positions, min_x, max_x, max_y


def _format_contained_attr(slot_stacks: Sequence[Sequence[int]], total_slots: int) -> str:
    """Format Barotrauma's `<ItemContainer contained="...">` attribute string."""
    if len(slot_stacks) > total_slots:
        raise XmlEditError(
            f"Container overflow: {len(slot_stacks)} slots used > {total_slots}"
        )
    parts: list[str] = []
    for i in range(total_slots):
        if i < len(slot_stacks) and slot_stacks[i]:
            parts.append(";".join(str(iid) for iid in slot_stacks[i]))
        else:
            parts.append("")
    return ",".join(parts)


def _render_circuitbox_block(
    plan: _BoxBuildPlan,
    comp_slots: Sequence[Sequence[int]],
    wire_slots: Sequence[Sequence[int]],
    cb_wires_xml: Sequence[tuple[int, str, str, str, str, str, str]],
    positions: Mapping[int, tuple[int, int]],
    min_x: int,
    max_x: int,
    max_y: int,
    newline: str,
) -> str:
    """Render one `<Item identifier="circuitbox">` block matching game-saved format."""
    bx, by = plan.box_xy
    lines: list[str] = []
    lines.append(
        f'  <Item name="" identifier="circuitbox" ID="{plan.box_id}" '
        f'markedfordeconstruction="false" rect="{bx},{by},{BOX_WIDTH},{BOX_HEIGHT}" '
        'NonInteractable="False" NonPlayerTeamInteractable="False" AllowSwapping="True" '
        'Rotation="0" ImpactTolerance="0" ImpactDamage="0" ImpactDamageProbability="1" '
        'Scale="0.5" SpriteColor="255,255,255,255" InventoryIconColor="255,255,255,255" '
        'ContainerColor="255,255,255,255" OffsetOnSelectedMultiplier="1" '
        'HasBeenInstantiatedOnce="True" InvulnerableToDamage="False" Tags="smallitem" '
        'DisplaySideBySideWhenLinked="False" DisallowedUpgrades="" SpriteDepth="0.84" '
        'HiddenInGame="False" conditionpercentage="100">'
    )
    lines.append(
        '    <Holdable Attached="True" DisallowAttachingOverTags="" '
        'DisallowAttachingOverSize="0,0" EquipRotationDegrees="90" '
        'EquipRotationDuration="0.15" SpriteDepthWhenDropped="0.55" '
        'MsgWhenDropped="ItemMsgPickupSelect" CanBeUnheld="True" PickingTime="5" '
        'CanBePicked="True" LockGuiFramePosition="False" GuiFrameOffset="0,0" '
        'AllowInGameEditing="True" Msg="ItemMsgDetachWrench">'
    )
    lines.append(
        '      <requireditem items="deattachtool,wrench" type="Equipped" '
        'characterinventoryslottype="None" optional="false" ignoreineditor="false" '
        'excludebroken="true" requireempty="false" excludefullcondition="false" '
        'targetslot="-1" allowvariants="true" rotation="0" setactive="false" '
        'excludedidentifiers="multitool" />'
    )
    lines.append("    </Holdable>")
    lines.append(
        '    <ConnectionPanel Locked="False" PickingTime="0" CanBePicked="False" '
        'LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" '
        'Msg="ItemMsgRewireScrewdriver">'
    )
    lines.append(
        '      <requireditem items="screwdriver" type="Equipped" '
        'characterinventoryslottype="None" optional="false" ignoreineditor="false" '
        'excludebroken="true" requireempty="false" excludefullcondition="false" '
        'targetslot="-1" allowvariants="true" rotation="0" setactive="false" />'
    )
    for tag, pin_name in _CIRCUITBOX_PANEL_PINS:
        wids = plan.panel_links.get(pin_name, [])
        if not wids:
            lines.append(f'      <{tag} name="{pin_name}" />')
        else:
            lines.append(f'      <{tag} name="{pin_name}">')
            for wid in sorted(wids):
                lines.append(f'        <link w="{wid}" />')
            lines.append(f"      </{tag}>")
    lines.append("    </ConnectionPanel>")

    comp_contained = _format_contained_attr(comp_slots, COMP_CONTAINER_SLOTS)
    wire_contained = _format_contained_attr(wire_slots, WIRE_CONTAINER_SLOTS)
    lines.append(
        '    <ItemContainer QuickUseMovesItemsInside="False" ContainableRestrictions="" '
        'AutoFill="True" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" '
        f'GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" contained="{comp_contained}" '
        'ExtraStackSize="0" />'
    )
    lines.append(
        '    <ItemContainer QuickUseMovesItemsInside="False" ContainableRestrictions="" '
        'AutoFill="True" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" '
        f'GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" contained="{wire_contained}" '
        'ExtraStackSize="0" />'
    )
    lines.append(
        '    <CircuitBox Locked="False" PickingTime="0" CanBePicked="False" '
        'LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" '
        'Msg="ItemMsgInteractSelect">'
    )
    lines.append(
        '      <requireditem items="idcard" type="Picked" characterinventoryslottype="None" '
        'optional="false" ignoreineditor="true" excludebroken="true" requireempty="false" '
        'excludefullcondition="false" targetslot="-1" allowvariants="true" rotation="0" '
        'setactive="false" msg="itemmsgunauthorizedaccess" />'
    )

    in_x = min_x - IO_MARGIN_X
    out_x = max_x + IO_MARGIN_X
    lines.append(f'      <InputNode pos="{in_x},0">')
    for pin_name, label, _, _ in plan.input_pins:
        lines.append(
            f'        <ConnectionLabelOverride name="{pin_name}" value="{xml_escape(label)}" />'
        )
    lines.append("      </InputNode>")
    lines.append(f'      <OutputNode pos="{out_x},0">')
    for pin_name, label, _, _ in plan.output_pins:
        lines.append(
            f'        <ConnectionLabelOverride name="{pin_name}" value="{xml_escape(label)}" />'
        )
    lines.append("      </OutputNode>")

    # Components MUST precede Wires in <CircuitBox> (CircuitBox.cs:170-193).
    for slot_idx, blk in enumerate(plan.part_blocks):
        cb_id = plan.part_cb_id[blk.item_id]
        cx, cy = positions[blk.item_id]
        lines.append(
            f'      <Component id="{cb_id}" position="{cx},{cy}" '
            f'backingitemid="{slot_idx},0" usedresource="fpgacircuit" />'
        )

    for cb_wid, backing_str, prefab, f_name, f_target, t_name, t_target in cb_wires_xml:
        lines.append(
            f'      <Wire id="{cb_wid}" backingitemid="{backing_str}" prefab="{prefab}">'
        )
        lines.append(f'        <From name="{f_name}" target="{f_target}" />')
        lines.append(f'        <To name="{t_name}" target="{t_target}" />')
        lines.append("      </Wire>")

    label_y = max_y + LABEL_OFFSET_Y
    lines.append(
        f'      <Label id="0" color="#7ED3E0" position="0,{label_y}" size="1600,220" '
        f'header="{xml_escape(plan.spec.name)}" body="{xml_escape(plan.spec.summary)}" />'
    )
    lines.append("    </CircuitBox>")
    lines.append("    <itemstats />")
    lines.append("  </Item>")
    return newline.join(lines)


def _lookup_label(
    label_table: Sequence[tuple[tuple[str, tuple[int, int], str], str]],
    by_id: Mapping[int, ItemBlock],
    item_id: int,
    pin_name: str,
) -> tuple[int, str]:
    """Resolve deterministic sort rank and human-readable label for a pin."""
    blk = by_id[item_id]
    key = (blk.identifier, blk.xy, pin_name)
    for rank, (match_key, label) in enumerate(label_table):
        if match_key == key:
            return (rank, label)
    return (len(label_table), f"{blk.identifier}.{pin_name}")


def fix(text: str) -> str:
    """Fold the 99 named loose logic components into six circuit boxes.

    Args:
        text: Submarine XML text after Fixes A-F.

    Returns:
        Updated XML text with all 99 components moved into six circuit boxes
        and identical flattened signal connectivity.

    Raises:
        XmlEditError: If any expected component is missing, already contained,
            already boxed, or exceeds box pin or container limits.
    """
    nl = detect_newline(text)
    blocks = iter_item_blocks(text)
    by_id: dict[int, ItemBlock] = {b.item_id: b for b in blocks}

    # Double-apply guard: reject if any circuit box already exists at a target anchor
    # or if any target part is already inside an ItemContainer.
    already_contained: set[int] = set()
    for blk in blocks:
        if blk.identifier == "circuitbox":
            for spec in BOX_SPECS:
                if blk.xy == spec.anchor[1]:
                    raise XmlEditError(
                        f"Circuit box {spec.name!r} already exists at {spec.anchor[1]}"
                    )
        for child in blk.elem.findall("ItemContainer"):
            raw_c = child.get("contained") or ""
            for tok in re.split(r"[,;]", raw_c):
                if tok.isdigit():
                    already_contained.add(int(tok))

    # Locate wire colour templates present in the submarine.
    wire_templates: dict[str, ItemBlock] = {}
    for blk in blocks:
        if blk.elem.find("Wire") is not None and blk.elem.find("DockingPort") is None:
            if blk.identifier not in wire_templates:
                wire_templates[blk.identifier] = blk
    if "bluewire" not in wire_templates:
        raise XmlEditError("No bluewire template found in submarine")

    # Resolve all 99 parts strictly by content (identifier + xy).
    item_to_box: dict[int, str] = {}
    resolved_parts: dict[str, list[ItemBlock]] = {}
    anchor_xy: dict[str, tuple[int, int]] = {}
    for spec in BOX_SPECS:
        anchor_blk = find_one(
            blocks,
            identifier=spec.anchor[0],
            xy=spec.anchor[1],
            label=f"Box {spec.code} anchor {spec.anchor[0]}@{spec.anchor[1]}",
        )
        anchor_xy[spec.code] = anchor_blk.xy
        parts_list: list[ItemBlock] = []
        for idf, xy in spec.parts:
            blk = find_one(
                blocks,
                identifier=idf,
                xy=xy,
                label=f"Box {spec.code} part {idf}@{xy}",
            )
            if blk.item_id in already_contained:
                raise XmlEditError(
                    f"Box {spec.code} part {idf}@{xy} (#{blk.item_id}) is already contained"
                )
            if blk.item_id in item_to_box:
                raise XmlEditError(
                    f"Part {idf}@{xy} (#{blk.item_id}) assigned to multiple boxes"
                )
            item_to_box[blk.item_id] = spec.code
            parts_list.append(blk)
        if len(parts_list) > COMP_CONTAINER_SLOTS:
            raise XmlEditError(
                f"Box {spec.code} has {len(parts_list)} parts > {COMP_CONTAINER_SLOTS}"
            )
        resolved_parts[spec.code] = parts_list

    # Extract all directed signal wires from the submarine.
    wires_by_id, wire_endpoints = build_wire_index(blocks)
    directed_wires: list[_DirectedWire] = []
    for wid in sorted(wire_endpoints):
        ends = wire_endpoints[wid]
        if len(ends) != 2 or wid not in wires_by_id:
            continue
        (blk_a, pin_a, kind_a), (blk_b, pin_b, kind_b) = ends
        if kind_a == "output" and kind_b == "input":
            src_blk, src_pin, dst_blk, dst_pin = blk_a, pin_a, blk_b, pin_b
        elif kind_b == "output" and kind_a == "input":
            src_blk, src_pin, dst_blk, dst_pin = blk_b, pin_b, blk_a, pin_a
        else:
            continue
        directed_wires.append(
            _DirectedWire(
                wire_id=wid,
                wire_block=wires_by_id[wid],
                src_id=src_blk.item_id,
                src_pin=src_pin,
                dst_id=dst_blk.item_id,
                dst_pin=dst_pin,
            )
        )

    alloc = IdAllocator(text)
    plans: dict[str, _BoxBuildPlan] = {}
    for spec in BOX_SPECS:
        bx, by = anchor_xy[spec.code]
        box_id = alloc.next_id()
        part_blocks = resolved_parts[spec.code]
        plans[spec.code] = _BoxBuildPlan(
            spec=spec,
            box_id=box_id,
            box_xy=(bx, by),
            box_center=(bx + BOX_WIDTH / 2.0, by - BOX_HEIGHT / 2.0),
            part_blocks=part_blocks,
            part_cb_id={blk.item_id: idx for idx, blk in enumerate(part_blocks)},
            input_pins=[],
            output_pins=[],
            panel_links=collections.defaultdict(list),
            internal_edges=[],
        )

    # Track loose wire edits and deletions, plus link removals on untouched loose items.
    wires_to_remove: set[int] = set()
    loose_pin_removals: dict[int, list[tuple[str, int]]] = collections.defaultdict(list)
    wire_node_updates: dict[int, list[tuple[float, float]]] = {}

    # Partition wires touching any boxed part.
    ext_in_groups: dict[tuple[str, int, str], list[_DirectedWire]] = collections.defaultdict(list)
    ext_out_loose: dict[tuple[str, int, str], list[_DirectedWire]] = collections.defaultdict(list)
    box_to_box: dict[tuple[str, str, int, str], list[_DirectedWire]] = collections.defaultdict(list)

    for dw in directed_wires:
        s_box = item_to_box.get(dw.src_id)
        d_box = item_to_box.get(dw.dst_id)
        if s_box is None and d_box is None:
            continue
        if s_box is not None and s_box == d_box:
            # Fully inside one box: remove loose wire, create internal backed wire.
            plans[s_box].internal_edges.append(
                (dw.src_id, dw.src_pin, dw.dst_id, dw.dst_pin, dw.wire_block.identifier)
            )
            wires_to_remove.add(dw.wire_id)
        elif s_box is None and d_box is not None:
            ext_in_groups[(d_box, dw.src_id, dw.src_pin)].append(dw)
        elif s_box is not None and d_box is None:
            ext_out_loose[(s_box, dw.src_id, dw.src_pin)].append(dw)
        else:
            assert s_box is not None and d_box is not None
            box_to_box[(s_box, d_box, dw.src_id, dw.src_pin)].append(dw)

    # Guard: verify no box-to-box source also drives a loose outside target.
    for s_box, _, src_id, src_pin in box_to_box:
        if (s_box, src_id, src_pin) in ext_out_loose:
            raise XmlEditError(
                f"Box {s_box} source #{src_id}.{src_pin} feeds both loose and boxed targets"
            )

    # Build each box's input pin list (both loose->box and box->box inputs).
    # First collect all input sources per box so pin numbering follows label_table order.
    raw_inputs_per_box: dict[str, list[tuple[tuple[int, str], list[_DirectedWire], str | None]]] = (
        collections.defaultdict(list)
    )
    for (d_box, src_id, src_pin), dws in sorted(ext_in_groups.items()):
        raw_inputs_per_box[d_box].append(((src_id, src_pin), dws, None))
    for (s_box, d_box, src_id, src_pin), dws in sorted(box_to_box.items()):
        raw_inputs_per_box[d_box].append(((src_id, src_pin), dws, s_box))

    # Map (s_box, d_box, src_id, src_pin) -> reused loose wire ID for box-to-box links.
    interbox_reused_wire: dict[tuple[str, str, int, str], int] = {}

    for spec in BOX_SPECS:
        plan = plans[spec.code]
        entries = raw_inputs_per_box.get(spec.code, [])
        ranked = sorted(
            entries,
            key=lambda item: (
                _lookup_label(spec.input_labels, by_id, item[0][0], item[0][1])[0],
                by_id[item[0][0]].identifier,
                by_id[item[0][0]].xy,
                item[0][1],
            ),
        )
        if len(ranked) > MAX_BOX_PINS:
            raise XmlEditError(
                f"Box {spec.code} needs {len(ranked)} input pins > {MAX_BOX_PINS}"
            )
        for idx, ((src_id, src_pin), dws, src_box_code) in enumerate(ranked):
            pin_name = f"signal_in{idx}"
            _, label = _lookup_label(spec.input_labels, by_id, src_id, src_pin)
            ordered_dws = sorted(dws, key=lambda w: w.wire_id)
            keep_dw = ordered_dws[0]
            drop_dws = ordered_dws[1:]

            plan.panel_links[pin_name].append(keep_dw.wire_id)
            if src_box_code is None:
                # Loose source -> Box input: move only the destination end's node.
                wire_node_updates[keep_dw.wire_id] = _update_single_end_nodes(
                    keep_dw.wire_block,
                    moved_center=by_id[keep_dw.dst_id].center,
                    fixed_center=by_id[src_id].center,
                    new_box_center=plan.box_center,
                )
                for dw in drop_dws:
                    wires_to_remove.add(dw.wire_id)
                    loose_pin_removals[src_id].append((src_pin, dw.wire_id))
            else:
                # Box -> Box: record reused wire; both ends route between boxes.
                interbox_reused_wire[(src_box_code, spec.code, src_id, src_pin)] = keep_dw.wire_id
                wire_node_updates[keep_dw.wire_id] = route_wire(
                    plans[src_box_code].box_center,
                    plan.box_center,
                )
                for dw in drop_dws:
                    wires_to_remove.add(dw.wire_id)

            inside_targets = [
                (dw.dst_id, dw.dst_pin, dw.wire_block.identifier) for dw in ordered_dws
            ]
            plan.input_pins.append((pin_name, label, (src_id, src_pin), inside_targets))

    # Build each box's output pin list (grouping inside sources with identical outside target sets).
    for spec in BOX_SPECS:
        plan = plans[spec.code]
        # Each output group: (rank, label, [(src_id, src_pin, prefab)], [outside_wire_ids])
        out_groups: list[
            tuple[int, str, list[tuple[int, str, str]], list[int]]
        ] = []

        # 1. Loose-target outputs grouped by exact outside target set.
        by_target_set: dict[
            tuple[tuple[int, str], ...], list[tuple[int, str, list[_DirectedWire]]]
        ] = collections.defaultdict(list)
        for (s_box, src_id, src_pin), dws in sorted(ext_out_loose.items()):
            if s_box != spec.code:
                continue
            target_set = tuple(sorted((dw.dst_id, dw.dst_pin) for dw in dws))
            by_target_set[target_set].append((src_id, src_pin, dws))

        for target_set, src_entries in sorted(by_target_set.items()):
            # Label lookup: match first outside target in spec.output_labels.
            best_rank = len(spec.output_labels)
            best_label = ""
            for tid, tpin in target_set:
                r, lbl = _lookup_label(spec.output_labels, by_id, tid, tpin)
                if r < best_rank:
                    best_rank, best_label = r, lbl
            if not best_label:
                tid0, tpin0 = target_set[0]
                _, best_label = _lookup_label(spec.output_labels, by_id, tid0, tpin0)

            # Reuse exactly one loose wire per outside target; remove redundant wires.
            by_target: dict[tuple[int, str], list[_DirectedWire]] = collections.defaultdict(list)
            inside_sources: list[tuple[int, str, str]] = []
            for src_id, src_pin, dws in sorted(src_entries, key=lambda e: (e[0], e[1])):
                ordered_dws = sorted(dws, key=lambda w: w.wire_id)
                inside_sources.append((src_id, src_pin, ordered_dws[0].wire_block.identifier))
                for dw in ordered_dws:
                    by_target[(dw.dst_id, dw.dst_pin)].append(dw)

            kept_wids: list[int] = []
            for (tid, tpin), tdws in sorted(by_target.items()):
                ordered = sorted(tdws, key=lambda w: w.wire_id)
                keep_dw = ordered[0]
                kept_wids.append(keep_dw.wire_id)
                wire_node_updates[keep_dw.wire_id] = _update_single_end_nodes(
                    keep_dw.wire_block,
                    moved_center=by_id[keep_dw.src_id].center,
                    fixed_center=by_id[tid].center,
                    new_box_center=plan.box_center,
                )
                for dw in ordered[1:]:
                    wires_to_remove.add(dw.wire_id)
                    loose_pin_removals[tid].append((tpin, dw.wire_id))

            if len(kept_wids) > MAX_OUTSIDE_WIRES_PER_PIN:
                raise XmlEditError(
                    f"Box {spec.code} output {best_label!r} needs {len(kept_wids)} wires > {MAX_OUTSIDE_WIRES_PER_PIN}"
                )
            out_groups.append((best_rank, best_label, inside_sources, kept_wids))

        # 2. Box-to-box outputs from this box.
        for (s_box, d_box, src_id, src_pin), dws in sorted(box_to_box.items()):
            if s_box != spec.code:
                continue
            rank, label = _lookup_label(spec.output_labels, by_id, src_id, src_pin)
            reused_wid = interbox_reused_wire[(s_box, d_box, src_id, src_pin)]
            prefab = sorted(dws, key=lambda w: w.wire_id)[0].wire_block.identifier
            out_groups.append((rank, label, [(src_id, src_pin, prefab)], [reused_wid]))

        out_groups.sort(key=lambda g: (g[0], g[1]))
        if len(out_groups) > MAX_BOX_PINS:
            raise XmlEditError(
                f"Box {spec.code} needs {len(out_groups)} output pins > {MAX_BOX_PINS}"
            )
        for idx, (_, label, inside_sources, kept_wids) in enumerate(out_groups):
            pin_name = f"signal_out{idx}"
            plan.output_pins.append((pin_name, label, inside_sources, kept_wids))
            plan.panel_links[pin_name].extend(kept_wids)

    # Create backing wire items, <CircuitBox> XML blocks, and component link maps.
    comp_internal_links: dict[int, dict[str, list[tuple[int, int]]]] = collections.defaultdict(
        lambda: collections.defaultdict(list)
    )
    new_blocks: list[str] = []

    for spec in BOX_SPECS:
        plan = plans[spec.code]
        part_ids = [b.item_id for b in plan.part_blocks]
        positions, min_x, max_x, max_y = _compute_grid_layout(part_ids, plan.internal_edges)

        # Verify no two components stack on one point.
        if len(set(positions.values())) != len(positions):
            raise XmlEditError(f"Box {spec.code} has stacked component coordinates")

        comp_slots: list[list[int]] = [[pid] for pid in part_ids]
        wire_slots: list[list[int]] = []
        wire_slot_prefabs: list[str] = []
        backing_wire_blocks: list[str] = []

        # Build <Wire> list inside <CircuitBox>: inputs, internal backed wires, outputs.
        cb_wires_xml: list[tuple[int, str, str, str, str, str, str]] = []
        next_cb_wid = 0

        for pin_name, _, _, inside_targets in plan.input_pins:
            for dst_id, dst_pin, prefab in inside_targets:
                cb_wires_xml.append(
                    (
                        next_cb_wid,
                        "",
                        prefab,
                        pin_name,
                        "",
                        dst_pin,
                        str(plan.part_cb_id[dst_id]),
                    )
                )
                next_cb_wid += 1

        max_wire_cap = WIRE_CONTAINER_SLOTS * WIRE_CONTAINER_STACK
        if len(plan.internal_edges) > max_wire_cap:
            raise XmlEditError(
                f"Box {spec.code} needs {len(plan.internal_edges)} backing wires > {max_wire_cap}"
            )

        for src_id, src_pin, dst_id, dst_pin, prefab in plan.internal_edges:
            backing_id = alloc.next_id()
            tpl = wire_templates.get(prefab, wire_templates["bluewire"])
            actual_prefab = tpl.identifier
            backing_wire_blocks.append(
                _make_contained_wire_block(tpl.text, new_id=backing_id, box_xy=plan.box_xy)
            )
            # Inventory.cs:60: a container slot can only stack items with matching identifier.
            target_slot: int | None = None
            for s_idx, s_prefab in enumerate(wire_slot_prefabs):
                if s_prefab == actual_prefab and len(wire_slots[s_idx]) < WIRE_CONTAINER_STACK:
                    target_slot = s_idx
                    break
            if target_slot is None:
                target_slot = len(wire_slots)
                if target_slot >= WIRE_CONTAINER_SLOTS:
                    raise XmlEditError(
                        f"Box {spec.code} exceeded {WIRE_CONTAINER_SLOTS} wire container slots"
                    )
                wire_slots.append([])
                wire_slot_prefabs.append(actual_prefab)
            slot_idx = target_slot
            item_idx = len(wire_slots[slot_idx])
            wire_slots[slot_idx].append(backing_id)

            comp_internal_links[src_id][src_pin].append((backing_id, 0))
            comp_internal_links[dst_id][dst_pin].append((backing_id, 1))

            cb_wires_xml.append(
                (
                    next_cb_wid,
                    f"{slot_idx},{item_idx}",
                    actual_prefab,
                    src_pin,
                    str(plan.part_cb_id[src_id]),
                    dst_pin,
                    str(plan.part_cb_id[dst_id]),
                )
            )
            next_cb_wid += 1

        for pin_name, _, inside_sources, _ in plan.output_pins:
            for src_id, src_pin, prefab in inside_sources:
                cb_wires_xml.append(
                    (
                        next_cb_wid,
                        "",
                        prefab,
                        src_pin,
                        str(plan.part_cb_id[src_id]),
                        pin_name,
                        "",
                    )
                )
                next_cb_wid += 1

        # Insert the CircuitBox block followed by its backing wire items (as the game saves them).
        new_blocks.append(
            _render_circuitbox_block(
                plan=plan,
                comp_slots=comp_slots,
                wire_slots=wire_slots,
                cb_wires_xml=cb_wires_xml,
                positions=positions,
                min_x=min_x,
                max_x=max_x,
                max_y=max_y,
                newline=nl,
            )
        )
        new_blocks.extend(backing_wire_blocks)

    # Assemble all span replacements on the existing XML text.
    replacements: list[tuple[int, int, str]] = []

    # 1. Update moved components (strip Holdable.Attached, rewrite ConnectionPanel links).
    for item_id in sorted(item_to_box):
        blk = by_id[item_id]
        updated = _strip_holdable_attached(blk.text)
        updated = _rewrite_component_panel_links(
            updated,
            comp_internal_links.get(item_id, {}),
            nl,
        )
        replacements.append((blk.start, blk.end, updated))

    # 2. Remove redundant loose wire links from untouched outside items.
    for item_id, removals in sorted(loose_pin_removals.items()):
        if item_id in item_to_box:
            continue
        blk = by_id[item_id]
        updated = blk.text
        for pin_name, wid in removals:
            updated = remove_pin_link(updated, pin_name, wid)
        replacements.append((blk.start, blk.end, updated))

    # 3. Update reused loose wires' `nodes`.
    for wid, new_nodes in sorted(wire_node_updates.items()):
        if wid in wires_to_remove:
            continue
        wblk = wires_by_id[wid]
        replacements.append((wblk.start, wblk.end, set_wire_nodes(wblk.text, new_nodes)))

    # 4. Delete removed loose wires.
    for wid in sorted(wires_to_remove):
        replacements.append(remove_block_span(text, wires_by_id[wid]))

    patched = apply_replacements(text, replacements)
    return insert_items_before_closing(patched, new_blocks)
