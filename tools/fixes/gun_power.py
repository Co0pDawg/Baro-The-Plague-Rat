"""Fix C: set gun supercapacitor recharge speeds and raise power relay limits."""

from __future__ import annotations

from tools.xmltext import (
    apply_replacements,
    find_items,
    find_one,
    iter_item_blocks,
    set_attr_in_tag,
)


def fix(text: str) -> str:
    """Apply Fix C (gun supercapacitor recharge and relay MaxPower limits).

    Args:
        text: Submarine XML text.

    Returns:
        Updated submarine XML text.

    Raises:
        XmlEditError: If expected items are missing, ambiguous, or already modified.
    """
    blocks = iter_item_blocks(text)

    supercaps = find_items(
        blocks,
        identifier="supercapacitor",
        expected=3,
        label="supercapacitors",
    )
    gun_relay = find_one(
        blocks,
        identifier="relaycomponent",
        xy=(-168, 167),
        label="supercapacitor relay",
    )
    machine_relay = find_one(
        blocks,
        identifier="relaycomponent",
        xy=(-239, 167),
        label="machine relay",
    )

    replacements: list[tuple[int, int, str]] = []
    for cap in supercaps:
        updated_cap = set_attr_in_tag(
            cap.text,
            "PowerContainer",
            "RechargeSpeed",
            "1000",
            expected_old="0",
        )
        replacements.append((cap.start, cap.end, updated_cap))

    updated_gun_relay = set_attr_in_tag(
        gun_relay.text,
        "RelayComponent",
        "MaxPower",
        "3000",
        expected_old="1000",
    )
    replacements.append((gun_relay.start, gun_relay.end, updated_gun_relay))

    updated_machine_relay = set_attr_in_tag(
        machine_relay.text,
        "RelayComponent",
        "MaxPower",
        "2600",
        expected_old="2000",
    )
    replacements.append((machine_relay.start, machine_relay.end, updated_machine_relay))

    return apply_replacements(text, replacements)
