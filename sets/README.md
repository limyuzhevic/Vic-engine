# Sets — outfits for Vic Story Engine

A **set** is a named bundle of Roblox accessories that a character wears.
`sets/santa.json` is everything Santa wears; `sets/holly.json` is Holly's.
The AI uses sets to dress characters, and to make *new* sets from Roblox
catalog items when you connect a Roblox API key.

> Don't confuse this folder with `bounce/render/sets.py` — that one builds the
> 3D *places* (school, baseplate, driveway). This folder is *clothes*.

## What's in a set

`sets/<name>.json` follows `schema.json`:

```json
{
  "name": "holly",
  "character": "holly",
  "description": "elf (girl)",
  "outfit": {"top": {"style": "sweater", "color": "#C8102E"}, "...": "..."},
  "body_colors": {"head": "#EDBE98", "...": "..."},
  "height": 0.85,
  "face": null,
  "shirt_asset_id": 109940303119243,
  "pants_asset_id": 13923623581,
  "accessories": [
    {"slot": "hat", "asset_id": 5919566275, "name": "Elf Hat", "source": "bundled"}
  ]
}
```

- `slot` is where the item goes: `hair`, `hat`, `face_accessory`, `neck`,
  `shoulders`, `front`, `back`, `waist`, `shirt`, `pants`, `face`, `gear` —
  or `accessory` when the slot couldn't be looked up.
- `source` is `bundled` (already in `assets/cache`, works offline) or
  `catalog` (needs downloading — see below).
- Every one of the 33 bundled characters has a set here, built from
  `avatars/<name>.json` + `avatars_classic/<name>.json`.

## Commands

```bash
python sets.py list                                   # all sets
python sets.py show santa                             # one set, in full
python sets.py validate                               # check every set file

# Make a new set from Roblox catalog items (the id is the number in the
# item's web address: roblox.com/catalog/6456894334/Cool-Shirt)
python sets.py new elf_hat --character holly --accessory 5919566275
python sets.py new coach_kit --character coach --shirt 6456894334 --pants 6460587931 --accessory 119537025570923

# Dress a character in a set (writes avatars_classic/<name>.json)
python sets.py apply santa --as santa
python sets.py apply santa --as santa --build         # also build the 3D character
python sets.py apply santa --as santa --dry-run       # print the recipe, change nothing

# Download a set's items so it works offline
python sets.py fetch santa

# Rebuild a set from a character's current recipes
python sets.py from-character holly
```

## The Roblox API key

- **Looking up an item's name and type is free and needs no key** — it reads
  Roblox's public catalog pages.
- **Downloading an item you don't already have needs the free key.**
  Make one (3 minutes, steps in `CHARACTERS.md`, Way 3), put it in `keys.env`
  as `ROBLOX_API_KEY=...`, then `python sets.py fetch <set-name>`.
- **Never give anyone your Roblox password or your browser cookie
  (`.ROBLOSECURITY`).** This project never asks for them. If a tool asks for
  them, don't give it — that's how accounts get stolen.
