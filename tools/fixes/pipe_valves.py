"""Fix E: add pipe valves and pipe weak points for the two ballast pumps."""

from __future__ import annotations

import re

from tools.xmltext import (
    IdAllocator,
    ItemBlock,
    XmlEditError,
    apply_replacements,
    clone_item_block,
    detect_newline,
    find_one,
    insert_items_before_closing,
    iter_item_blocks,
    set_attr_in_tag,
)

VALVE_CLEARANCE_PX = 4

# Positions decided by the user: (side_label, pump_xy, valve_rect, weakpoint_rect).
BALLAST_VALVE_SPECS: tuple[tuple[str, tuple[int, int], str, str], ...] = (
    ("right", (1169, -249), "1056,-72,64,32", "720,40,24,32"),
    ("left", (-623, -249), "-688,-72,64,32", "-480,40,24,32"),
)

# Exact `<Item>` XML templates cloned from vanilla `Content/Items/Assemblies/WeakPipeHorizontal.xml`.
_WEAKPOINT_TEMPLATE_LF = """\
  <Item name="" identifier="pipeweakpoint2_water" ID="12" markedfordeconstruction="false" rect="27,24,24,32" linked="15" NonInteractable="False" NonPlayerTeamInteractable="False" AllowSwapping="True" Rotation="0" ImpactTolerance="6.5" ImpactDamage="2" ImpactDamageProbability="0.2" Scale="0.5" SpriteColor="255,255,255,255" InventoryIconColor="255,255,255,255" ContainerColor="255,255,255,255" InvulnerableToDamage="False" Tags="weakpoint,pipeweakpoint" DisplaySideBySideWhenLinked="False" DisallowedUpgrades="" SpriteDepth="0.81" HiddenInGame="False" conditionpercentage="100">
    <Pump FlowPercentage="100" MaxFlow="500" IsOn="False" MinVoltage="0" PowerConsumption="0" Voltage="1" VulnerableToEMP="False" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" />
    <TriggerComponent Force="0" DirectionalForce="-200,0" RelativeDirectionalForce="True" VerticalForce="True" HorizontalForce="True" DistanceBasedForce="False" ForceFluctuation="True" ForceFluctuationStrength="0.75" ForceFluctuationInterval="1" Radius="75" Width="0" Height="0" BodyOffset="0,0" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" />
    <TriggerComponent Force="0" DirectionalForce="-180,0" RelativeDirectionalForce="True" VerticalForce="False" HorizontalForce="True" DistanceBasedForce="True" ForceFluctuation="False" Radius="0" Width="0" Height="0" BodyOffset="0,0" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" />
    <TriggerComponent Force="0" DirectionalForce="-450,0" RelativeDirectionalForce="True" VerticalForce="True" HorizontalForce="True" DistanceBasedForce="False" ForceFluctuation="True" ForceFluctuationStrength="0.2" ForceFluctuationInterval="1" Radius="75" Width="0" Height="0" BodyOffset="0,0" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" />
    <TriggerComponent Force="0" DirectionalForce="-250,0" RelativeDirectionalForce="True" VerticalForce="False" HorizontalForce="True" DistanceBasedForce="True" ForceFluctuation="False" Radius="0" Width="0" Height="0" BodyOffset="0,0" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="" />
    <Repairable DeteriorationSpeed="0" MinDeteriorationDelay="0" MaxDeteriorationDelay="0" MinDeteriorationCondition="50" RepairThreshold="30" MaxStressDeteriorationMultiplier="1" StressDeteriorationThreshold="0.5" StressDeteriorationIncreaseSpeed="0.1" StressDeteriorationDecreaseSpeed="0.1" FixDurationLowSkill="25" FixDurationHighSkill="5" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="ItemMsgRepairWrench">
      <requireditem items="wrench" type="Equipped" characterinventoryslottype="None" optional="false" ignoreineditor="false" excludebroken="true" requireempty="false" excludefullcondition="false" targetslot="-1" allowvariants="true" rotation="0" setactive="false" />
    </Repairable>
  </Item>"""

