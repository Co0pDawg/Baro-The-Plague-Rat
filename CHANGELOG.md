# Changelog

All changes to *The Plague Rat - H&H Updated* are applied programmatically via `python -I tools/build.py` from the unmodified upstream submarine in `base/The Plague Rat 2.9.4.sub`.

## Unreleased

### Fixed
- **Shore power handoff (`tools/fixes/shore_power.py`):**
  - Inverted the docking XOR (`240,454`) outputs (`Output="1"`, `FalseOutput="0"`) and routed it into a new hidden charge-gated shore-mode AND (`A`), feeding a ramp-scaled subtract chain (`G`, `A`, `K`, `M1`, `M2`, `Sb`) ahead of the reactor load divider.
  - Replaced the XOR feed on the turbine multiply (`16,-152`) with the existing stealth NOT (`896,167`).
  - The reactor now tapers down smoothly (`max(load - 36 * ramp%, 0) / 100`) while docked with the hold-reactor switch off, and resumes full load automatically at an unpowered outpost once shore charge drops to 20 %.
  - Shore power now takes over once the shore battery is above 95 % charge, which takes seconds at a working outpost. After a handback at 20 % the reactor keeps the load until the sub undocks, so an outpost that supplies less than the sub's load no longer makes it shed and retake the load every few seconds. With a broken or switched-off reactor there is no lockout: shore power takes over again as soon as the battery has recharged. An EMP that drains the shore battery while docked also counts as a handback, so undock and dock again to return to shore power.
- **Backup battery auto-enable (`tools/fixes/backup_battery.py`):**
  - Added visible continuous `not` (`E`, `ContinuousOutput="True"`), `not` (`N`), `and` (`B2`), and `and` (`OFF`, `Output="0"`, `FalseOutput=""`) components next to the battery logic (`-64..-16, -184`) wired to the battery output relay (`-335,56`) `set_state`.
  - Backup batteries switch on automatically when reactor output is zero or the reactor is broken (condition 0, which stops emitting `power_value_out`), and are held off by `OFF` while shore power is supplying (`A = 1`) outside stealth. Because `OFF` and `B2` continuously drive `set_state` alongside the existing reactor-running and stealth logic, the bridge BAT button would be overridden in every state, so it is removed (`tools/fixes/bat_indicator.py`): the button at `913,129` and its wire to the relay's `toggle` are gone, and the LED at `916,129` (set from the relay's `state_out`) and the BAT ON/OFF text display remain as the indicator.
- **Gun power and relay limits (`tools/fixes/gun_power.py`):**
  - Set `RechargeSpeed` from `0` to `1000` on all three weapon supercapacitors.
  - Raised `MaxPower` on the supercapacitor relay (`-168,167`) from `1000` to `3000` and on the machines relay (`-239,167`) from `2000` to `2600`.
- **Submarine tidy-ups (`tools/fixes/tidy.py`):**
  - Set `IgnoreDead="True"` on the nine motion detectors feeding automatic doors.
  - Fixed the vent at `-255,-200` (`linked="19,2"` -> `linked="2"`).
  - Removed the unused signal check component at `544,-72` along with its incoming wire and `<link>` entry on the battery charge adder (`544,-40`).
- **Ballast pipe valves and weak points (`tools/fixes/pipe_valves.py`):**
  - Added a `valve` inside each ballast tank (`1056,-72,64,32` right, `-688,-72,64,32` left) and a `pipeweakpoint2_water` above it (`720,40,24,32` right in command room over the bunks, `-480,40,24,32` left in engineering over a cabinet), cloned from vanilla `WeakPipeHorizontal.xml` with `Rotation="0"`.
  - Linked each valve, weak point, and ballast pump (`1169,-249` and `-623,-249`) in both directions, matching vanilla Orca linking; left the bilge pump (`-1088,-200`) untouched.

### Changed
- **Circuit boxes (`tools/fixes/circuit_boxes.py`):** Folded 99 loose logic components into six unlocked circuit boxes with labelled inputs and outputs and identical flattened signal behaviour: **Reactor control** (`16,-152`, 28 parts) and **Backup power and stealth** (`-64,-168`, 12 parts) in engineering, **Battery charge rate** (`416,-72`, 13 parts) and **Battery monitor** (`592,-40`, 32 parts) mid-ship, **Periscope cameras** (`832,216`, 9 parts) on the bridge, and **Docking hatch** (`208,424`, 5 parts) by the upper docking hatch. Power-carrying relays, door AND gates, and the stealth latch remain loose.
- **Clean wire runs (`tools/fixes/wire_routes.py`):** Re-routed the 46 wires that were added or moved so they follow the original author's wiring channels (read from the `base/` sub), with only horizontal and vertical segments and short stubs to parts. Before, most cut diagonally across the sub to a circuit box. Only the `nodes` routes changed; the author's own routes are untouched.
- Renamed the submarine file to `The Plague Rat - H&H Updated.sub`, updated its `<Submarine name>` attribute to `The Plague Rat - H&H Updated`, and updated `filelist.xml`.
- Added deterministic build, integrity/prefab checker, change graph, 60 fps wiring simulator, and unit/mutation test suite under `tools/` and `tests/`.
