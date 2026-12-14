"""Fix F: the bridge BAT button becomes an indicator only.

With the backup batteries switched by the reactor and shore-power logic, the
bridge button that toggled the battery relay is overridden in every state. The
button and its wire are removed; the LED on top of it (set from the relay's
`state_out`) and the BAT ON/OFF text display stay as the indicator.
"""

from __future__ import annotations

from tools.xmltext import (
    XmlEditError,
    apply_replacements,
    build_wire_index,
    find_one,
    iter_item_blocks,
    remove_block_span,
    remove_pin_link,
)

BUTTON_XY = (913, 129)
LED_XY = (916, 129)
RELAY_XY = (-335, 56)


def fix(text: str) -> str:
    """Remove the bridge BAT button and its wire to the battery relay's `toggle`.

    Args:
        text: Submarine XML text.

    Returns:
        Updated submarine XML text.

    Raises:
        XmlEditError: If the button, its single wire, the relay or the LED is
            not found as expected (including when the fix was already applied).
    """
    blocks = iter_item_blocks(text)
    wires_by_id, wire_endpoints = build_wire_index(blocks)

    button = find_one(blocks, identifier="button", xy=BUTTON_XY, label="bridge BAT button")
    relay = find_one(blocks, identifier="relaycomponent", xy=RELAY_XY, label="battery relay")
    led = find_one(blocks, identifier="lightleds01", xy=LED_XY, label="BAT indicator LED")

    button_wires = [
        (wid, ends) for wid, ends in wire_endpoints.items()
        if any(end[0].item_id == button.item_id for end in ends)
    ]
    if len(button_wires) != 1:
        raise XmlEditError(f"Expected 1 wire on the BAT button, found {len(button_wires)}")
    wire_id, ends = button_wires[0]
    pins = sorted((end[0].item_id, end[1]) for end in ends)
    expected = sorted([(button.item_id, "signal_out"), (relay.item_id, "toggle")])
    if pins != expected:
        raise XmlEditError(f"BAT button wire joins {pins}, expected {expected}")

    led_fed_by_relay = any(
        {(end[0].item_id, end[1]) for end in ends}
        == {(relay.item_id, "state_out"), (led.item_id, "set_state")}
        for ends in wire_endpoints.values()
    )
    if not led_fed_by_relay:
        raise XmlEditError("BAT indicator LED is not wired to the battery relay's state_out")

    replacements = [
        (relay.start, relay.end, remove_pin_link(relay.text, "toggle", wire_id)),
        remove_block_span(text, wires_by_id[wire_id]),
        remove_block_span(text, button),
    ]
    return apply_replacements(text, replacements)