_VALVE_TEMPLATE_LF = """\
  <Item name="" identifier="valve" ID="15" markedfordeconstruction="false" rect="-88,25,64,32" linked="12" NonInteractable="False" NonPlayerTeamInteractable="False" AllowSwapping="True" Rotation="0" ImpactTolerance="0" ImpactDamage="0" ImpactDamageProbability="1" Scale="0.5" SpriteColor="255,255,255,255" InventoryIconColor="255,255,255,255" ContainerColor="255,255,255,255" HasBeenInstantiatedOnce="True" InvulnerableToDamage="False" Tags="valve,light" DisplaySideBySideWhenLinked="False" DisallowedUpgrades="" SpriteDepth="0.81" HiddenInGame="False" conditionpercentage="100">
    <LightComponent Range="10" CastShadows="False" DrawBehindSubs="False" IsOn="True" Flicker="0" FlickerSpeed="1" PulseFrequency="0.5" PulseAmount="0.2" BlinkFrequency="0" LightColor="0,255,0,200" IsActive="True" MinVoltage="0" PowerConsumption="0" Voltage="1" VulnerableToEMP="True" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="False" Msg="" />
    <LightComponent Range="10" CastShadows="False" DrawBehindSubs="False" IsOn="False" Flicker="0" FlickerSpeed="1" PulseFrequency="0" PulseAmount="0" BlinkFrequency="1" LightColor="255,0,0,200" MinVoltage="0" PowerConsumption="0" Voltage="1" VulnerableToEMP="True" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="False" Msg="" />
    <Controller IsToggle="True" Output="1" FalseOutput="0" State="True" PickingTime="0" CanBePicked="True" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="ItemMsgPressSelect">
      <requireditem items="" type="Picked" characterinventoryslottype="None" optional="false" ignoreineditor="false" excludebroken="true" requireempty="false" excludefullcondition="false" targetslot="-1" allowvariants="true" rotation="0" setactive="false" msg="ItemMsgUnauthorizedAccess" />
    </Controller>
    <ConnectionPanel Locked="False" PickingTime="0" CanBePicked="False" LockGuiFramePosition="False" GuiFrameOffset="0,0" AllowInGameEditing="True" Msg="ItemMsgRewireScrewdriver">
      <requireditem items="screwdriver" type="Equipped" characterinventoryslottype="None" optional="false" ignoreineditor="false" excludebroken="true" requireempty="false" excludefullcondition="false" targetslot="-1" allowvariants="true" rotation="0" setactive="false" />
      <output name="signal_out" />
    </ConnectionPanel>
  </Item>"""

_ITEM_OPEN_TAG_RE = re.compile(r'<Item\b(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')
_RECT_ATTR_RE = re.compile(r'(\srect="[^"]*")')
_LINKED_ATTR_RE = re.compile(r'\slinked="([^"]*)"')


def _parse_rect(rect_str: str) -> tuple[int, int, int, int]:
    """Parse `"x,y,w,h"` into integer bounds."""
    parts = [int(float(v)) for v in rect_str.split(",")]
    if len(parts) != 4:
        raise XmlEditError(f"Malformed rect string {rect_str!r}")
    return (parts[0], parts[1], parts[2], parts[3])


def _rects_overlap(
    rect_a: tuple[int, int, int, int],
    rect_b: tuple[int, int, int, int],
    margin: int = 0,
) -> bool:
    """Return True if two Barotrauma rects `(x, top_y, w, h)` overlap within `margin` px."""
    ax, ay, aw, ah = rect_a
    bx, by, bw, bh = rect_b
    return not (
        ax + aw + margin <= bx
        or bx + bw + margin <= ax
        or ay + margin <= by - bh
        or by + margin <= ay - ah
    )


def _contained_ids(blocks: list[ItemBlock]) -> set[int]:
    """Collect item IDs stored inside any item container."""
    contained: set[int] = set()
    for block in blocks:
        for child in block.elem:
            raw = child.get("contained")
            if not raw:
                continue
            for ref in re.split("[,;]", raw):
                if ref:
                    contained.add(int(ref))
    return contained


def _is_wire_block(block: ItemBlock) -> bool:
    """Return True if an item block is a wire (not a docking port)."""
    return block.elem.find("Wire") is not None and block.elem.find("DockingPort") is None


