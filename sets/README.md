# Sets — outfits for Vic Story Engine

A **set** is a named bundle of Roblox accessories that a character wears.
`sets/santa.json` is everything Santa wears; `sets/holly.json` is Holly's.
The AI uses sets to dress characters, and to make *new* sets from Roblox
catalog items when you connect a Roblox Open Cloud API key.

> Don't confuse this folder with `bounce/render/sets.py` — that one builds the
> 3D *places* (school, baseplate, driveway). This folder is *clothes*.

## Custom sets: connect your Open Cloud API key

Connect a free Roblox Open Cloud API key once, and you (or the AI) can make
**custom sets** from any Roblox catalog clothing, hair and accessories:

```bash
python sets.py connect     # hidden prompt; key is checked with Roblox, saved only in keys.env
python sets.py status      # is a key connected? does Roblox accept it?
```

Then one command makes a custom set end to end — saves it, downloads its
items through Open Cloud, dresses the character, and builds the 3D character
(when Roblox is installed on that computer):

```bash
# From catalog ids (the number in the item's web address:
# roblox.com/catalog/5919566275/Elf-Hat). Keeps Holly's body/face.
python sets.py custom elf_girl --character holly --accessory 5919566275 --shirt 109940303119243

# Copy what a Roblox account is wearing right now
python sets.py custom my_look --from-user SomeRobloxName

# Start from an existing set and add/swap pieces
python sets.py custom coach_dad --like dad --accessory 119537025570923 --skin tan --height 1.15

# See what would happen without changing anything
python sets.py custom elf_girl --character holly --accessory 5919566275 --dry-run
```

Useful `custom` options: `--shirt <id>`, `--pants <id>`, `--face-id <id>`,
`--skin light|fair|tan|brown|dark|yellow|green|blue|#RRGGBB`,
`--height 1.0` (kid) to `1.2` (grown-up), `--description "..."`,
`--as <character>` (who to dress; default is `--character` or the set name),
`--no-build` (save/download/dress only). An id passed with `--accessory` is
sorted into its real slot automatically, so a shirt id becomes the shirt.

Items that are already bundled/cached are reused, so a custom set made only
from bundled pieces works with no key at all. Anything new downloads through
your Open Cloud key into `assets/cache/` and is marked `"source": "opencloud"`
in the set file.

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
- `source` is `bundled` (already in `assets/cache`, works offline), `catalog`
  (needs downloading), or `opencloud` (downloaded via your Open Cloud key).
- Every bundled character has a set here, built from
  `avatars/<name>.json` + `avatars_classic/<name>.json`.

## Commands

```bash
python sets.py connect                                # connect your Open Cloud key
python sets.py status                                 # check the connection
python sets.py custom <name> --accessory <id>         # custom set, end to end
python sets.py list                                   # all sets
python sets.py show santa                             # one set, in full
python sets.py validate                               # check every set file

# Make a set file only (no download/dress/build — `custom` does all of it)
python sets.py new elf_hat --character holly --accessory 5919566275

# Dress a character in a set (writes avatars_classic/<name>.json)
python sets.py apply santa --as santa
python sets.py apply santa --as santa --build         # also build the 3D character
python sets.py apply santa --as santa --dry-run       # print the recipe, change nothing

# Download a set's items so it works offline
python sets.py fetch santa

# Rebuild a set from a character's current recipes
python sets.py from-character holly
```

## The Roblox Open Cloud API key

- **Looking up an item's name and type is free and needs no key** — it reads
  Roblox's public catalog pages.
- **Downloading an item you don't already have needs the free key.** Make one
  with the **`legacy-asset:manage`** permission (3 minutes, steps in
  `CHARACTERS.md`, Way 3), then `python sets.py connect` and paste it at the
  hidden prompt. It is checked with Roblox before saving, stored only in
  `keys.env` on your computer, never printed, and `keys.env` is git-ignored
  so it is never committed or uploaded. (`ROBLOX_OPEN_CLOUD_API_KEY` is
  accepted as an alias for `ROBLOX_API_KEY` in the environment or `keys.env`.)
- The key must be on **your own** account — keys made for a group don't work
  for downloading catalog items. Keys unused for 60 days expire by themselves;
  just connect a fresh one.
- **Never give anyone your Roblox password or your browser cookie
  (`.ROBLOSECURITY`).** This project never asks for them. If a tool asks for
  them, don't give it — that's how accounts get stolen.
