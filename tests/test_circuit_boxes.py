"""Whole-sub invariant, hop-chain, capacity, layout, and oracle tests for circuit boxes."""

from __future__ import annotations

import collections
import os
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import check
from tools import circuitbox
from tools import subfile
from tools.xmltext import MAX_VALID_ID, max_entity_id

PRE_BOX_REV = "92ac199"
BUILT_SUB_REL = "The Plague Rat - H&H Updated/The Plague Rat - H&H Updated.sub"
BUILT_SUB = REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"
_SYNC_FORWARD_IDFS = frozenset({
    "notcomponent",
    "signalcheckcomponent",
    "floorcomponent",
    "roundcomponent",
    "ceilcomponent",
    "abscomponent",
    "squarerootcomponent",
    "modulocomponent",
    "sincomponent",
    "coscomponent",
    "tancomponent",
    "asincomponent",
    "acoscomponent",
    "atancomponent",
})


def _sync_forward_pin(identifier: str, in_pin: str) -> str | None:
    """Return synchronous output pin forwarded inside `ReceiveSignal`, if any."""
    idf = identifier.lower()
    if idf in _SYNC_FORWARD_IDFS and in_pin == "signal_in":
        return "signal_out"
    if idf == "relaycomponent" and in_pin.startswith("signal_in"):
        return "signal_out" + in_pin[len("signal_in") :]
    return None


def compute_hop_chains(
    pre_xml: str,
    post_xml: str,
) -> list[tuple[int, int, frozenset[str], tuple[tuple[int, str], ...]]]:
    """Compute synchronous `ReceiveSignal` hop counts before and after boxing.

    Counts +1 step per `Item.SendSignal` (`Item.cs:3574`) plus conservative +1 step
    for each circuit-box input crossing and +1 step for each circuit-box output
    crossing.

    Args:
        pre_xml: Unboxed submarine XML (`92ac199`).
        post_xml: Boxed submarine XML.

    Returns:
        List of `(steps_before, steps_after, box_names_touched, path)` tuples for
        every maximal synchronous chain touching at least one circuit box.
    """
    pre_root = ET.fromstring(pre_xml.lstrip("\ufeff"))
    post_root = ET.fromstring(post_xml.lstrip("\ufeff"))
    by_id: dict[int, ET.Element] = {
        int(e.get("ID") or "0"): e
        for e in pre_root
        if e.tag == "Item" and e.get("ID")
    }
    boxes = circuitbox.parse_circuit_boxes(post_root)
    item_to_box: dict[int, str] = {
        cid: box.name for box in boxes for cid in box.contained_comp_ids
    }

    flat = circuitbox.flatten_graph(pre_root)
    out_adj: dict[tuple[int, str], list[tuple[int, str]]] = collections.defaultdict(list)
    in_pins_used: set[tuple[int, str]] = set()
    for src_id, src_pin, dst_id, dst_pin in flat.signal_edges:
        out_adj[(src_id, src_pin)].append((dst_id, dst_pin))
        in_pins_used.add((dst_id, dst_pin))

    def _is_sync_only_output(iid: int, out_pin: str) -> bool:
        idf = (by_id[iid].get("identifier") or "").lower()
        if idf in _SYNC_FORWARD_IDFS and out_pin == "signal_out":
            return (iid, "signal_in") in in_pins_used
        if idf == "relaycomponent" and out_pin.startswith("signal_out"):
            return (iid, "signal_in" + out_pin[len("signal_out") :]) in in_pins_used
        return False

    results: list[tuple[int, int, frozenset[str], tuple[tuple[int, str], ...]]] = []

    def _dfs(
        cur_id: int,
        cur_pin: str,
        path: list[tuple[int, str]],
        sb: int,
        sa: int,
        touched: set[str],
    ) -> None:
        src_box = item_to_box.get(cur_id)
        for dst_id, dst_pin in out_adj.get((cur_id, cur_pin), ()):
            if any(pid == dst_id for pid, _ in path):
                continue
            dst_box = item_to_box.get(dst_id)
            extra = 0
            new_touched = set(touched)
            if src_box is not None:
                new_touched.add(src_box)
            if dst_box is not None:
                new_touched.add(dst_box)
            if src_box != dst_box:
                if src_box is not None:
                    extra += 1
                if dst_box is not None:
                    extra += 1
            nsb = sb + 1
            nsa = sa + 1 + extra
            npath = [*path, (dst_id, dst_pin)]
            fwd = _sync_forward_pin(by_id[dst_id].get("identifier") or "", dst_pin)
            if fwd is not None and (dst_id, fwd) in out_adj:
                _dfs(dst_id, fwd, npath, nsb, nsa, new_touched)
            elif new_touched:
                results.append((nsb, nsa, frozenset(new_touched), tuple(npath)))

    for src_id, src_pin in sorted(out_adj):
        if _is_sync_only_output(src_id, src_pin):
            continue
        _dfs(src_id, src_pin, [(src_id, src_pin)], 0, 0, set())

    return results