def _append_item_linked(block_text: str, target_id: int) -> str:
    """Append `target_id` to an `<Item>`'s `linked` attribute, adding it after `rect` if absent.

    Matches vanilla Orca pump XML attribute placement (`rect="..." linked="..."`).

    Args:
        block_text: Raw `<Item>` XML block text.
        target_id: Entity ID to add to the item's `linked` attribute.

    Returns:
        Updated `<Item>` XML block text.

    Raises:
        XmlEditError: If the `<Item>` tag or `rect` attribute cannot be matched, or
            `target_id` is already present in `linked`.
    """
    open_match = _ITEM_OPEN_TAG_RE.search(block_text)
    if open_match is None:
        raise XmlEditError("Opening <Item> tag not found when adding linked attribute")
    open_tag = open_match.group(0)
    linked_match = _LINKED_ATTR_RE.search(open_tag)
    if linked_match is not None:
        existing = [ref for ref in linked_match.group(1).split(",") if ref]
        if str(target_id) in existing:
            raise XmlEditError(f"Item already links entity {target_id}")
        new_linked = ",".join([*existing, str(target_id)])
        return set_attr_in_tag(block_text, "Item", "linked", new_linked)

    rect_matches = list(_RECT_ATTR_RE.finditer(open_tag))
    if len(rect_matches) != 1:
        raise XmlEditError(
            f"Expected 1 rect attribute on <Item> when inserting linked, found {len(rect_matches)}"
        )
    insert_at = open_match.start() + rect_matches[0].end()
    return block_text[:insert_at] + f' linked="{target_id}"' + block_text[insert_at:]


def fix(text: str) -> str:
    """Apply Fix E (ballast pipe valves and weak points) to submarine XML text.

    Args:
        text: Submarine XML text.

    Returns:
        Updated submarine XML text with two valves, two pipe weak points, and
        bidirectional `linked` attributes between valves, weak points, and ballast pumps.

    Raises:
        XmlEditError: If a ballast pump is missing, Fix E is already applied, or
            either valve violates the 4 px non-wire non-contained item clearance rule.
    """
    nl = detect_newline(text)
    blocks = iter_item_blocks(text)

    # Guard against double-application at target coordinates or existing valve/weakpoint items.
    for _, _, valve_rect_str, wp_rect_str in BALLAST_VALVE_SPECS:
        vx, vy, _, _ = _parse_rect(valve_rect_str)
        wx, wy, _, _ = _parse_rect(wp_rect_str)
        for block in blocks:
            if block.identifier == "valve" and block.xy == (vx, vy):
                raise XmlEditError(f"Fix E already applied: valve present at {(vx, vy)}")
            if block.identifier == "pipeweakpoint2_water" and block.xy == (wx, wy):
                raise XmlEditError(
                    f"Fix E already applied: pipeweakpoint2_water present at {(wx, wy)}"
                )

    contained = _contained_ids(blocks)
    obstacles = [
        block
        for block in blocks
        if block.item_id not in contained and not _is_wire_block(block)
    ]

    for side, _, valve_rect_str, _ in BALLAST_VALVE_SPECS:
        v_rect = _parse_rect(valve_rect_str)
        for obs in obstacles:
            if _rects_overlap(v_rect, obs.rect, margin=VALVE_CLEARANCE_PX):
                raise XmlEditError(
                    f"{side} valve at {valve_rect_str} violates {VALVE_CLEARANCE_PX} px "
                    f"clearance against {obs.identifier}#{obs.item_id}@{obs.elem.get('rect')}"
                )

    valve_tpl = _VALVE_TEMPLATE_LF.replace("\n", nl)
    wp_tpl = _WEAKPOINT_TEMPLATE_LF.replace("\n", nl)

    alloc = IdAllocator(text)
    replacements: list[tuple[int, int, str]] = []
    new_blocks: list[str] = []

    for side, pump_xy, valve_rect_str, wp_rect_str in BALLAST_VALVE_SPECS:
        pump = find_one(
            blocks,
            identifier="pump",
            xy=pump_xy,
            label=f"{side} ballast pump",
        )
        valve_id = alloc.next_id()
        wp_id = alloc.next_id()

        # Links both ways: valve -> "<wp>,<pump>", weak point -> "<valve>", pump -> "<valve>".
        blk_valve = clone_item_block(
            valve_tpl,
            new_id=valve_id,
            new_rect=valve_rect_str,
            item_attrs={
                "linked": f"{wp_id},{pump.item_id}",
                "Rotation": "0",
            },
        )
        blk_wp = clone_item_block(
            wp_tpl,
            new_id=wp_id,
            new_rect=wp_rect_str,
            item_attrs={
                "linked": str(valve_id),
                "Rotation": "0",
            },
        )
        pump_new = _append_item_linked(pump.text, valve_id)
        replacements.append((pump.start, pump.end, pump_new))
        new_blocks.extend((blk_valve, blk_wp))

    updated = apply_replacements(text, replacements)
    return insert_items_before_closing(updated, new_blocks)
