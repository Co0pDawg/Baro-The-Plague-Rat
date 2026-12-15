"""Mutation tests: intentionally break each fix (A-E and circuit boxes) and prove tests catch it."""

from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_changegraph import EXPECTED_CHANGEGRAPH
from tests.test_sim import (
    check_scenario_a,
    check_scenario_b,
    check_scenario_c,
    check_scenario_f,
    check_scenario_g,
    check_scenario_i,
    check_scenario_l,
    check_scenario_m,
    check_scenario_stealth_docked,
)
from tools import build
from tools import changegraph
from tools import check
from tools import circuitbox
from tools import sim
from tools import subfile
from tools.xmltext import (
    ItemBlock,
    add_pin_link,
    apply_replacements,
    clone_item_block,
    detect_newline,
    find_one,
    iter_item_blocks,
    set_attr_in_tag,
)

BUILT_SUB = build.OUTPUT_SUB_PATH


def _find_box_and_cb_id(
    xml_text: str,
    blocks: list[ItemBlock],
    item_id: int,
) -> tuple[ItemBlock, str]:
    """Locate the circuit box block containing `item_id` and its local `<Component id>`."""
    root = ET.fromstring(xml_text.lstrip("\ufeff"))
    by_id = {b.item_id: b for b in blocks}
    for box in circuitbox.parse_circuit_boxes(root):
        for comp in box.components:
            if comp.item_id == item_id:
                return (by_id[box.box_id], comp.cb_id)
    raise AssertionError(f"Item #{item_id} not found in any circuit box")


