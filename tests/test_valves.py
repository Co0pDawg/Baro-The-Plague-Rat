"""Saved state of the pipe valves, weak points and ballast pumps in the built sub."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import subfile

BUILT_SUB = REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"


class TestValveSavedState(unittest.TestCase):
    """A valve saved closed disables its ballast pump at round start; a damaged weak point leaks."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.root = ET.fromstring(subfile.read_sub(BUILT_SUB))
        cls.by_id = {item.get("ID"): item for item in cls.root.iter("Item")}

    def _items(self, identifier: str) -> list[ET.Element]:
        return [item for item in self.root.iter("Item") if item.get("identifier") == identifier]

    def test_valves_are_saved_open(self) -> None:
        valves = self._items("valve")
        self.assertEqual(len(valves), 2)
        for valve in valves:
            controller = valve.find("Controller")
            self.assertIsNotNone(controller)
            self.assertEqual(controller.get("State"), "True", f"valve #{valve.get('ID')} saved closed")

    def test_weak_points_are_saved_intact_and_off(self) -> None:
        points = self._items("pipeweakpoint2_water")
        self.assertEqual(len(points), 2)
        for point in points:
            self.assertEqual(point.get("conditionpercentage", "100"), "100")
            self.assertIsNone(point.get("condition"))
            self.assertEqual(point.find("Pump").get("IsOn"), "False")

    def test_linked_ballast_pumps_are_saved_enabled(self) -> None:
        for valve in self._items("valve"):
            pumps = [
                self.by_id[ref]
                for ref in (valve.get("linked") or "").split(",")
                if ref in self.by_id and self.by_id[ref].get("identifier") == "pump"
            ]
            self.assertEqual(len(pumps), 1)
            self.assertIsNone(pumps[0].find("Pump").get("Disabled"))
            self.assertNotEqual(pumps[0].get("conditionpercentage", "100"), "0")


if __name__ == "__main__":
    unittest.main()
