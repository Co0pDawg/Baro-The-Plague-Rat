"""Exact change-graph verification for Fixes A-E against the unmodified sub."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build
from tools import changegraph
from tools import subfile
from tools.changegraph import AttrChange, ChangeGraph, CircuitBoxSummary

BUILT_SUB = build.OUTPUT_SUB_PATH

EXPECTED_CHANGEGRAPH = ChangeGraph(
    root_attr_changes=(
        AttrChange(
            subject="Submarine",
            attr="checkval",
            old="1302372292",
            new="1133137984",
        ),
        AttrChange(
            subject="Submarine",
            attr="name",
            old="The Plague Rat 2.9.4",
            new="The Plague Rat - H&H Updated",
        ),
    ),
    added_items=(
        "andcomponent@-16,-184",
        "andcomponent@-32,-184",
        "andcomponent@288,487",
        "greatercomponent@272,487",
        "memorycomponent@256,471",
        "memorycomponent@256,487",
        "multiplycomponent@272,471",
        "multiplycomponent@288,471",
        "notcomponent@-48,-184",
        "notcomponent@-64,-184",
        "pipeweakpoint2_water@-480,40",
        "pipeweakpoint2_water@720,40",
        "subtractcomponent@304,471",
        "valve@-688,-72",
        "valve@1056,-72",
    ),
    removed_items=("button@913,129", "signalcheckcomponent@544,-72"),
    item_attr_changes=(
        AttrChange("motiondetector@-1136,167", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@-256,-183", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@-448,167", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@-848,-57", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@1120,167", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@352,167", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@48,-57", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@704,-89", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("motiondetector@896,-57", "MotionSensor.IgnoreDead", "False", "True"),
        AttrChange("pump@-623,-249", "linked", "", "1776"),
        AttrChange("pump@1169,-249", "linked", "", "1774"),
        AttrChange("relaycomponent@-168,167", "RelayComponent.MaxPower", "1000", "3000"),
        AttrChange("relaycomponent@-239,167", "RelayComponent.MaxPower", "2000", "2600"),
        AttrChange("supercapacitor@154,38", "PowerContainer.RechargeSpeed", "0", "1000"),
        AttrChange("supercapacitor@250,38", "PowerContainer.RechargeSpeed", "0", "1000"),
        AttrChange("supercapacitor@59,38", "PowerContainer.RechargeSpeed", "0", "1000"),
        AttrChange("vent@-255,-200", "linked", "19,2", "2"),
        AttrChange("xorcomponent@240,454", "XorComponent.FalseOutput", "1", "0"),
        AttrChange("xorcomponent@240,454", "XorComponent.Output", "0", "1"),
    ),
    removed_connections=(
        ("addercomponent@544,-40.signal_out", "signalcheckcomponent@544,-72.signal_in"),
        ("button@913,129.signal_out", "relaycomponent@-335,56.toggle"),
        ("dividecomponent@0,-136.signal_in1", "reactor1@-309,-31.load_value_out"),
        ("multiplycomponent@16,-152.signal_in2", "xorcomponent@240,454.signal_out"),
    ),
    added_connections=(
        ("andcomponent@-16,-184.signal_in1", "andcomponent@288,487.signal_out"),
        ("andcomponent@-16,-184.signal_in2", "notcomponent@896,167.signal_out"),
        ("andcomponent@-16,-184.signal_out", "relaycomponent@-335,56.set_state"),
        ("andcomponent@-32,-184.signal_in1", "notcomponent@-64,-184.signal_out"),
        ("andcomponent@-32,-184.signal_in2", "notcomponent@-48,-184.signal_out"),
        ("andcomponent@-32,-184.signal_out", "relaycomponent@-335,56.set_state"),
        ("andcomponent@288,487.signal_in1", "xorcomponent@240,454.signal_out"),
        ("andcomponent@288,487.signal_in2", "greatercomponent@272,487.signal_out"),
        ("andcomponent@288,487.signal_out", "multiplycomponent@288,471.signal_in2"),
        ("andcomponent@288,487.signal_out", "notcomponent@-48,-184.signal_in"),
        ("dividecomponent@0,-136.signal_in1", "subtractcomponent@304,471.signal_out"),
        ("greatercomponent@272,487.signal_in1", "shuttlebattery@224,568.charge_%"),
        ("greatercomponent@272,487.signal_in2", "memorycomponent@256,487.signal_out"),
        ("memorycomponent@208,487.signal_out", "multiplycomponent@272,471.signal_in1"),
        ("memorycomponent@256,471.signal_out", "multiplycomponent@272,471.signal_in2"),
        ("multiplycomponent@16,-152.signal_in2", "notcomponent@896,167.signal_out"),
        ("multiplycomponent@272,471.signal_out", "multiplycomponent@288,471.signal_in1"),
        ("multiplycomponent@288,471.signal_out", "subtractcomponent@304,471.signal_in2"),
        ("notcomponent@-64,-184.signal_in", "reactor1@-309,-31.power_value_out"),
        ("reactor1@-309,-31.load_value_out", "subtractcomponent@304,471.signal_in1"),
    ),
    removed_links=(
        ("vent@-255,-200", "periscope@-259,-201"),
    ),
    added_links=(
        ("pipeweakpoint2_water@-480,40", "valve@-688,-72"),
        ("pipeweakpoint2_water@720,40", "valve@1056,-72"),
        ("pump@-623,-249", "valve@-688,-72"),
        ("pump@1169,-249", "valve@1056,-72"),
        ("valve@-688,-72", "pipeweakpoint2_water@-480,40"),
        ("valve@-688,-72", "pump@-623,-249"),
        ("valve@1056,-72", "pipeweakpoint2_water@720,40"),
        ("valve@1056,-72", "pump@1169,-249"),
    ),
    circuit_boxes=(
        CircuitBoxSummary(
            name="Backup power and stealth",
            position="-64,-168",
            parts=(
                "andcomponent@-16,-184",
                "andcomponent@-32,-184",
                "andcomponent@-64,-168",
                "memorycomponent@16,215",
                "multiplycomponent@-1168,-72",
                "multiplycomponent@16,200",
                "notcomponent@-48,-184",
                "notcomponent@-64,-184",
                "notcomponent@896,167",
                "signalcheckcomponent@-1136,-73",
                "signalcheckcomponent@-320,56",
                "signalcheckcomponent@-48,-168",
            ),
            inputs=(
                ("signal_in0", "Reactor power"),
                ("signal_in1", "Stealth state"),
                ("signal_in2", "Shore active"),
                ("signal_in3", "Nav thrust X"),
            ),
            outputs=(
                ("signal_out0", "Not stealth"),
                ("signal_out1", "Backup relay"),
                ("signal_out2", "Aux batt rate"),
                ("signal_out3", "Engine force"),
            ),
        ),
        CircuitBoxSummary(
            name="Battery charge rate",
            position="416,-72",
            parts=(
                "addercomponent@272,-72",
                "addercomponent@288,-72",
                "addercomponent@304,-72",
                "addercomponent@320,-72",
                "addercomponent@416,-72",
                "concatcomponent@369,-71",
                "dividecomponent@336,-72",
                "memorycomponent@336,-56",
                "memorycomponent@369,-56",
                "memorycomponent@384,-57",
                "memorycomponent@416,-57",
                "multiplycomponent@384,-72",
                "roundcomponent@353,-71",
            ),
            inputs=(
                ("signal_in0", "Batt 1 charge %"),
                ("signal_in1", "Batt 2 charge %"),
                ("signal_in2", "Batt 3 charge %"),
                ("signal_in3", "Batt 4 charge %"),
                ("signal_in4", "Batt 5 charge %"),
            ),
            outputs=(
                ("signal_out0", "Charge % text"),
                ("signal_out1", "Batt charge rate"),
            ),
        ),
        CircuitBoxSummary(
            name="Battery monitor",
            position="592,-40",
            parts=(
                "addercomponent@496,-40",
                "addercomponent@512,-40",
                "addercomponent@528,-40",
                "addercomponent@544,-40",
                "concatcomponent@624,-72",
                "concatcomponent@640,-72",
                "concatcomponent@672,-72",
                "delaycomponent@544,-57",
                "delaycomponent@720,-41",
                "dividecomponent@576,-40",
                "dividecomponent@608,-40",
                "dividecomponent@656,-57",
                "floorcomponent@608,-56",
                "floorcomponent@640,-56",
                "floorcomponent@672,-56",
                "memorycomponent@592,-57",
                "memorycomponent@624,-40",
                "memorycomponent@624,-57",
                "memorycomponent@656,-41",
                "memorycomponent@720,-57",
                "modulocomponent@640,-40",
                "modulocomponent@672,-40",
                "multiplycomponent@592,-40",
                "notcomponent@-352,56",
                "notcomponent@720,-72",
                "notcomponent@816,-56",
                "relaycomponent@704,-57",
                "relaycomponent@736,-57",
                "relaycomponent@800,-56",
                "relaycomponent@832,-56",
                "signalcheckcomponent@-304,56",
                "subtractcomponent@560,-40",
            ),
            inputs=(
                ("signal_in0", "Batt 1 charge"),
                ("signal_in1", "Batt 2 charge"),
                ("signal_in2", "Batt 3 charge"),
                ("signal_in3", "Batt 4 charge"),
                ("signal_in4", "Batt 5 charge"),
                ("signal_in5", "Backup state"),
                ("signal_in6", "Charge % text"),
            ),
            outputs=(
                ("signal_out0", "Charge relay"),
                ("signal_out1", "Status text"),
                ("signal_out2", "Monitor text"),
            ),
        ),
        CircuitBoxSummary(
            name="Docking hatch",
            position="208,424",
            parts=(
                "andcomponent@208,424",
                "andcomponent@224,440",
                "delaycomponent@192,424",
                "delaycomponent@193,440",
                "notcomponent@208,440",
            ),
            inputs=(
                ("signal_in0", "Toggle docking"),
                ("signal_in1", "Dock state"),
            ),
            outputs=(
                ("signal_out0", "Dock set state"),
                ("signal_out1", "Hatch set state"),
            ),
        ),
        CircuitBoxSummary(
            name="Periscope cameras",
            position="832,216",
            parts=(
                "greatercomponent@816,215",
                "greatercomponent@849,215",
                "memorycomponent@816,199",
                "memorycomponent@848,199",
                "orcomponent@816,232",
                "orcomponent@849,232",
                "relaycomponent@800,215",
                "relaycomponent@865,215",
                "sincomponent@832,216",
            ),
            inputs=(("signal_in0", "Periscope pos"),),
            outputs=(
                ("signal_out0", "Lower camera"),
                ("signal_out1", "Upper camera"),
            ),
        ),
        CircuitBoxSummary(
            name="Reactor control",
            position="16,-152",
            parts=(
                "addercomponent@240,487",
                "andcomponent@288,487",
                "dividecomponent@0,-136",
                "dividecomponent@0,-152",
                "greatercomponent@272,487",
                "memorycomponent@-15,-136",
                "memorycomponent@-15,-169",
                "memorycomponent@208,487",
                "memorycomponent@256,471",
                "memorycomponent@256,487",
                "multiplycomponent@0,-169",
                "multiplycomponent@16,-152",
                "multiplycomponent@17,-136",
                "multiplycomponent@224,487",
                "multiplycomponent@272,471",
                "multiplycomponent@288,471",
                "oscillator@240,503",
                "relaycomponent@224,455",
                "signalcheckcomponent@-32,-169",
                "subtractcomponent@304,471",
                "xorcomponent@240,454",
            ),
            inputs=(
                ("signal_in0", "Reactor load"),
                ("signal_in1", "Reactor fuel"),
                ("signal_in2", "Meltdown warn"),
                ("signal_in3", "Not stealth"),
                ("signal_in4", "Docked"),
                ("signal_in5", "Hold reactor"),
                ("signal_in6", "Shore charge %"),
            ),
            outputs=(
                ("signal_out0", "Turbine target"),
                ("signal_out1", "Fission target"),
                ("signal_out2", "Shutdown"),
                ("signal_out3", "Shore rate"),
                ("signal_out4", "Shore active"),
            ),
        ),
    ),
)


class TestChangeGraph(unittest.TestCase):
    """Assert the diff between tracked `base/` and the built `.sub` equals Fixes A-E exactly."""

    def test_exact_changegraph(self) -> None:
        """Any extra, missing, or altered item/attribute/connection fails."""
        base_xml = subfile.read_sub(build.BASE_SUB_PATH)
        built_xml = subfile.read_sub(BUILT_SUB)
        actual = changegraph.compute_changegraph(base_xml, built_xml)
        self.assertEqual(actual, EXPECTED_CHANGEGRAPH)


if __name__ == "__main__":
    unittest.main()