class TestMutations(unittest.TestCase):
    """Break each fix on the built XML in memory and assert the corresponding check fails."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load baseline from `base/`, pre-box XML in memory, built XML, and prefabs once."""
        cls.base_xml = subfile.read_sub(build.BASE_SUB_PATH)
        cls.pre_box_xml = build.build_xml(cls.base_xml, skip=("circuit_boxes",))
        cls.pre_box_flat = circuitbox.flatten_xml(cls.pre_box_xml)
        cls.built_xml = subfile.read_sub(BUILT_SUB)
        cls.base_net = sim.extract_netlist(cls.base_xml)
        cls.prefabs = check.load_prefabs()

    def test_mutant_a_swap_subtract_inputs(self) -> None:
        """Swapping `Sb` signal_in1 and signal_in2 breaks undocked turbine command (scenario a)."""
        blocks = iter_item_blocks(self.built_xml)
        sb = find_one(blocks, identifier="subtractcomponent", xy=(304, 471), label="Sb")
        box_blk, cb_id = _find_box_and_cb_id(self.built_xml, blocks, sb.item_id)
        mutated_box = (
            box_blk.text.replace(
                f'<To name="signal_in1" target="{cb_id}" />',
                f'<To name="__TMP__" target="{cb_id}" />',
                1,
            )
            .replace(
                f'<To name="signal_in2" target="{cb_id}" />',
                f'<To name="signal_in1" target="{cb_id}" />',
                1,
            )
            .replace(
                f'<To name="__TMP__" target="{cb_id}" />',
                f'<To name="signal_in2" target="{cb_id}" />',
                1,
            )
        )
        self.assertNotEqual(mutated_box, box_blk.text)
        mutated_xml = apply_replacements(self.built_xml, [(box_blk.start, box_blk.end, mutated_box)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_a(mutated_net, self.base_net, seed=0)

    def test_mutant_a_drop_greater_gate(self) -> None:
        """Bypassing `G` (FalseOutput='1') breaks dead-outpost fallback (scenario c)."""
        blocks = iter_item_blocks(self.built_xml)
        gate_g = find_one(blocks, identifier="greatercomponent", xy=(272, 487), label="G")
        mutated_g = set_attr_in_tag(gate_g.text, "GreaterComponent", "FalseOutput", "1")
        mutated_xml = apply_replacements(self.built_xml, [(gate_g.start, gate_g.end, mutated_g)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_c(mutated_net, seed=0)

    def _mutate_gate(
        self, identifier: str, xy: tuple[int, int], tag: str, attr: str, value: str
    ) -> sim.Netlist:
        """Return the built sub's netlist with one attribute of a charge-gate part changed."""
        blocks = iter_item_blocks(self.built_xml)
        part = find_one(blocks, identifier=identifier, xy=xy, label=f"{identifier} {xy}")
        mutated = set_attr_in_tag(part.text, tag, attr, value)
        return sim.extract_netlist(
            apply_replacements(self.built_xml, [(part.start, part.end, mutated)])
        )

    def test_mutant_a_shore_threshold_zero(self) -> None:
        """Lowering the hand-back threshold `C` sends from 20 to 0 breaks scenario (c)."""
        net = self._mutate_gate("signalcheckcomponent", (352, 471), "SignalCheckComponent", "Output", "0")
        with self.assertRaises(AssertionError):
            check_scenario_c(net, seed=0)

    def test_mutant_a_no_lockout(self) -> None:
        """Without `L`'s lockout, 20 % and 95 % thresholds alone let a weak outpost cycle."""
        net = self._mutate_gate("greatercomponent", (256, 487), "GreaterComponent", "Output", "1")
        with self.assertRaisesRegex(AssertionError, "switched|never took"):
            check_scenario_l(net, seed=None)

    def test_mutant_a_start_threshold_low(self) -> None:
        """Starting shore power on a nearly empty battery hands back at a live outpost."""
        net = self._mutate_gate("signalcheckcomponent", (352, 471), "SignalCheckComponent", "FalseOutput", "20")
        with self.assertRaises(AssertionError):
            check_scenario_m(net, None, 25.0)

    def test_mutant_a_lockout_without_handback(self) -> None:
        """Forcing `W` on locks out a sub that arrives with an empty shore battery."""
        net = self._mutate_gate("andcomponent", (336, 471), "AndComponent", "FalseOutput", "1")
        with self.assertRaisesRegex(AssertionError, "never took the load"):
            check_scenario_m(net, None, 15.0)

    def test_mutant_a_first_frame_threshold(self) -> None:
        """Round start docked at 15 % charge: `G`'s fallback threshold prevents a false lockout.

        Uses an update order that can go wrong: the lockout parts and the battery before `G`.
        """
        def final_mode(net: sim.Netlist) -> str:
            run = sim.Simulator(net, seed=None)
            keys = ("andcomponent@304,487", "greatercomponent@256,487")
            late = ("andcomponent@320,471", "multiplycomponent@352,487", "greatercomponent@272,487")
            first = [
                *(run.by_key[key] for key in keys),
                run.dock,
                run.by_key[late[0]],
                run.shore_battery,
                *(run.by_key[key] for key in late[1:]),
            ]
            run._update_order = first + [n for n in run._update_order if n not in first]
            run.dock.docked = True
            run.hold_switch.state = False
            run.stealth_relay.is_on = False
            run.reactor.set_steady_state(1800.0)
            run.shore_battery.charge = run.shore_battery.prev_charge = 15.0
            return run.run_seconds(40.0, grid_load=1800.0, outpost_live=True)[-1].shore_mode_a

        self.assertEqual(final_mode(sim.extract_netlist(self.built_xml)), "1")
        gate = ("greatercomponent", (272, 487), "GreaterComponent", "Value2", "")
        self.assertEqual(final_mode(self._mutate_gate(*gate)), "0")

    def test_mutant_a_reactor_start_window(self) -> None:
        """With a broken reactor shore power is retried; a 600 s `Q` window would block that."""
        attrs = ("orcomponent", (320, 487), "OrComponent", "TimeFrame")

        def retry_gap_s(net: sim.Netlist) -> float:
            frames = sim.run_scenario_dock_reactor_broken(net, seed=None, load_kw=1800.0)
            modes = [f.shore_mode_a for f in frames]
            drop = next(i for i in range(5, len(modes)) if modes[i - 1] == "1" and modes[i] == "0")
            back = next((i for i in range(drop, len(modes)) if modes[i] == "1"), None)
            return float("inf") if back is None else (back - drop) / sim.FPS

        self.assertLess(retry_gap_s(sim.extract_netlist(self.built_xml)), 15.0)
        self.assertEqual(retry_gap_s(self._mutate_gate(*attrs, "600")), float("inf"))

    def test_mutant_a_unflipped_xor_outputs(self) -> None:
        """Leaving XOR 240,454 unflipped breaks live-outpost handoff (scenario b)."""
        blocks = iter_item_blocks(self.built_xml)
        xor_dock = find_one(blocks, identifier="xorcomponent", xy=(240, 454), label="dock XOR")
        mutated_xor = set_attr_in_tag(xor_dock.text, "XorComponent", "Output", "0")
        mutated_xor = set_attr_in_tag(mutated_xor, "XorComponent", "FalseOutput", "1")
        mutated_xml = apply_replacements(self.built_xml, [(xor_dock.start, xor_dock.end, mutated_xor)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_b(mutated_net, seed=0)

    def test_mutant_b_wire_b2_without_not(self) -> None:
        """Removing NOT `N` inhibition breaks scenario (f)."""
        blocks = iter_item_blocks(self.built_xml)
        not_n = find_one(blocks, identifier="notcomponent", xy=(-48, -184), label="N")
        box_blk, cb_id = _find_box_and_cb_id(self.built_xml, blocks, not_n.item_id)
        wire_re = re.compile(
            rf'[ \t]*<Wire\b[^>]*>\r?\n'
            rf'[ \t]*<From[^>]*/>\r?\n'
            rf'[ \t]*<To name="signal_in" target="{re.escape(cb_id)}" />\r?\n'
            rf'[ \t]*</Wire>\r?\n',
        )
        mutated_box, count = wire_re.subn("", box_blk.text, count=1)
        self.assertEqual(count, 1)
        mutated_n = set_attr_in_tag(not_n.text, "NotComponent", "ContinuousOutput", "True")
        mutated_xml = apply_replacements(
            self.built_xml,
            [
                (box_blk.start, box_blk.end, mutated_box),
                (not_n.start, not_n.end, mutated_n),
            ],
        )
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_f(mutated_net, seed=0)

    def test_mutant_b_disconnect_b2(self) -> None:
        """Disconnecting `B2` from battery relay breaks dead-reactor auto-enable (scenario f)."""
        blocks = iter_item_blocks(self.built_xml)
        b2 = find_one(blocks, identifier="andcomponent", xy=(-32, -184), label="B2")
        box_blk, cb_id = _find_box_and_cb_id(self.built_xml, blocks, b2.item_id)
        wire_re = re.compile(
            rf'[ \t]*<Wire\b[^>]*>\r?\n'
            rf'[ \t]*<From name="signal_out" target="{re.escape(cb_id)}" />\r?\n'
            rf'[ \t]*<To[^>]*/>\r?\n'
            rf'[ \t]*</Wire>\r?\n',
        )
        mutated_box, count = wire_re.subn("", box_blk.text, count=1)
        self.assertEqual(count, 1)
        mutated_xml = apply_replacements(self.built_xml, [(box_blk.start, box_blk.end, mutated_box)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_f(mutated_net, seed=0)

    def test_mutant_b_revert_e_to_signalcheck(self) -> None:
        """Reverting `E` from continuous NOT back to signalcheck breaks broken-reactor backup (scenario g)."""
        blocks = iter_item_blocks(self.built_xml)
        not_e = find_one(blocks, identifier="notcomponent", xy=(-64, -184), label="E")
        tpl_sc = find_one(blocks, identifier="signalcheckcomponent", xy=(-48, -168), label="sigcheck template")
        reverted_e = clone_item_block(
            tpl_sc.text,
            new_id=not_e.item_id,
            new_rect="-64,-184,15,13",
            item_attrs={"HiddenInGame": "False"},
            component_attrs={
                "SignalCheckComponent": {
                    "TargetSignal": "0",
                    "Output": "1",
                    "FalseOutput": "",
                }
            },
        )
        mutated_xml = apply_replacements(self.built_xml, [(not_e.start, not_e.end, reverted_e)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_g(mutated_net, seed=0)

    def test_mutant_b_remove_off_and(self) -> None:
        """Disconnecting AND `OFF` breaks docked round-start hold-off (scenario i)."""
        blocks = iter_item_blocks(self.built_xml)
        off_and = find_one(blocks, identifier="andcomponent", xy=(-16, -184), label="OFF")
        box_blk, cb_id = _find_box_and_cb_id(self.built_xml, blocks, off_and.item_id)
        wire_re = re.compile(
            rf'[ \t]*<Wire\b[^>]*>\r?\n'
            rf'[ \t]*<From name="signal_out" target="{re.escape(cb_id)}" />\r?\n'
            rf'[ \t]*<To[^>]*/>\r?\n'
            rf'[ \t]*</Wire>\r?\n',
        )
        mutated_box, count = wire_re.subn("", box_blk.text, count=1)
        self.assertEqual(count, 1)
        mutated_xml = apply_replacements(self.built_xml, [(box_blk.start, box_blk.end, mutated_box)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_i(mutated_net, seed=None)

    def test_mutant_b_off_without_not_stealth(self) -> None:
        """Feeding `OFF.signal_in2` from `A` instead of not-stealth causes docked stealth flapping."""
        blocks = iter_item_blocks(self.built_xml)
        off_and = find_one(blocks, identifier="andcomponent", xy=(-16, -184), label="OFF")
        not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167), label="not-stealth NOT")
        box_blk, off_cb_id = _find_box_and_cb_id(self.built_xml, blocks, off_and.item_id)
        _, ns_cb_id = _find_box_and_cb_id(self.built_xml, blocks, not_stealth.item_id)
        wire_re = re.compile(
            rf'(<Wire\b[^>]*>\r?\n[ \t]*)<From name="signal_out" target="{re.escape(ns_cb_id)}" />'
            rf'(\r?\n[ \t]*<To name="signal_in2" target="{re.escape(off_cb_id)}" />)',
        )
        mutated_box, count = wire_re.subn(
            r'\1<From name="signal_in2" target="" />\2',
            box_blk.text,
            count=1,
        )
        self.assertEqual(count, 1)
        mutated_xml = apply_replacements(self.built_xml, [(box_blk.start, box_blk.end, mutated_box)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_stealth_docked(mutated_net, seed=None)

    def test_mutant_c_revert_gun_relay_maxpower(self) -> None:
        """Reverting gun relay MaxPower to 1000 is caught by the exact changegraph test."""
        blocks = iter_item_blocks(self.built_xml)
        gun_relay = find_one(blocks, identifier="relaycomponent", xy=(-168, 167), label="gun relay")
        mutated = set_attr_in_tag(gun_relay.text, "RelayComponent", "MaxPower", "1000")
        mutated_xml = apply_replacements(self.built_xml, [(gun_relay.start, gun_relay.end, mutated)])
        actual = changegraph.compute_changegraph(self.base_xml, mutated_xml)
        self.assertNotEqual(actual, EXPECTED_CHANGEGRAPH)

    def test_mutant_d_revert_vent_link(self) -> None:
        """Reverting vent linked back to '19,2' is caught by the exact changegraph test."""
        blocks = iter_item_blocks(self.built_xml)
        vent = find_one(blocks, identifier="vent", xy=(-255, -200), label="mid-deck vent")
        mutated = set_attr_in_tag(vent.text, "Item", "linked", "19,2")
        mutated_xml = apply_replacements(self.built_xml, [(vent.start, vent.end, mutated)])
        actual = changegraph.compute_changegraph(self.base_xml, mutated_xml)
        self.assertNotEqual(actual, EXPECTED_CHANGEGRAPH)

    def test_mutant_e_drop_pump_backlink(self) -> None:
        """Dropping the pump's back-link to its valve fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        right_pump = find_one(blocks, identifier="pump", xy=(1169, -249), label="right ballast pump")
        mutated_pump = set_attr_in_tag(right_pump.text, "Item", "linked", "")
        mutated_xml = apply_replacements(self.built_xml, [(right_pump.start, right_pump.end, mutated_pump)])
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("does not link back" in reason for reason in failures),
            f"Expected pump back-link failure, got {failures}",
        )

    def test_mutant_e_drop_weakpoint_backlink(self) -> None:
        """Dropping a weak point's back-link to its valve fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        right_wp = find_one(blocks, identifier="pipeweakpoint2_water", xy=(720, 40), label="right weak point")
        mutated_wp = set_attr_in_tag(right_wp.text, "Item", "linked", "")
        mutated_xml = apply_replacements(self.built_xml, [(right_wp.start, right_wp.end, mutated_wp)])
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("does not link back" in reason for reason in failures),
            f"Expected weak-point back-link failure, got {failures}",
        )

    # --- Circuit-box mutation tests ---

    def test_mutant_box_drop_inside_wire(self) -> None:
        """Dropping one inside `<Wire>` fails the flattened invariant and scenario (a)."""
        blocks = iter_item_blocks(self.built_xml)
        reactor_box = find_one(blocks, identifier="circuitbox", xy=(16, -152), label="Box A")
        # Drop the inside wire feeding Reactor load (signal_in0) into subtract component.
        wire_re = re.compile(
            r'[ \t]*<Wire\b[^>]*>\r?\n'
            r'[ \t]*<From name="signal_in0" target="" />\r?\n'
            r'[ \t]*<To[^>]*/>\r?\n'
            r'[ \t]*</Wire>\r?\n',
        )
        mutated_box, count = wire_re.subn("", reactor_box.text, count=1)
        self.assertEqual(count, 1)
        mutated_xml = apply_replacements(
            self.built_xml, [(reactor_box.start, reactor_box.end, mutated_box)]
        )
        mutated_flat = circuitbox.flatten_xml(mutated_xml)
        self.assertNotEqual(mutated_flat.directed_edges, self.pre_box_flat.directed_edges)
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_a(mutated_net, self.base_net, seed=0)

    def test_mutant_box_swap_two_input_pins(self) -> None:
        """Swapping `signal_in0` and `signal_in1` on Box A fails the invariant and scenario (a)."""
        blocks = iter_item_blocks(self.built_xml)
        reactor_box = find_one(blocks, identifier="circuitbox", xy=(16, -152), label="Box A")
        mutated_box = (
            reactor_box.text.replace('<From name="signal_in0" target="" />', '<From name="__TMP__" target="" />', 1)
            .replace('<From name="signal_in1" target="" />', '<From name="signal_in0" target="" />', 1)
            .replace('<From name="__TMP__" target="" />', '<From name="signal_in1" target="" />', 1)
        )
        self.assertNotEqual(mutated_box, reactor_box.text)
        mutated_xml = apply_replacements(
            self.built_xml, [(reactor_box.start, reactor_box.end, mutated_box)]
        )
        mutated_flat = circuitbox.flatten_xml(mutated_xml)
        self.assertNotEqual(mutated_flat.directed_edges, self.pre_box_flat.directed_edges)
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_a(mutated_net, self.base_net, seed=0)

    def test_mutant_box_wire_before_component(self) -> None:
        """Placing a `<Wire>` before a `<Component>` inside `<CircuitBox>` fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        dock_box = find_one(blocks, identifier="circuitbox", xy=(208, 424), label="Box F")
        comp_m = re.search(r'[ \t]*<Component id="0"[^>]*/>\r?\n', dock_box.text)
        wire_m = re.search(r'[ \t]*<Wire id="0"[^>]*>.*?</Wire>\r?\n', dock_box.text, re.S)
        self.assertIsNotNone(comp_m)
        self.assertIsNotNone(wire_m)
        assert comp_m is not None and wire_m is not None
        # Move <Wire id="0"> right before <Component id="0">.
        without_wire = dock_box.text[: wire_m.start()] + dock_box.text[wire_m.end() :]
        mutated_box = (
            without_wire[: comp_m.start()] + wire_m.group(0) + without_wire[comp_m.start() :]
        )
        mutated_xml = apply_replacements(
            self.built_xml, [(dock_box.start, dock_box.end, mutated_box)]
        )
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("<Wire> appears before <Component>" in f for f in failures),
            f"Expected load-order failure, got {failures}",
        )

    def test_mutant_box_backing_id_empty_slot(self) -> None:
        """Pointing a `<Component>` `backingitemid` at an empty container slot fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        dock_box = find_one(blocks, identifier="circuitbox", xy=(208, 424), label="Box F")
        mutated_box = dock_box.text.replace('backingitemid="0,0"', 'backingitemid="63,0"', 1)
        self.assertNotEqual(mutated_box, dock_box.text)
        mutated_xml = apply_replacements(
            self.built_xml, [(dock_box.start, dock_box.end, mutated_box)]
        )
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("does not resolve to a contained item" in f for f in failures),
            f"Expected empty-slot backingitemid failure, got {failures}",
        )

    def test_mutant_box_leave_old_loose_link(self) -> None:
        """Leaving a moved part's old loose `<link>` in place fails `check.py`."""
        nl = detect_newline(self.built_xml)
        blocks = iter_item_blocks(self.built_xml)
        # Pick a loose wire on Box F (e.g. wire linked on signal_in0) and re-add it to contained and#546.
        dock_box = find_one(blocks, identifier="circuitbox", xy=(208, 424), label="Box F")
        cp = dock_box.elem.find("ConnectionPanel")
        assert cp is not None
        loose_wid: int | None = None
        for pin in cp:
            if pin.get("name") == "signal_in0":
                lnk = pin.find("link")
                if lnk is not None and lnk.get("w"):
                    loose_wid = int(lnk.get("w") or "0")
                    break
        self.assertIsNotNone(loose_wid)
        assert loose_wid is not None

        and_546 = find_one(blocks, identifier="andcomponent", xy=(208, 424), label="dock AND")
        mutated_and = add_pin_link(and_546.text, "signal_in1", loose_wid, nl)
        mutated_xml = apply_replacements(
            self.built_xml, [(and_546.start, and_546.end, mutated_and)]
        )
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("has loose <link" in f for f in failures),
            f"Expected loose <link> failure on contained part, got {failures}",
        )

    # --- Untested check.py rule-family mutation tests (#6, #11) ---

    def test_mutant_check_duplicate_id(self) -> None:
        """Duplicate entity IDs fail `check.py` with the duplicate ID message."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="lamp" ID="10" rect="0,0,16,16" />'
            '<Item identifier="lamp" ID="10" rect="32,0,16,16" />'
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("duplicate ID 10" in f for f in failures),
            f"Expected duplicate ID failure, got {failures}",
        )

    def test_mutant_check_out_of_range_id(self) -> None:
        """Entity ID above `MAX_VALID_ID` (or <= 0) fails `check.py` with range message."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="lamp" ID="65531" rect="0,0,16,16" />'
            '<Item identifier="lamp" ID="0" rect="32,0,16,16" />'
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("ID 65531 out of valid range" in f for f in failures),
            f"Expected high out-of-range ID failure, got {failures}",
        )
        self.assertTrue(
            any("ID 0 out of valid range" in f for f in failures),
            f"Expected zero out-of-range ID failure, got {failures}",
        )

    def test_mutant_check_bad_contained_ref(self) -> None:
        """An `ItemContainer` referencing a missing entity ID fails `check.py`."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="steelcabinet" ID="10" rect="0,0,64,64">'
            '<ItemContainer contained="99999" />'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("bad contained ref 99999" in f for f in failures),
            f"Expected bad contained ref failure, got {failures}",
        )

    def test_mutant_check_wire_with_one_end(self) -> None:
        """A wire linked on only one end fails `check.py` with the 1-end message."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="redwire" ID="1" rect="0,0,16,16"><Wire /></Item>'
            '<Item identifier="notcomponent" ID="2" rect="16,0,16,16">'
            '<ConnectionPanel><output name="signal_out"><link w="1" /></output></ConnectionPanel>'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("wire #1 (redwire) has 1 end(s)" in f for f in failures),
            f"Expected one-end wire failure, got {failures}",
        )

    def test_mutant_check_pin_kind_mismatch(self) -> None:
        """A pin whose `<input>`/`<output>` tag disagrees with its prefab fails `check.py`."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="notcomponent" ID="2" rect="16,0,16,16">'
            '<ConnectionPanel><input name="signal_out" /></ConnectionPanel>'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("pin kind mismatch on #2 notcomponent.signal_out: expected output, got input" in f for f in failures),
            f"Expected pin kind mismatch failure, got {failures}",
        )

    def test_mutant_check_power_to_signal_link(self) -> None:
        """A wire joining a power pin to a signal pin fails `check.py`."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="redwire" ID="1" rect="0,0,16,16"><Wire /></Item>'
            '<Item identifier="lamp" ID="2" rect="16,0,16,16">'
            '<ConnectionPanel><input name="power_in"><link w="1" /></input></ConnectionPanel>'
            "</Item>"
            '<Item identifier="notcomponent" ID="3" rect="32,0,16,16">'
            '<ConnectionPanel><output name="signal_out"><link w="1" /></output></ConnectionPanel>'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("power<->signal wire #1:" in f for f in failures),
            f"Expected power<->signal wire failure, got {failures}",
        )

    def test_mutant_check_invalid_power_link(self) -> None:
        """Joining two `power_in` pins on non-junctionbox/non-dock items fails `check.py`."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="redwire" ID="1" rect="0,0,16,16"><Wire /></Item>'
            '<Item identifier="lamp" ID="2" rect="16,0,16,16">'
            '<ConnectionPanel><input name="power_in"><link w="1" /></input></ConnectionPanel>'
            "</Item>"
            '<Item identifier="pump" ID="3" rect="32,0,64,64">'
            '<ConnectionPanel><input name="power_in"><link w="1" /></input></ConnectionPanel>'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("invalid power link wire #1:" in f for f in failures),
            f"Expected invalid power link failure, got {failures}",
        )

    def test_mutant_check_one_sided_box_pin(self) -> None:
        """A circuit-box pin wired on only one side (outside-only or inside-only) fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        dock_box = find_one(blocks, identifier="circuitbox", xy=(208, 424), label="Box F")

        # Outside-only: drop all inside <Wire> entries from signal_in0.
        inside_wire_re = re.compile(
            r'[ \t]*<Wire\b[^>]*>\r?\n'
            r'[ \t]*<From name="signal_in0" target="" />\r?\n'
            r'[ \t]*<To[^>]*/>\r?\n'
            r'[ \t]*</Wire>\r?\n',
        )
        box_outside_only, count = inside_wire_re.subn("", dock_box.text)
        self.assertGreaterEqual(count, 1)
        xml_outside_only = apply_replacements(
            self.built_xml, [(dock_box.start, dock_box.end, box_outside_only)]
        )
        failures_out, _ = check.check_xml(xml_outside_only, prefabs=self.prefabs)
        self.assertTrue(
            any("box pin 'signal_in0' has outside wire(s) but no inside <Wire>" in f for f in failures_out),
            f"Expected outside-only box pin failure, got {failures_out}",
        )

        # Inside-only: clear outside <link> on signal_out0.
        outside_pin_re = re.compile(
            r'(<output name="signal_out0">).*?(</output>)',
            re.S,
        )
        box_inside_only, count2 = outside_pin_re.subn(r"\1\2", dock_box.text, count=1)
        self.assertEqual(count2, 1)
        xml_inside_only = apply_replacements(
            self.built_xml, [(dock_box.start, dock_box.end, box_inside_only)]
        )
        failures_in, _ = check.check_xml(xml_inside_only, prefabs=self.prefabs)
        self.assertTrue(
            any("box pin 'signal_out0' has inside <Wire>(s) but no outside wire" in f for f in failures_in),
            f"Expected inside-only box pin failure, got {failures_in}",
        )

    def test_mutant_check_box_component_without_circuitboxcomponent_tag(self) -> None:
        """A contained box component lacking the `circuitboxcomponent` tag fails `check.py`."""
        blocks = iter_item_blocks(self.built_xml)
        and_546 = find_one(blocks, identifier="andcomponent", xy=(208, 424), label="dock AND")
        mutated = set_attr_in_tag(and_546.text, "Item", "identifier", "lamp")
        mutated_xml = apply_replacements(self.built_xml, [(and_546.start, and_546.end, mutated)])
        failures, _ = check.check_xml(mutated_xml, prefabs=self.prefabs)
        self.assertTrue(
            any("lacks circuitboxcomponent prefab tag" in f for f in failures),
            f"Expected missing circuitboxcomponent tag failure, got {failures}",
        )

    def test_mutant_check_unknown_wired_identifier(self) -> None:
        """A wired item with an unknown prefab identifier fails `check.py`."""
        xml = (
            '<Submarine name="Test">'
            '<Item identifier="redwire" ID="1" rect="0,0,16,16"><Wire /></Item>'
            '<Item identifier="nonexistent_device" ID="2" rect="16,0,16,16">'
            '<ConnectionPanel><input name="signal_in"><link w="1" /></input></ConnectionPanel>'
            "</Item>"
            '<Item identifier="notcomponent" ID="3" rect="32,0,16,16">'
            '<ConnectionPanel><output name="signal_out"><link w="1" /></output></ConnectionPanel>'
            "</Item>"
            "</Submarine>"
        )
        failures, _ = check.check_xml(xml, prefabs=self.prefabs)
        self.assertTrue(
            any("unknown prefab for wired item #2 nonexistent_device" in f for f in failures),
            f"Expected unknown wired prefab failure, got {failures}",
        )


if __name__ == "__main__":
    unittest.main()
