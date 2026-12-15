"""Scripted text-level wiring and configuration fixes for The Plague Rat."""

from __future__ import annotations

from tools.fixes import (
    backup_battery,
    bat_indicator,
    circuit_boxes,
    gun_power,
    pipe_valves,
    shore_power,
    tidy,
    wire_routes,
)

ALL_FIXES = (
    ("shore_power", shore_power.fix),
    ("backup_battery", backup_battery.fix),
    ("gun_power", gun_power.fix),
    ("tidy", tidy.fix),
    ("pipe_valves", pipe_valves.fix),
    ("bat_indicator", bat_indicator.fix),
    ("circuit_boxes", circuit_boxes.fix),
    ("wire_routes", wire_routes.fix),
)

__all__ = [
    "ALL_FIXES",
    "backup_battery",
    "bat_indicator",
    "circuit_boxes",
    "gun_power",
    "pipe_valves",
    "shore_power",
    "tidy",
    "wire_routes",
]
