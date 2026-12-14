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
from tools.changegraph import AttrChange, ChangeGraph

BUILT_SUB = REPO_ROOT / "The Plague Rat - H&H Updated" / "The Plague Rat - H&H Updated.sub"

EXPECTED_CHANGEGRAPH = ChangeGraph(
    root_attr_changes=(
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
)


class TestChangeGraph(unittest.TestCase):
    """Assert the diff between git `161c3e0` and the built `.sub` equals Fixes A-E exactly."""

    def test_exact_changegraph(self) -> None:
        """Any extra, missing, or altered item/attribute/connection fails."""
        base_xml = subfile.read_sub_bytes(
            subfile.git_show_bytes(build.BASE_REV, build.BASE_SUB_REL, REPO_ROOT)
        )
        built_xml = subfile.read_sub(BUILT_SUB)
        actual = changegraph.compute_changegraph(base_xml, built_xml)
        self.assertEqual(actual, EXPECTED_CHANGEGRAPH)


if __name__ == "__main__":
    unittest.main()
