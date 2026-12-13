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

## Tools

`tools/` holds the Python scripts that read and check the submarine file (a `.sub` is gzip-compressed XML). They need
Python 3.12 and a local Barotrauma install; set `BAROTRAUMA_DIR` if yours isn't in the default place.

## Licence

The MIT licence covers the scripts in `tools/` only. It doesn't cover the submarine, which stays the work of its
original author and uses the game's art. See `CREDITS.md`.
