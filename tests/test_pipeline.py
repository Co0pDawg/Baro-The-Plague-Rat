"""Unit tests for subfile I/O, idempotency guards, checker, and packaging."""

from __future__ import annotations

import contextlib
import gzip
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build
from tools import check
from tools import circuitbox
from tools import subfile
from tools import subnet
from tools.fixes import ALL_FIXES
from tools.xmltext import XmlEditError, find_one, iter_item_blocks

BUILT_SUB = build.OUTPUT_SUB_PATH
FILELIST_XML = REPO_ROOT / "The Plague Rat - H&H Updated" / "filelist.xml"


class TestPipeline(unittest.TestCase):
    """Verify `.sub` round-trip, double-apply guards, checker, and package metadata."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load baseline from `base/` and built submarine XML once from the repo."""
        cls.base_xml = subfile.read_sub(build.BASE_SUB_PATH)
        cls.built_xml = subfile.read_sub(BUILT_SUB)
        cls.prefabs = check.load_prefabs()

    def test_committed_sub_matches_build_xml(self) -> None:
        """Committed `.sub` matches `build.build_xml(base_xml)` in XML text and gzip bytes."""
        rebuilt_xml = build.build_xml(self.base_xml)
        self.assertEqual(
            self.built_xml,
            rebuilt_xml,
            "Committed .sub decompressed XML differs from build.build_xml(base_xml)",
        )
        self.assertEqual(
            BUILT_SUB.read_bytes(),
            subfile.encode_sub_bytes(rebuilt_xml),
            "Committed .sub gzip bytes differ from encode_sub_bytes(build_xml(base_xml)) (possible zlib difference)",
        )

    def test_checkval_derived_deterministic_and_gameversion_preserved(self) -> None:
        """Built sub has a deterministic 31-bit derived checkval != base and preserves gameversion."""
        base_root = ET.fromstring(self.base_xml.lstrip("\ufeff"))
        built_root = ET.fromstring(self.built_xml.lstrip("\ufeff"))

        base_cv = base_root.get("checkval")
        built_cv = built_root.get("checkval")
        self.assertEqual(base_cv, "1302372292")
        self.assertIsNotNone(built_cv)
        assert built_cv is not None
        self.assertNotEqual(built_cv, base_cv)
        cv_int = int(built_cv)
        self.assertGreaterEqual(cv_int, 0)
        self.assertLessEqual(cv_int, (1 << 31) - 1)
        self.assertEqual(str(cv_int), built_cv)

        # Deterministic across repeated builds and direct derivation.
        self.assertEqual(build.derive_checkval(self.built_xml), built_cv)
        self.assertEqual(build.build_xml(self.base_xml), self.built_xml)

        # gameversion must stay untouched.
        self.assertEqual(built_root.get("gameversion"), base_root.get("gameversion"))

    def test_round_trip_and_determinism(self) -> None:
        """Reading and rewriting the built `.sub` preserves XML and produces identical gzip bytes."""
        self.assertTrue(subfile.round_trip_check(BUILT_SUB))
        first = subfile.encode_sub_bytes(self.built_xml)
        second = subfile.encode_sub_bytes(self.built_xml)
        self.assertEqual(first, second)
        self.assertEqual(BUILT_SUB.read_bytes(), first)

    def test_read_sub_bytes_error_branches(self) -> None:
        """`read_sub_bytes` raises `SubfileError` on non-gzip bytes and invalid UTF-8 payloads."""
        with self.assertRaises(subfile.SubfileError):
            subfile.read_sub_bytes(b"not a gzip payload")
        bad_utf8_gz = gzip.compress(b"\xff\xfe\xfd")
        with self.assertRaises(subfile.SubfileError):
            subfile.read_sub_bytes(bad_utf8_gz)

    def test_build_xml_wraps_fix_error_with_fix_name(self) -> None:
        """`build_xml` wraps fix errors in `XmlEditError('<name>: <err>')` with `__cause__`."""
        def _boom(_text: str) -> str:
            raise ValueError("injected fix failure")

        patched = (("fake_fix", _boom),)
        with mock.patch.object(build, "ALL_FIXES", patched):
            with self.assertRaises(XmlEditError) as ctx:
                build.build_xml(self.base_xml)
        self.assertIn("fake_fix: injected fix failure", str(ctx.exception))
        self.assertIsInstance(ctx.exception.__cause__, ValueError)

    def test_build_main_failure_leaves_output_unchanged(self) -> None:
        """`build.main` returns 1 and leaves the output file bytes unchanged when a fix raises."""
        def _boom(_text: str) -> str:
            raise RuntimeError("injected boom")

        sentinel = b"existing-sub-bytes-must-not-change"
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_out = Path(tmp_dir) / "out.sub"
            tmp_out.write_bytes(sentinel)
            stderr_buf = io.StringIO()
            with (
                mock.patch.object(build, "OUTPUT_SUB_PATH", tmp_out),
                mock.patch.object(build, "ALL_FIXES", (("broken_step", _boom),)),
                contextlib.redirect_stderr(stderr_buf),
            ):
                rc = build.main([])
            self.assertEqual(rc, 1)
            self.assertIn("broken_step: injected boom", stderr_buf.getvalue())
            self.assertEqual(tmp_out.read_bytes(), sentinel)

    def test_build_main_unexpected_error_propagates(self) -> None:
        """`build.main` catches only `XmlEditError` and `SubfileError`; other errors keep tracebacks."""
        with mock.patch.object(check, "check_xml", side_effect=RuntimeError("unexpected")):
            with self.assertRaises(RuntimeError):
                build.main([])

    def test_build_main_ok_line_includes_unknown_skipped(self) -> None:
        """`build.main` prints `unknown_skipped=N` on its OK summary line."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_out = Path(tmp_dir) / "built.sub"
            stdout_buf = io.StringIO()
            with (
                mock.patch.object(build, "OUTPUT_SUB_PATH", tmp_out),
                mock.patch.object(check, "load_prefabs", return_value=self.prefabs),
                contextlib.redirect_stdout(stdout_buf),
            ):
                rc = build.main([])
            self.assertEqual(rc, 0)
            out = stdout_buf.getvalue().strip()
            self.assertIn("OK built", out)
            self.assertIn("unknown_skipped=0", out)

    def test_subnet_prefabs_error_and_legacy_handling(self) -> None:
        """`subnet.prefabs` enforces env vars, raises on XML parse errors, never caches empty, and indexes legacy items."""
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError) as ctx_env:
                subnet.prefabs(cache=None)
        msg = str(ctx_env.exception)
        self.assertIn("BAROTRAUMA_DIR", msg)
        self.assertIn("PREFABS_CACHE", msg)

        with tempfile.TemporaryDirectory() as tmp_dir:
            root_dir = Path(tmp_dir)
            cache_file = root_dir / "cache.json"

            # Empty game dir must raise and never write an empty cache.
            empty_game = root_dir / "empty_game"
            (empty_game / "Content").mkdir(parents=True)
            with mock.patch.dict(os.environ, {"BAROTRAUMA_DIR": str(empty_game)}, clear=True):
                with self.assertRaises(RuntimeError):
                    subnet.prefabs(cache=cache_file)
            self.assertFalse(cache_file.exists())

            # Malformed XML must raise and not write a cache.
            bad_game = root_dir / "bad_game"
            bad_xml = bad_game / "Content" / "Items" / "broken.xml"
            bad_xml.parent.mkdir(parents=True)
            bad_xml.write_text("<Items><Item></Items>", encoding="utf-8")
            with mock.patch.dict(os.environ, {"BAROTRAUMA_DIR": str(bad_game)}, clear=True):
                with self.assertRaises(RuntimeError) as ctx_bad:
                    subnet.prefabs(cache=cache_file)
            self.assertIn("broken.xml", str(ctx_bad.exception))
            self.assertFalse(cache_file.exists())

            # Legacy XML item without identifier resolves to legacyitem_<name without spaces>.
            good_game = root_dir / "good_game"
            leg_xml = good_game / "Content" / "Items" / "Legacy" / "legacy.xml"
            leg_xml.parent.mkdir(parents=True)
            leg_xml.write_text(
                '<Items><Item name="Deconstructor" category="Legacy" tags="deconstructor">'
                '<Sprite texture="machines.png" />'
                '<ConnectionPanel><input name="power_in" /></ConnectionPanel>'
                "</Item></Items>",
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"BAROTRAUMA_DIR": str(good_game)}, clear=True):
                loaded = subnet.prefabs(cache=cache_file)
            self.assertIn("legacyitem_deconstructor", loaded)
            self.assertEqual(loaded["legacyitem_deconstructor"]["pins"], {"power_in": ["input", 5]})
            self.assertTrue(cache_file.exists())

    def test_audit_and_netlist_scripts_run_standalone(self) -> None:
        """`audit.py`, `audit2.py`, and `netlist.py` exit 0 as `python -I` scripts without writing `tools/prefabs.json`."""
        tools_cache = REPO_ROOT / "tools" / "prefabs.json"
        existed_before = tools_cache.exists()
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            xml_copy = tmp_path / "built.xml"
            xml_copy.write_text(self.built_xml, encoding="utf-8")
            cache_copy = tmp_path / "prefabs.json"
            cache_copy.write_text(json.dumps(self.prefabs), encoding="utf-8")

            env = os.environ.copy()
            env["PREFABS_CACHE"] = str(cache_copy)
            for script_name in ("audit.py", "audit2.py", "netlist.py"):
                script_path = REPO_ROOT / "tools" / script_name
                with self.subTest(script=script_name):
                    result = subprocess.run(
                        [sys.executable, "-I", str(script_path), str(xml_copy)],
                        capture_output=True,
                        text=True,
                        env=env,
                        check=False,
                        timeout=60,
                    )
                    self.assertEqual(
                        result.returncode,
                        0,
                        f"{script_name} exited {result.returncode}: {result.stderr}",
                    )
        if not existed_before:
            self.assertFalse(
                tools_cache.exists(),
                "tools/prefabs.json must not be written during tests",
            )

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
        """`check.check_xml` reports zero failures and zero unknown prefabs on the built submarine."""
        failures, stats = check.check_xml(self.built_xml, prefabs=self.prefabs)
        self.assertEqual(failures, [])
        self.assertEqual(stats["spare_wires"], 16)
        self.assertEqual(stats["unknown_prefab_items"], 0)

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
