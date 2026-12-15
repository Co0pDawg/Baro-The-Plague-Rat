"""File-order + multi-seed (40 seeds) 60 fps simulation tests extracted from the built `.sub`."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import build
from tools import sim
from tools import subfile

BUILT_SUB = build.OUTPUT_SUB_PATH
SEEDS = tuple(range(40))
RUN_ORDERS: tuple[int | None, ...] = (None, *SEEDS)


def check_scenario_a(built_net: sim.Netlist, base_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (a): undocked commanded turbine equals load/100 as before."""
    load_kw = 1800.0
    built_samples = sim.run_scenario_undocked(built_net, seed=seed, load_kw=load_kw)
    base_samples = sim.run_scenario_undocked(base_net, seed=seed, load_kw=load_kw)
    built_cmd = built_samples[-1].reactor_commanded_turbine
    base_cmd = base_samples[-1].reactor_commanded_turbine
    assert built_cmd is not None and base_cmd is not None
    assert abs(built_cmd - (load_kw / 100.0)) < 1e-6, (seed, built_cmd)
    assert abs(built_cmd - base_cmd) < 1e-6, (seed, built_cmd, base_cmd)


def check_scenario_b(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (b): live outpost dock smooth handoff and bounded ramp draw."""
    samples = sim.run_scenario_dock_live(built_net, seed=seed, load_kw=1800.0)
    min_ratio = min(s.total_supply / s.grid_load for s in samples)
    assert min_ratio >= 0.95, f"seed={seed} min supply ratio {min_ratio:.4f} < 0.95"
    assert samples[-1].reactor_target_turbine == 0.0, (
        f"seed={seed} final reactor target {samples[-1].reactor_target_turbine}"
    )
    # Outpost draw never exceeds the battery's ramped recharge speed and never steps
    # by more than one 10% PowerContainer quantization step (400 kW on 4000 kW max).
    for i, s in enumerate(samples):
        assert s.outpost_draw <= s.shore_recharge_speed + 1e-6, (
            f"seed={seed} frame={i} draw {s.outpost_draw} > recharge_speed {s.shore_recharge_speed}"
        )
        if i > 0:
            step = s.outpost_draw - samples[i - 1].outpost_draw
            assert step <= 400.0 + 1e-6, f"seed={seed} frame={i} outpost draw step {step:.1f} > 400"
    # Backup battery relay must never switch on during a healthy shore-power handoff.
    assert not any("1" in s.backup_relay_signals for s in samples), (
        f"seed={seed} backup relay received '1' during shore handoff"
    )


def check_scenario_c(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (c): dead outpost dock falls back to full reactor load at <=20% charge."""
    load_kw = 1800.0
    samples = sim.run_scenario_dock_dead(built_net, seed=seed, load_kw=load_kw)
    below_90_dur = sim.max_consecutive_below(samples, 0.90)
    assert below_90_dur <= 10.0, f"seed={seed} supply <90% for {below_90_dur:.2f}s > 10s"
    assert samples[-1].shore_charge_pct <= 20.0, (
        f"seed={seed} shore charge {samples[-1].shore_charge_pct:.1f}% did not hit <=20%"
    )
    assert samples[-1].reactor_power >= load_kw - 1e-3, (
        f"seed={seed} reactor power {samples[-1].reactor_power:.1f} < {load_kw}"
    )

    # From the first frame where shore charge <= 20% plus 0.2 s, A must be "0"
    # and commanded turbine must equal load/100 on every later frame.
    first_low = next(
        (i for i, s in enumerate(samples) if s.shore_charge_pct <= 20.0),
        None,
    )
    assert first_low is not None, f"seed={seed} shore charge never reached <=20%"
    check_start = first_low + int(round(0.2 * sim.FPS))
    assert check_start < len(samples), f"seed={seed} no frames after <=20% + 0.2 s"
    expected_turbine = load_kw / 100.0
    for idx in range(check_start, len(samples)):
        frame = samples[idx]
        assert frame.shore_mode_a == "0", (
            f"seed={seed} frame={idx} (first_low={first_low}) shore_mode_a={frame.shore_mode_a!r} != '0'"
        )
        assert (
            frame.reactor_commanded_turbine is not None
            and abs(frame.reactor_commanded_turbine - expected_turbine) < 1e-6
        ), (
            f"seed={seed} frame={idx} commanded_turbine={frame.reactor_commanded_turbine} "
            f"!= {expected_turbine}"
        )


def check_scenario_d(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (d): hold-reactor switch on while docked never reduces reactor target.

    Allows at most one frame (5%/s * 1/60s = 0.0833%) of pre-existing dock-edge
    relay #1712 latency before asserting exact 18.0% steady hold throughout the ramp.
    """
    samples = sim.run_scenario_hold_switch(built_net, seed=seed, load_kw=1800.0)
    min_overall = min(s.reactor_target_turbine for s in samples)
    assert min_overall >= 18.0 - (5.0 / sim.FPS) - 1e-6, (
        f"seed={seed} reactor target dropped to {min_overall}"
    )
    # After 0.2 s dock transition, target and command stay at 18.0% through full 55 s ramp.
    settled = samples[int(0.2 * sim.FPS) :]
    min_settled = min(s.reactor_target_turbine for s in settled)
    assert min_settled >= 18.0 - 1e-6, f"seed={seed} settled reactor target dropped to {min_settled}"
    assert samples[-1].reactor_commanded_turbine == 18.0, (
        f"seed={seed} final commanded turbine {samples[-1].reactor_commanded_turbine}"
    )


def check_scenario_e(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (e): stealth sets turbine target to 0 and battery relay on."""
    samples = sim.run_scenario_stealth(built_net, seed=seed, load_kw=1800.0)
    assert samples[-1].reactor_commanded_turbine == 0.0, (
        f"seed={seed} stealth commanded turbine {samples[-1].reactor_commanded_turbine}"
    )
    assert samples[-1].reactor_target_turbine == 0.0, (
        f"seed={seed} stealth target turbine {samples[-1].reactor_target_turbine}"
    )
    assert samples[-1].backup_relay_on, f"seed={seed} stealth backup relay stayed off"


def check_scenario_stealth_docked(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert stealth while docked (hold switch off) never flaps the relay and ends on.

    In XML file order (`seed=None`), stealth_relay updates before OFF so not even the
    transition frame receives both '0' and '1'. Under shuffled update orders where OFF
    runs ahead of stealth_relay on frame 0, one switch-edge frame of TimeFrame=0 latency
    can occur before frame 1; no frame from frame 1 onward may receive both '0' and '1'.
    """
    samples = sim.run_scenario_stealth_docked(built_net, seed=seed, load_kw=1800.0)
    assert samples[-1].shore_mode_a == "1", (
        f"seed={seed} docked stealth expected shore_mode_a='1', got {samples[-1].shore_mode_a!r}"
    )
    start_idx = 0 if seed is None else 1
    for idx in range(start_idx, len(samples)):
        sigs = samples[idx].backup_relay_signals
        assert not ("0" in sigs and "1" in sigs), (
            f"seed={seed} frame={idx} backup relay flapped with signals={sigs}"
        )
    assert samples[-1].backup_relay_on, f"seed={seed} docked stealth backup relay ended off"
    # Verify PowerPriority.Relay (3) supplies remaining load ahead of PowerPriority.Battery (5).
    remaining = samples[-1].grid_load - samples[-1].reactor_power
    assert samples[-1].backup_battery_power >= remaining - 1e-3, (
        f"seed={seed} expected backup relay (priority 3) to carry remaining {remaining:.3f} kW, "
        f"got {samples[-1].backup_battery_power:.3f}"
    )
    assert samples[-1].shore_battery_power <= 1e-6, (
        f"seed={seed} expected shore battery (priority 5) at 0 kW behind backup relay, got {samples[-1].shore_battery_power:.3f}"
    )


def check_scenario_f(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (f): backup battery relay signals in dead, alive, and shore modes."""
    dead_undock = sim.run_scenario_backup_battery(
        built_net, seed=seed, reactor_alive=False, docked=False
    )
    assert "1" in dead_undock[-1].backup_relay_signals, (
        f"seed={seed} dead undocked relay signals={dead_undock[-1].backup_relay_signals}"
    )
    assert dead_undock[-1].backup_relay_on, f"seed={seed} dead undocked relay stayed off"

    alive_undock = sim.run_scenario_backup_battery(
        built_net, seed=seed, reactor_alive=True, docked=False
    )
    assert "0" in alive_undock[-1].backup_relay_signals, (
        f"seed={seed} alive undocked relay signals={alive_undock[-1].backup_relay_signals}"
    )
    assert not alive_undock[-1].backup_relay_on, f"seed={seed} alive undocked relay stayed on"

    shore_a1 = sim.run_scenario_backup_battery(
        built_net, seed=seed, reactor_alive=False, docked=True, outpost_live=True
    )
    assert shore_a1[-1].shore_mode_a == "1", f"seed={seed} shore mode A={shore_a1[-1].shore_mode_a!r}"
    assert not any("1" in s.backup_relay_signals for s in shore_a1), (
        f"seed={seed} shore mode A=1 sent '1' to backup relay"
    )
    assert not shore_a1[-1].backup_relay_on, f"seed={seed} shore mode A=1 switched backup relay on"


def check_scenario_g(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (g): broken reactor triggers backup relay within 0.2 s and keeps >=90% supply."""
    load_kw = 1800.0
    samples = sim.run_scenario_reactor_breaks(built_net, seed=seed, load_kw=load_kw)
    window = int(round(0.2 * sim.FPS))
    first_on = next(
        (i for i in range(min(window + 1, len(samples))) if "1" in samples[i].backup_relay_signals),
        None,
    )
    assert first_on is not None, (
        f"seed={seed} backup relay did not receive '1' within 0.2 s after reactor broke"
    )
    # Power grid resolves before signal updates each frame, so backup power appears on first_on + 1.
    supply_start = first_on + 1
    assert supply_start <= window, (
        f"seed={seed} backup supply started at frame {supply_start} > {window}"
    )
    for idx in range(supply_start, len(samples)):
        frame = samples[idx]
        ratio = frame.total_supply / frame.grid_load
        assert ratio >= 0.90, (
            f"seed={seed} frame={idx} supply ratio {ratio:.4f} < 0.90 after reactor broke"
        )
        assert frame.backup_relay_on, f"seed={seed} frame={idx} backup relay turned off while reactor broken"


def check_scenario_h(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (h): 70 s on shore power then outpost outage recovers cleanly."""
    load_kw = 1800.0
    samples = sim.run_scenario_outpost_power_loss(built_net, seed=seed, load_kw=load_kw)
    total_low_s = sim.total_below(samples, 0.90)
    assert total_low_s <= 10.0, (
        f"seed={seed} total supply <90% duration {total_low_s:.2f}s > 10.0s"
    )
    assert samples[-1].reactor_power >= load_kw - 1e-3, (
        f"seed={seed} final reactor power {samples[-1].reactor_power:.1f} < {load_kw}"
    )


def check_scenario_i(built_net: sim.Netlist, seed: int | None, backup_saved_on: bool = False) -> None:
    """Assert scenario (i): round start docked holds backup relay off from 0.5 s for 120 s."""
    samples = sim.run_scenario_round_start_docked(
        built_net, seed=seed, load_kw=1800.0, backup_saved_on=backup_saved_on
    )
    start_idx = int(round(0.5 * sim.FPS))
    assert len(samples) - start_idx >= int(round(120.0 * sim.FPS)), (
        f"seed={seed} fewer than 120 s of frames after 0.5 s"
    )
    for idx in range(start_idx, len(samples)):
        assert not samples[idx].backup_relay_on, (
            f"seed={seed} frame={idx} (t={samples[idx].time:.2f}s) backup relay was ON while docked"
        )
    assert samples[-1].backup_battery_power <= 1e-6, (
        f"seed={seed} backup batteries supplied {samples[-1].backup_battery_power:.1f} kW while docked"
    )
    assert samples[-1].shore_battery_power >= 1800.0 - 1e-3, (
        f"seed={seed} shore battery supplied {samples[-1].shore_battery_power:.1f} kW < 1800"
    )


def check_scenario_j(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (j): docking with broken reactor turns backups off within 0.5 s of A=1."""
    samples = sim.run_scenario_dock_reactor_broken(built_net, seed=seed, load_kw=1800.0)
    first_a1 = next((i for i, f in enumerate(samples) if f.shore_mode_a == "1"), None)
    assert first_a1 is not None, f"seed={seed} shore mode A never became '1' after docking"
    switches = [
        i for i in range(first_a1 + 5, len(samples))
        if samples[i].shore_mode_a != samples[i - 1].shore_mode_a
    ]
    gaps = [b - a for a, b in zip(switches, switches[1:])]
    assert min(gaps, default=sim.FPS) >= sim.FPS, f"seed={seed} shore mode flickered: {gaps}"
    window = int(round(0.5 * sim.FPS))
    check_end = min(first_a1 + window + 1, len(samples))
    first_off = next(
        (i for i in range(first_a1, check_end) if not samples[i].backup_relay_on),
        None,
    )
    assert first_off is not None, (
        f"seed={seed} backup relay did not turn off within 0.5 s of A='1' (first_a1={first_a1})"
    )
    assert not samples[first_a1 + window].backup_relay_on, (
        f"seed={seed} backup relay was ON at 0.5 s after A='1'"
    )
    total_low_s = sim.total_below(samples, 0.90)
    assert total_low_s <= 10.0, (
        f"seed={seed} total supply <90% duration {total_low_s:.2f}s > 10.0s"
    )
    assert not samples[-1].backup_relay_on, (
        f"seed={seed} backup relay ended ON after shore power stabilized"
    )


def check_scenario_k(built_net: sim.Netlist, seed: int | None) -> None:
    """Assert scenario (k): undock after 60 s live dock clears shore mode and restores turbine."""
    load_kw = 1800.0
    expected_turbine = load_kw / 100.0
    samples, undock_frame = sim.run_scenario_undock_after_handoff(
        built_net, seed=seed, load_kw=load_kw
    )
    min_ratio = min(s.total_supply / s.grid_load for s in samples)
    assert min_ratio >= 0.95, f"seed={seed} min supply ratio {min_ratio:.4f} < 0.95"

    shore_deadline = undock_frame + int(round(1.0 * sim.FPS))
    assert shore_deadline < len(samples), f"seed={seed} insufficient frames after undock"
    for idx in range(shore_deadline, len(samples)):
        assert samples[idx].shore_mode_a == "0", (
            f"seed={seed} frame={idx} shore_mode_a={samples[idx].shore_mode_a!r} != '0' after undock"
        )

    turbine_deadline = undock_frame + int(round(5.0 * sim.FPS))
    assert turbine_deadline < len(samples), f"seed={seed} insufficient frames for turbine check"
    for idx in range(turbine_deadline, len(samples)):
        cmd = samples[idx].reactor_commanded_turbine
        assert cmd is not None and abs(cmd - expected_turbine) < 1e-6, (
            f"seed={seed} frame={idx} commanded_turbine={cmd} != {expected_turbine} after undock"
        )


def check_scenario_l(
    built_net: sim.Netlist,
    seed: int | None,
    outpost_supply_kw: float = 900.0,
    seconds: float = 100.0,
) -> None:
    """Assert scenario (l): a weak outpost causes one handback, cleared by undocking."""
    load_kw = 1800.0
    weak, redocked = sim.run_scenario_dock_weak(
        built_net, seed=seed, load_kw=load_kw, outpost_supply_kw=outpost_supply_kw, seconds=seconds
    )
    start = sim.FPS  # skip the first second, while shore mode switches on
    modes = [s.shore_mode_a for s in weak[start:]]
    assert modes[0] == "1", f"seed={seed} shore mode never engaged"
    assert modes[-1] == "0", f"seed={seed} reactor never took the load back"
    switches = sum(a != b for a, b in zip(modes, modes[1:]))
    assert switches == 1, f"seed={seed} shore mode switched {switches} times, expected 1"
    low_s = sim.total_below(weak, 0.90)
    assert low_s == 0.0, f"seed={seed} supply <90% for {low_s:.2f}s"
    assert weak[-1].reactor_power >= load_kw - 1e-3, f"seed={seed} reactor not at full load"
    assert redocked[-1].shore_mode_a == "1", f"seed={seed} undocking did not clear the lockout"


def check_scenario_m(
    built_net: sim.Netlist,
    seed: int | None,
    charge_pct: float,
    *,
    dead_outpost_first: bool = False,
    round_start: bool = False,
) -> None:
    """Assert scenario (m): a live outpost takes the load once and keeps it, at any charge."""
    samples = sim.run_scenario_dock_live_at_charge(
        built_net,
        seed,
        charge_pct,
        dead_outpost_first=dead_outpost_first,
        round_start=round_start,
    )
    modes = [s.shore_mode_a for s in samples[5:]]
    case = f"seed={seed} charge={charge_pct} dead_first={dead_outpost_first} start={round_start}"
    assert modes[-1] == "1", f"{case}: shore power never took the load"
    assert sum(a != b for a, b in zip(modes, modes[1:])) <= 1, f"{case}: shore mode switched back"
    assert samples[-1].reactor_target_turbine == 0.0, f"{case}: reactor did not ramp down"
    assert sim.total_below(samples, 0.90) == 0.0, f"{case}: supply fell below 90%"


class TestSimulator(unittest.TestCase):
    """Run all simulation scenarios in XML file order plus 40 shuffled update-order seeds."""

    @classmethod
    def setUpClass(cls) -> None:
        """Extract netlists once from the real built and unmodified `.sub` files."""
        base_xml = subfile.read_sub(build.BASE_SUB_PATH)
        built_xml = subfile.read_sub(BUILT_SUB)
        cls.base_net = sim.extract_netlist(base_xml)
        cls.built_net = sim.extract_netlist(built_xml)

    def test_scenario_a_undocked_file_order_and_40_seeds(self) -> None:
        """(a) Undocked commanded turbine equals load/100 in file order + 40 seeds."""
        for seed in RUN_ORDERS:
            check_scenario_a(self.built_net, self.base_net, seed)

    def test_scenario_b_dock_live_file_order_and_40_seeds(self) -> None:
        """(b) Live outpost dock maintains >=95% supply, reaches target 0, bounded draw."""
        for seed in RUN_ORDERS:
            check_scenario_b(self.built_net, seed)

    def test_scenario_c_dock_dead_file_order_and_40_seeds(self) -> None:
        """(c) Dead outpost dock hands back full load at <=20% shore charge."""
        for seed in RUN_ORDERS:
            check_scenario_c(self.built_net, seed)

    def test_scenario_d_hold_switch_file_order_and_40_seeds(self) -> None:
        """(d) Hold-reactor switch on while docked never reduces reactor target."""
        for seed in RUN_ORDERS:
            check_scenario_d(self.built_net, seed)

    def test_scenario_e_stealth_file_order_and_40_seeds(self) -> None:
        """(e) Stealth drives turbine target to 0 and switches backup batteries on."""
        for seed in RUN_ORDERS:
            check_scenario_e(self.built_net, seed)

    def test_scenario_e_stealth_docked_file_order_and_40_seeds(self) -> None:
        """Stealth while docked (hold switch off) never flaps the relay and ends on."""
        for seed in RUN_ORDERS:
            check_scenario_stealth_docked(self.built_net, seed)

    def test_scenario_f_backup_battery_file_order_and_40_seeds(self) -> None:
        """(f) Backup battery relay receives '1' when dead, '0' when alive, no '1' in shore mode."""
        for seed in RUN_ORDERS:
            check_scenario_f(self.built_net, seed)

    def test_scenario_g_reactor_breaks_file_order_and_40_seeds(self) -> None:
        """(g) Broken reactor switches backup batteries on within 0.2 s and holds >=90% supply."""
        for seed in RUN_ORDERS:
            check_scenario_g(self.built_net, seed)

    def test_scenario_h_outpost_power_loss_file_order_and_40_seeds(self) -> None:
        """(h) Outpost power loss after 70 s docked stays <90% for <=10 s total and reactor recovers."""
        for seed in RUN_ORDERS:
            check_scenario_h(self.built_net, seed)

    def test_scenario_i_round_start_docked_file_order_and_40_seeds(self) -> None:
        """(i) Round start docked holds backup relay off from 0.5 s for 120 s in file order + 40 seeds."""
        for seed in RUN_ORDERS:
            check_scenario_i(self.built_net, seed)

    def test_scenario_i_round_start_docked_relay_saved_on(self) -> None:
        """(i) with the backup relay saved on, as the sub file ships it: off from 0.5 s for 120 s."""
        for seed in RUN_ORDERS:
            check_scenario_i(self.built_net, seed, backup_saved_on=True)

    def test_scenario_j_dock_reactor_broken_file_order_and_40_seeds(self) -> None:
        """(j) Docking with broken reactor switches backups off within 0.5 s of A=1 and holds >=90% supply."""
        for seed in RUN_ORDERS:
            check_scenario_j(self.built_net, seed)

    def test_scenario_k_undock_after_handoff_file_order_and_40_seeds(self) -> None:
        """(k) Undocking after 60 s live dock clears shore mode <=1 s, turbine <=5 s, supply >=95%."""
        for seed in RUN_ORDERS:
            check_scenario_k(self.built_net, seed)

    def test_scenario_l_weak_outpost_file_order_and_40_seeds(self) -> None:
        """(l) An outpost below the sub's load causes one handback, not a cycle."""
        for seed in RUN_ORDERS:
            check_scenario_l(self.built_net, seed)

    def test_scenario_l_weak_outpost_supply_range(self) -> None:
        """(l) The single handback holds from a very weak to a nearly sufficient outpost."""
        for supply_kw in (100.0, 300.0, 1500.0, 1790.0):
            for seed in (None, 0, 1, 2):
                with self.subTest(supply_kw=supply_kw, seed=seed):
                    check_scenario_l(
                        self.built_net, seed, outpost_supply_kw=supply_kw, seconds=130.0
                    )

    def test_scenario_m_live_outpost_at_low_charge(self) -> None:
        """(m) A live outpost takes over whatever the shore battery's charge on arrival."""
        for charge_pct in (0.0, 15.0, 20.0, 25.0, 60.0):
            for round_start in (False, True):
                for seed in (None, 0, 1, 2):
                    check_scenario_m(self.built_net, seed, charge_pct, round_start=round_start)

    def test_scenario_m_live_outpost_after_dead_one(self) -> None:
        """(m) A dead outpost's handback does not block the next, live outpost."""
        for seed in RUN_ORDERS:
            check_scenario_m(self.built_net, seed, 100.0, dead_outpost_first=True)


if __name__ == "__main__":
    unittest.main()
