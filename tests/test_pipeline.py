"""Unit tests for subfile I/O, idempotency guards, checker, and packaging."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build
from tools import check
from tools import circuitbox
from tools import subfile
from tools.fixes import ALL_FIXES
from tools.xmltext import XmlEditError, find_one, iter_item_blocks

BUILT_SUB = REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"
FILELIST_XML = REPO_ROOT / "The Plague Rat - H&H Updated" / "filelist.xml"


class TestPipeline(unittest.TestCase):
    """Verify `.sub` round-trip, double-apply guards, checker, and package metadata."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load baseline and built submarine XML once from the repo."""
        cls.base_xml = subfile.read_sub_bytes(
            subfile.git_show_bytes(build.BASE_REV, build.BASE_SUB_REL, REPO_ROOT)
        )
        cls.built_xml = subfile.read_sub(BUILT_SUB)
        cls.prefabs = check.load_prefabs()

    def test_round_trip_and_determinism(self) -> None:
        """Reading and rewriting the built `.sub` preserves XML and produces identical gzip bytes."""
        self.assertTrue(subfile.round_trip_check(BUILT_SUB))
        first = subfile.encode_sub_bytes(self.built_xml)
        second = subfile.encode_sub_bytes(self.built_xml)
        self.assertEqual(first, second)
        self.assertEqual(BUILT_SUB.read_bytes(), first)

    def test_bom_preserved(self) -> None:
        """`read_sub` and `write_sub` preserve a leading UTF-8 BOM when present."""
        sample = "\ufeff<Submarine name=\"Test\"></Submarine>"
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "bom.sub"
            subfile.write_sub(path, sample)
            reloaded = subfile.read_sub(path)
        self.assertEqual(reloaded, sample)

    def test_double_apply_rejected(self) -> None:
        """Running any fix a second time on already-fixed text raises `XmlEditError`."""
        text = self.base_xml
        for name, fix_fn in ALL_FIXES:
            applied = fix_fn(text)
            with self.subTest(fix=name):
                with self.assertRaises(XmlEditError):
                    fix_fn(applied)
            text = applied

    def test_check_passes_on_built_sub(self) -> None:
        """`check.check_xml` reports zero failures on the built submarine."""
        failures, stats = check.check_xml(self.built_xml, prefabs=self.prefabs)
        self.assertEqual(failures, [])
        self.assertEqual(stats["spare_wires"], 16)

    def test_check_catches_integrity_and_rule_defects(self) -> None:
        """`check.check_xml` catches bad links, duplicate IDs, and over-wired pins."""
        # Inject a broken linked reference on the vent at -255,-200.
        bad_linked = self.built_xml.replace('rect="-255,-200,71,71" linked="2"', 'rect="-255,-200,71,71" linked="99999"', 1)
        self.assertNotEqual(bad_linked, self.built_xml)
        failures, _ = check.check_xml(bad_linked, prefabs=self.prefabs)
        self.assertTrue(any("bad linked ref 99999" in f for f in failures), failures)

        # Inject a second wire on reactor1 power_out (maxwires=1).
        over_pin = self.built_xml.replace(
            '<output name="power_out">\r\n        <link w="138" />',
            '<output name="power_out">\r\n        <link w="138" />\r\n        <link w="138" />',
            1,
        )
        self.assertNotEqual(over_pin, self.built_xml)
        failures_pin, _ = check.check_xml(over_pin, prefabs=self.prefabs)
        self.assertTrue(any("maxwires 1" in f for f in failures_pin), failures_pin)

    def test_check_valve_and_weakpoint_rules(self) -> None:
        """`check.check_xml` enforces two-way valve<->pump and valve<->weakpoint links."""
        valid = (
            '<Submarine name="Test">'
            '<Item identifier="pump" ID="1" rect="0,0,200,96" linked="2"><Pump /></Item>'
            '<Item identifier="valve" ID="2" rect="0,100,64,32" linked="3,1" />'
            '<Item identifier="pipeweakpoint2_water" ID="3" rect="100,100,24,32" linked="2"><Pump /></Item>'
            '</Submarine>'
        )
        failures_ok, _ = check.check_xml(valid, prefabs=self.prefabs)
        self.assertEqual(failures_ok, [])

        no_pump = valid.replace('linked="3,1"', 'linked="3"')
        failures_no_pump, _ = check.check_xml(no_pump, prefabs=self.prefabs)
        self.assertTrue(any("does not link to any pump" in f for f in failures_no_pump), failures_no_pump)
        self.assertTrue(any("pump #1 links to valve #2" in f for f in failures_no_pump), failures_no_pump)

        no_pump_back = valid.replace('rect="0,0,200,96" linked="2"', 'rect="0,0,200,96"')
        failures_no_pump_back, _ = check.check_xml(no_pump_back, prefabs=self.prefabs)
        self.assertTrue(
            any("valve #2 links to pump #1, but pump #1 does not link back" in f for f in failures_no_pump_back),
            failures_no_pump_back,
        )

        one_way = valid.replace('rect="100,100,24,32" linked="2"', 'rect="100,100,24,32" linked=""')
        failures_one_way, _ = check.check_xml(one_way, prefabs=self.prefabs)
        self.assertTrue(any("does not link back" in f for f in failures_one_way), failures_one_way)
        self.assertTrue(any("must link to exactly 1 valve" in f for f in failures_one_way), failures_one_way)

        missing_back = valid.replace('linked="3,1"', 'linked="1"')
        failures_missing_back, _ = check.check_xml(missing_back, prefabs=self.prefabs)
        self.assertTrue(any("does not link back" in f for f in failures_missing_back), failures_missing_back)

    def test_fix_b_pin_counts(self) -> None:
        """Built sub satisfies exact Fix B flattened fan-out/in counts: NOT 896,167=5, A=3, relay=4."""
        blocks = iter_item_blocks(self.built_xml)
        flat = circuitbox.flatten_xml(self.built_xml)

        not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167))
        shore_and = find_one(blocks, identifier="andcomponent", xy=(288, 487))
        backup_relay = find_one(blocks, identifier="relaycomponent", xy=(-335, 56))

        ns_targets = [
            (dst_id, dst_pin)
            for src_id, src_pin, dst_id, dst_pin in flat.signal_edges
            if src_id == not_stealth.item_id and src_pin == "signal_out"
        ]
        a_targets = [
            (dst_id, dst_pin)
            for src_id, src_pin, dst_id, dst_pin in flat.signal_edges
            if src_id == shore_and.item_id and src_pin == "signal_out"
        ]
        relay_sources = [
            (src_id, src_pin)
            for src_id, src_pin, dst_id, dst_pin in flat.signal_edges
            if dst_id == backup_relay.item_id and dst_pin == "set_state"
        ]
        self.assertEqual(len(ns_targets), 5)
        self.assertEqual(len(a_targets), 3)
        self.assertEqual(len(relay_sources), 4)

    def test_fix_e_ballast_valves_and_bilge_untouched(self) -> None:
        """Built sub links both ballast pumps two-way to valves and leaves bilge pump untouched."""
        blocks = iter_item_blocks(self.built_xml)
        bilge = find_one(blocks, identifier="pump", xy=(-1088, -200), label="bilge pump")
        self.assertIsNone(bilge.elem.get("linked"))

        for pump_xy, valve_xy, wp_xy in (
            ((1169, -249), (1056, -72), (720, 40)),
            ((-623, -249), (-688, -72), (-480, 40)),
        ):
            pump = find_one(blocks, identifier="pump", xy=pump_xy)
            valve = find_one(blocks, identifier="valve", xy=valve_xy)
            wp = find_one(blocks, identifier="pipeweakpoint2_water", xy=wp_xy)
            self.assertEqual(valve.elem.get("Rotation"), "0")
            self.assertEqual(wp.elem.get("Rotation"), "0")
            self.assertEqual(valve.elem.get("linked"), f"{wp.item_id},{pump.item_id}")
            self.assertEqual(wp.elem.get("linked"), str(valve.item_id))
            self.assertIn(str(valve.item_id), (pump.elem.get("linked") or "").split(","))

    def test_package_metadata(self) -> None:
        """Root `<Submarine name>` and `filelist.xml` match the renamed package."""
        root = ET.fromstring(self.built_xml.lstrip("\ufeff"))
        self.assertEqual(root.get("name"), "The Plague Rat - H&H Updated")

        fl_root = ET.fromstring(FILELIST_XML.read_text(encoding="utf-8"))
        sub_elem = fl_root.find("Submarine")
        self.assertIsNotNone(sub_elem)
        assert sub_elem is not None
        self.assertEqual(sub_elem.get("file"), "%ModDir%/The Plague Rat - H&H Updated.sub")


if __name__ == "__main__":
    unittest.main()
