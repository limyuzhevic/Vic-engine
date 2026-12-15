---
name: new-character
description: Make a new character for vic story videos in simple steps: mix clothes, hair and skin from the bundled cast (no account needed), use their own clothing picture, or use any Roblox catalog item or account with a free Roblox API key. Use when the user wants a new character, different clothes, a coach/robot/etc. that isn't in the cast, or their own Roblox avatar.
---

# Make a new character

Everything is explained for beginners in `CHARACTERS.md`. You run the commands; the user just describes who they want.

## 1. See who exists

`python make_video.py cast` lists names. The picture is `assets/cast_lineup.jpg` (look at it yourself to pick
clothes/hair to mix, and show the user if they want to choose).

## 2. Pick the easiest way that gets what they want

**A. Mix and match (always works, offline, no account).** Start from someone close, then swap pieces:

```
python new_character.py coach --like dad --shirt-from principal --pants-from jax --hair-from gary --skin brown --height 1.15 --role "the gym coach"
```

- `--like` = start from this person. `--shirt-from`, `--pants-from`, `--hair-from` copy that piece from someone else.
- `--skin`: light, fair, tan, brown, dark, yellow (classic Roblox), green, blue, or a colour like `#E0AC86`.
- `--bald` removes hair and hats. `--height`: 1.0 kid, 1.1-1.2 grown-up.

**B. Their own clothing picture.** A Roblox shirt or pants template image (.png, 585x559) they made or downloaded:

```
python new_character.py sam --like ben --shirt path/to/shirt.png --pants path/to/pants.png
```

**C. Custom sets: any Roblox item, or copy a Roblox account's look.** Needs their free Roblox Open Cloud API
key connected. Check with `python sets.py status`. If it isn't connected, walk them through CHARACTERS.md
Way 3 one step at a time, then they run `python sets.py connect` and paste the key at the hidden prompt
themselves — never into the chat, and never print it. Then make the custom set end to end:

```
python sets.py custom sam_look --like ben --shirt <catalog id> --pants <id> --accessory <id> --as sam
python sets.py custom sam_look --from-user <RobloxUsername> --as sam
python new_character.py sam --like ben --shirt <catalog id> --pants <id> --hair <id>
python new_character.py sam --copy-user <RobloxUsername>
```

A catalog id is the number in the item's web address: roblox.com/catalog/**6456894334**/...

Never ask for a Roblox password or a browser cookie, and refuse if someone offers one. The API key is the safe way.

## 3. Show them

```
python tools/cast_picture.py <name>
```

That saves `cast_lineup.png` in the main folder. Look at it yourself and show the user. If they like it, also
refresh the full cast picture: `python tools/cast_picture.py` then copy it over `assets/cast_lineup.jpg`
(convert with PIL: RGB, half size, JPEG quality 85).

## If it fails

- "not bundled" / "no Open Cloud key connected": that item isn't included; use way A/B, or connect the key (C) with `python sets.py connect`.
- "Roblox install not found": making characters needs Roblox installed (free from roblox.com/download). Videos with
  existing characters work without it.
- "Roblox refused the API key": run `python sets.py status` for the exact reason — usually the
  **legacy-asset:manage** permission, an expired key (60 days unused), a group key, or its IP allowlist.
  See CHARACTERS.md.
