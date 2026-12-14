"""Mutation tests: intentionally break each fix (A-E) and prove tests catch it."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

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
    check_scenario_stealth_docked,
)
from tools import build
from tools import changegraph
from tools import check
from tools import sim
from tools import subfile
from tools.xmltext import (
    add_pin_link,
    apply_replacements,
    clone_item_block,
    detect_newline,
    find_one,
    find_wire_between,
    iter_item_blocks,
    remove_block_span,
    remove_pin_link,
    set_attr_in_tag,
)

BUILT_SUB = REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"


class TestMutations(unittest.TestCase):
    """Break each fix on the built XML in memory and assert the corresponding check fails."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load baseline, built XML, and prefabs once."""
        cls.base_xml = subfile.read_sub_bytes(
            subfile.git_show_bytes(build.BASE_REV, build.BASE_SUB_REL, REPO_ROOT)
        )
        cls.built_xml = subfile.read_sub(BUILT_SUB)
        cls.base_net = sim.extract_netlist(cls.base_xml)
        cls.prefabs = check.load_prefabs()

    def test_mutant_a_swap_subtract_inputs(self) -> None:
        """Swapping `Sb` signal_in1 and signal_in2 breaks undocked turbine command (scenario a)."""
        blocks = iter_item_blocks(self.built_xml)
        sb = find_one(blocks, identifier="subtractcomponent", xy=(304, 471), label="Sb")
        mutated_sb = (
            sb.text.replace('name="signal_in1"', 'name="__TMP__"', 1)
            .replace('name="signal_in2"', 'name="signal_in1"', 1)
            .replace('name="__TMP__"', 'name="signal_in2"', 1)
        )
        mutated_xml = apply_replacements(self.built_xml, [(sb.start, sb.end, mutated_sb)])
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

    def test_mutant_a_shore_threshold_zero(self) -> None:
        """Lowering memory `T` from 20 to 0 breaks dead-outpost 20% handback (scenario c)."""
        blocks = iter_item_blocks(self.built_xml)
        mem_t = find_one(blocks, identifier="memorycomponent", xy=(256, 487), label="T")
        mutated_t = set_attr_in_tag(mem_t.text, "MemoryComponent", "Value", "0")
        mutated_xml = apply_replacements(self.built_xml, [(mem_t.start, mem_t.end, mutated_t)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_c(mutated_net, seed=0)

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
        """Removing NOT `N` inhibition (wiring `B2.signal_in2` to `E` or constant '1') breaks scenario (f)."""
        blocks = iter_item_blocks(self.built_xml)
        not_n = find_one(blocks, identifier="notcomponent", xy=(-48, -184), label="N")
        # Break N by turning ContinuousOutput on and removing its signal_in from A so N always sends "1".
        shore_and = find_one(blocks, identifier="andcomponent", xy=(288, 487), label="A")
        w_a_n = find_wire_between(blocks, shore_and, "signal_out", not_n, "signal_in", label="A->N")
        mutated_and = remove_pin_link(shore_and.text, "signal_out", w_a_n.item_id)
        mutated_n = remove_pin_link(not_n.text, "signal_in", w_a_n.item_id)
        mutated_n = set_attr_in_tag(mutated_n, "NotComponent", "ContinuousOutput", "True")
        mutated_xml = apply_replacements(
            self.built_xml,
            [
                (shore_and.start, shore_and.end, mutated_and),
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
        relay = find_one(blocks, identifier="relaycomponent", xy=(-335, 56), label="battery relay")
        w_b2 = find_wire_between(blocks, b2, "signal_out", relay, "set_state", label="B2->relay")
        mutated_b2 = remove_pin_link(b2.text, "signal_out", w_b2.item_id)
        mutated_relay = remove_pin_link(relay.text, "set_state", w_b2.item_id)
        mutated_xml = apply_replacements(
            self.built_xml,
            [
                (b2.start, b2.end, mutated_b2),
                (relay.start, relay.end, mutated_relay),
            ],
        )
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_f(mutated_net, seed=0)

    def test_mutant_b_revert_e_to_signalcheck(self) -> None:
        """Reverting `E` from continuous NOT back to signalcheck breaks broken-reactor backup (scenario g)."""
        nl = detect_newline(self.built_xml)
        blocks = iter_item_blocks(self.built_xml)
        not_e = find_one(blocks, identifier="notcomponent", xy=(-64, -184), label="E")
        tpl_sc = find_one(blocks, identifier="signalcheckcomponent", xy=(-48, -168), label="sigcheck template")
        reactor = find_one(blocks, identifier="reactor1", label="reactor")
        b2 = find_one(blocks, identifier="andcomponent", xy=(-32, -184), label="B2")
        w_in = find_wire_between(blocks, reactor, "power_value_out", not_e, "signal_in", label="rx->E")
        w_out = find_wire_between(blocks, not_e, "signal_out", b2, "signal_in1", label="E->B2")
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
        reverted_e = add_pin_link(reverted_e, "signal_in", w_in.item_id, nl)
        reverted_e = add_pin_link(reverted_e, "signal_out", w_out.item_id, nl)
        mutated_xml = apply_replacements(self.built_xml, [(not_e.start, not_e.end, reverted_e)])
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_g(mutated_net, seed=0)

    def test_mutant_b_remove_off_and(self) -> None:
        """Removing AND `OFF` breaks docked round-start hold-off (scenario i)."""
        blocks = iter_item_blocks(self.built_xml)
        off_and = find_one(blocks, identifier="andcomponent", xy=(-16, -184), label="OFF")
        shore_and = find_one(blocks, identifier="andcomponent", xy=(288, 487), label="A")
        not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167), label="not-stealth NOT")
        relay = find_one(blocks, identifier="relaycomponent", xy=(-335, 56), label="battery relay")
        w_a_off = find_wire_between(blocks, shore_and, "signal_out", off_and, "signal_in1", label="A->OFF")
        w_ns_off = find_wire_between(blocks, not_stealth, "signal_out", off_and, "signal_in2", label="NS->OFF")
        w_off_relay = find_wire_between(blocks, off_and, "signal_out", relay, "set_state", label="OFF->relay")
        mutated_xml = apply_replacements(
            self.built_xml,
            [
                (shore_and.start, shore_and.end, remove_pin_link(shore_and.text, "signal_out", w_a_off.item_id)),
                (not_stealth.start, not_stealth.end, remove_pin_link(not_stealth.text, "signal_out", w_ns_off.item_id)),
                (relay.start, relay.end, remove_pin_link(relay.text, "set_state", w_off_relay.item_id)),
                remove_block_span(self.built_xml, off_and),
                remove_block_span(self.built_xml, w_a_off),
                remove_block_span(self.built_xml, w_ns_off),
                remove_block_span(self.built_xml, w_off_relay),
            ],
        )
        mutated_net = sim.extract_netlist(mutated_xml)
        with self.assertRaises(AssertionError):
            check_scenario_i(mutated_net, seed=None)

    def test_mutant_b_off_without_not_stealth(self) -> None:
        """Feeding `OFF.signal_in2` from `A` instead of not-stealth causes docked stealth flapping."""
        nl = detect_newline(self.built_xml)
        blocks = iter_item_blocks(self.built_xml)
        off_and = find_one(blocks, identifier="andcomponent", xy=(-16, -184), label="OFF")
        shore_and = find_one(blocks, identifier="andcomponent", xy=(288, 487), label="A")
        not_stealth = find_one(blocks, identifier="notcomponent", xy=(896, 167), label="not-stealth NOT")
        w_ns_off = find_wire_between(blocks, not_stealth, "signal_out", off_and, "signal_in2", label="NS->OFF")
        mutated_ns = remove_pin_link(not_stealth.text, "signal_out", w_ns_off.item_id)
        mutated_a = add_pin_link(shore_and.text, "signal_out", w_ns_off.item_id, nl)
        mutated_xml = apply_replacements(
            self.built_xml,
            [
                (not_stealth.start, not_stealth.end, mutated_ns),
                (shore_and.start, shore_and.end, mutated_a),
            ],
        )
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


if __name__ == "__main__":
    unittest.main()