class TestCircuitBoxes(unittest.TestCase):
    """Verify whole-sub flattening invariant, box properties, hop limits, and oracle parsing."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load pre-box (`92ac199`), built boxed `.sub`, and prefabs once."""
        cls.pre_xml = subfile.read_sub_bytes(
            subfile.git_show_bytes(PRE_BOX_REV, BUILT_SUB_REL, REPO_ROOT)
        )
        cls.built_xml = subfile.read_sub(BUILT_SUB)
        cls.prefabs = check.load_prefabs()

    def test_whole_sub_flattened_invariant_vs_92ac199(self) -> None:
        """Flattened directed connection set and moved part attributes match `92ac199` exactly."""
        pre_flat = circuitbox.flatten_xml(self.pre_xml)
        post_flat = circuitbox.flatten_xml(self.built_xml)
        self.assertEqual(
            post_flat.directed_edges,
            pre_flat.directed_edges,
            "Flattened directed connection set drifted from 92ac199",
        )

        pre_root = ET.fromstring(self.pre_xml.lstrip("\ufeff"))
        post_root = ET.fromstring(self.built_xml.lstrip("\ufeff"))
        pre_by_id = {
            int(e.get("ID") or "0"): e
            for e in pre_root
            if e.tag == "Item" and e.get("ID")
        }
        post_by_id = {
            int(e.get("ID") or "0"): e
            for e in post_root
            if e.tag == "Item" and e.get("ID")
        }

        moved_ids = sorted(cid for b in post_flat.boxes for cid in b.contained_comp_ids)
        self.assertEqual(len(moved_ids), 92)
        for cid in moved_ids:
            a = pre_by_id[cid]
            b = post_by_id[cid]
            self.assertEqual(a.get("ID"), b.get("ID"))
            self.assertEqual(a.get("identifier"), b.get("identifier"))
            self.assertEqual(dict(a.attrib), dict(b.attrib), f"Item attrib diff on #{cid}")
            a_comps = [
                (c.tag, dict(c.attrib))
                for c in a
                if c.tag not in ("Holdable", "ConnectionPanel")
            ]
            b_comps = [
                (c.tag, dict(c.attrib))
                for c in b
                if c.tag not in ("Holdable", "ConnectionPanel")
            ]
            self.assertEqual(a_comps, b_comps, f"Component attrib diff on #{cid}")

    def test_six_boxes_structure_capacity_and_layout(self) -> None:
        """All six boxes satisfy counts, placement, unlocked state, grid layout, and limits."""
        post_root = ET.fromstring(self.built_xml.lstrip("\ufeff"))
        by_id = {
            int(e.get("ID") or "0"): e
            for e in post_root
            if e.tag == "Item" and e.get("ID")
        }
        boxes = circuitbox.parse_circuit_boxes(post_root)
        self.assertEqual(len(boxes), 6)

        pre_max_id = max_entity_id(self.pre_xml)
        expected_summary = {
            "Reactor control": ("16,-152,32,32", 21, 7, 5),
            "Backup power and stealth": ("-64,-168,32,32", 12, 4, 4),
            "Battery charge rate": ("416,-72,32,32", 13, 5, 2),
            "Battery monitor": ("592,-40,32,32", 32, 7, 3),
            "Periscope cameras": ("832,216,32,32", 9, 1, 2),
            "Docking hatch": ("208,424,32,32", 5, 2, 2),
        }

        seen_names: set[str] = set()
        for box in boxes:
            seen_names.add(box.name)
            exp_rect, exp_parts, exp_in, exp_out = expected_summary[box.name]
            self.assertEqual(box.rect, exp_rect)
            self.assertEqual(len(box.components), exp_parts)
            self.assertEqual(len(box.input_labels), exp_in)
            self.assertEqual(len(box.output_labels), exp_out)
            self.assertLessEqual(exp_in, 10)
            self.assertLessEqual(exp_out, 10)
            self.assertGreater(box.box_id, pre_max_id)
            self.assertLessEqual(box.box_id, MAX_VALID_ID)

            box_elem = by_id[box.box_id]
            self.assertEqual(box_elem.get("Scale"), "0.5")
            self.assertEqual(box_elem.get("HiddenInGame"), "False")
            cp = box_elem.find("ConnectionPanel")
            cb = box_elem.find("CircuitBox")
            self.assertIsNotNone(cp)
            self.assertIsNotNone(cb)
            assert cp is not None and cb is not None
            self.assertEqual(cp.get("Locked"), "False")
            self.assertEqual(cb.get("Locked"), "False")

            # Check <= 5 outside wires on every box pin.
            for pin in cp:
                if pin.tag in ("input", "output"):
                    self.assertLessEqual(len(pin.findall("link")), 5)

            # Check non-stacked grid positions and usedresource.
            positions = [c.position for c in box.components]
            self.assertEqual(len(set(positions)), len(positions), f"Stacked components in {box.name}")
            for comp in box.components:
                self.assertEqual(comp.used_resource, "fpgacircuit")

            # Check wire container capacity (10 slots x 32 stack size, single prefab per slot).
            nonempty_wire_slots = [s for s in box.wire_slots if s]
            self.assertLessEqual(len(nonempty_wire_slots), 10)
            for stack in nonempty_wire_slots:
                self.assertLessEqual(len(stack), 32)
                prefabs_in_slot = {by_id[wid].get("identifier") for wid in stack}
                self.assertEqual(len(prefabs_in_slot), 1)
                for wid in stack:
                    self.assertGreater(wid, pre_max_id)
                    self.assertLessEqual(wid, MAX_VALID_ID)

        self.assertEqual(seen_names, set(expected_summary))

    def test_hop_chains_do_not_cross_5_or_10(self) -> None:
        """No synchronous signal chain crosses 5 or 10 steps that did not before boxing."""
        chains = compute_hop_chains(self.pre_xml, self.built_xml)
        self.assertTrue(chains)
        for before, after, boxes_touched, path in chains:
            if before <= 5:
                self.assertLessEqual(
                    after,
                    5,
                    f"Chain crossed 5 steps ({before}->{after}) through {sorted(boxes_touched)}: {path}",
                )
            if before <= 10:
                self.assertLessEqual(
                    after,
                    10,
                    f"Chain crossed 10 steps ({before}->{after}) through {sorted(boxes_touched)}: {path}",
                )

    def test_parse_knuckle_format_oracle(self) -> None:
        """Parse game-saved circuit boxes with our reader and checker.

        Set `KNUCKLE_XML` to the decompressed XML of any sub the game saved with circuit boxes.
        """
        oracle_env = os.environ.get("KNUCKLE_XML")
        if not oracle_env:
            self.skipTest("KNUCKLE_XML is not set; no game-saved sub to parse")
        oracle_path = Path(oracle_env)
        if not oracle_path.exists():
            self.skipTest(f"Game-saved oracle {oracle_path} not present on this host")

        knuckle_xml = oracle_path.read_text(encoding="utf-8-sig")
        root = ET.fromstring(knuckle_xml)
        boxes = circuitbox.parse_circuit_boxes(root)
        self.assertEqual(len(boxes), 16)

        by_box_id = {b.box_id: b for b in boxes}
        box_2164 = by_box_id[2164]
        self.assertEqual(box_2164.name, "outer lights")
        self.assertEqual(len(box_2164.components), 3)
        self.assertEqual(len(box_2164.wires), 7)
        self.assertEqual(len(box_2164.contained_wire_ids), 2)

        box_1984 = by_box_id[1984]
        self.assertEqual(box_1984.name, "airlock cycles")
        self.assertEqual(len(box_1984.components), 47)
        self.assertEqual(len(box_1984.wires), 91)
        self.assertEqual(len(box_1984.contained_wire_ids), 58)

        failures, stats = check.check_xml(knuckle_xml, prefabs=self.prefabs)
        cb_failures = [f for f in failures if "circuitbox" in f]
        self.assertEqual(cb_failures, [])
        self.assertEqual(stats["circuit_boxes"], 16)


if __name__ == "__main__":
    unittest.main()
