# The Plague Rat - H&H Updated

**This is not my original work.** The Plague Rat is a Barotrauma submarine by
[Doge the biologist](https://steamcommunity.com/profiles/76561198216900915), published as
[The Plague Rat](https://steamcommunity.com/sharedfiles/filedetails/?id=2599040776) on the Steam Workshop. All original
art and design are theirs; removed on request.

This repo holds my modified copy, brought up to date for the current game, with fixes to its wiring and logic. It isn't
published on the Workshop.

The Plague Rat 2.9.4, updated for Barotrauma 1.15.38.1, with its power wiring and logic fixed: a tier 2 scout submarine for 3 to 5 crew, priced at 12,000 marks, with a railgun, two coilguns, a chaingun, a discharge coil and a depth charge tube. The layout, art and weapons are the original's.

<!-- screenshot: docs/images/plague-rat.png (in-game, added later) -->

## Get it

Not on the Workshop yet. To install from this repo, copy `The Plague Rat - H&H Updated/` into `Barotrauma/LocalMods/` and enable it. Don't enable it together with the original Workshop item.

- Barotrauma 1.15.38.1.
- No DLC, other mods or Lua needed.

## What it does

- **Shore power handoff:** when you dock, the reactor hands its load to the outpost's battery gradually instead of cutting off at once. If the outpost supplies too little, the reactor takes the load back and keeps it until you undock.
- **Backup batteries switch on by themselves** when the reactor makes no power or is broken, and stay off while shore power is supplying (outside stealth). The bridge BAT button is removed; its light and the BAT ON/OFF display stay as indicators.
- **Gun power:** the three weapon supercapacitors now recharge, and the supercapacitor and machines relays are raised to carry the load.
- **Ballast pipe valves:** a pipe valve in each ballast tank, with a linked pipe weak point above it, linked to each ballast pump.
- **Six labelled circuit boxes** hold 99 loose logic parts, with no change to submarine behaviour, and the added wires follow the original author's wiring channels.
- **Tidy-ups:** automatic doors ignore dead bodies, a stray periscope link on a vent and an unwired logic part are removed.

The full list, with item positions, is in [docs/development.md](docs/development.md) and [CHANGELOG.md](CHANGELOG.md).

## Testing status

- Played in game in singleplayer.
- The wiring was also checked offline with a wiring simulator and Python tests in `tests/`.
- Multiplayer has not been tested.

## Known issues

- An EMP that drains the shore battery while you are docked also hands the load back to the reactor. Undock and dock again to return to shore power.

## Credits

See [CREDITS.md](CREDITS.md).

## For developers

The submarine is rebuilt by script from the unmodified upstream sub in `base/`. The change list, the tools and their requirements (Python 3.12, a local Barotrauma install) are in [docs/development.md](docs/development.md).

```
python -I tools/build.py
```

## Licence

The MIT licence covers the scripts in `tools/` only. It doesn't cover the submarine, which stays the work of its
original author and uses the game's art. See `CREDITS.md`.
