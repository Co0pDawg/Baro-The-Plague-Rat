# Baro-The-Plague-Rat

**This is not my original work.** The Plague Rat is a Barotrauma submarine by
[Doge the biologist](https://steamcommunity.com/profiles/76561198216900915), published as
[The Plague Rat](https://steamcommunity.com/sharedfiles/filedetails/?id=2599040776) on the Steam Workshop. All original
art and design are theirs; removed on request.

This repo holds my modified copy, brought up to date for the current game, with fixes to its wiring and logic. It isn't
published on the Workshop.

## Install

Copy `The Plague Rat - H&H Updated/` into `Barotrauma/LocalMods/` and enable it. Don't enable it together with the
original Workshop item.

## Changes

See [CHANGELOG.md](CHANGELOG.md) for the full list of scripted wiring and configuration fixes applied to the original submarine:

- **Shore power handoff:** Replaces the instant docking reactor cut-off with a charge-gated ramp handoff so the reactor tapers off as the shore battery ramps up and takes back full load at an unpowered outpost. Shore power takes over once the shore battery is nearly full. If the battery then falls to 20 % the reactor takes the load back once and keeps it until you undock, so an outpost that supplies too little cannot make it switch back and forth. An EMP that drains the shore battery does the same; dock again to return to shore power.
- **Backup battery auto-enable:** Backup batteries switch on automatically when reactor output is zero or the reactor is broken, and are held off while shore power is supplying (outside stealth). The bridge BAT button is removed, since that logic would override it in every state; the LED that sat on it and the BAT ON/OFF display stay as the indicator.
- **Gun power and relay limits:** Sets the three weapon supercapacitors to 1000 kW recharge speed and raises the supercapacitor relay (`3000` kW) and machines relay (`2600` kW) limits.
- **Tidy-ups:** Configures the nine door motion detectors to ignore dead bodies, removes an extraneous periscope link from the mid-deck vent, and removes an unwired signal check component.
- **Ballast pipe valves and weak points:** Adds a pipe valve inside each ballast tank and a linked water pipe weak point above it (command room right, engineering left), linked both ways to each ballast pump while leaving the bilge pump untouched.
- **Circuit boxes:** Packs 99 loose logic parts into six unlocked circuit boxes with no change to submarine behaviour: **Reactor control** (`16,-152`, 28 parts) and **Backup power and stealth** (`-64,-168`, 12 parts) in engineering, **Battery charge rate** (`416,-72`, 13 parts) and **Battery monitor** (`592,-40`, 32 parts) mid-ship, **Periscope cameras** (`832,216`, 9 parts) on the bridge, and **Docking hatch** (`208,424`, 5 parts) by the top docking airlock. Power relays, door logic, and the stealth latch stay loose.
- **Clean wire runs:** Every wire that was added or moved runs along the original author's wiring channels, with only horizontal and vertical segments. Connections are unchanged.

## Tools

`tools/` holds the Python scripts that build, check, diff, and simulate the submarine file (a `.sub` is gzip-compressed XML).
The unmodified upstream submarine is tracked in `base/The Plague Rat 2.9.4.sub`, and `python -I tools/build.py` rebuilds
`The Plague Rat - H&H Updated/The Plague Rat - H&H Updated.sub` from it.

The tools require Python 3.12 and a local Barotrauma install. Set `BAROTRAUMA_DIR` to your game folder (for example,
`<Steam library>/steamapps/common/Barotrauma`) or point `PREFABS_CACHE` at a prebuilt prefab JSON cache.

## Licence

The MIT licence covers the scripts in `tools/` only. It doesn't cover the submarine, which stays the work of its
original author and uses the game's art. See `CREDITS.md`.
