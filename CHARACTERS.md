# Characters

The easiest way: **tell Claude who you want** ("make a gym coach with a beard and a red shirt"). It runs everything
below for you. This page is for when you're curious, or want to use your own Roblox clothes.

**33 characters come ready to use.** See them all in `assets/cast_lineup.jpg`, or list them:

```
python make_video.py cast
```

## Way 1: Mix and match (easiest, no account, works offline)

Take a character and swap their shirt, pants, hair or skin with pieces from other characters:

```
python new_character.py coach --like dad --shirt-from principal --hair-from gary --skin brown --height 1.15
```

| option | what it does |
|---|---|
| `--like ben` | start from Ben |
| `--shirt-from mia` | wear Mia's shirt |
| `--pants-from dad` | wear Dad's pants |
| `--hair-from zoe` | Zoe's hair (and hats) |
| `--bald` | no hair or hat |
| `--skin tan` | light, fair, tan, brown, dark, yellow (classic Roblox), green, blue, or a colour like `#E0AC86` |
| `--height 1.15` | 1.0 = kid, 1.1-1.2 = grown-up |
| `--role "the coach"` | a note about who they are |

Then see them: `python tools/cast_picture.py coach` (saves `cast_lineup.png`).

> Making characters needs **Roblox installed** on your computer (free from roblox.com/download), because the body
> shapes come from it. Making videos with the existing characters doesn't need it.

## Way 2: Your own clothing picture

If you have a Roblox shirt or pants template image (a .png, 585x559 pixels; you can draw your own):

```
python new_character.py sam --like ben --shirt my_shirt.png --pants my_pants.png
```

## Way 3: Custom sets + any Roblox item (connect a free Roblox Open Cloud API key)

Roblox only lets programs download clothing with a key. Connecting a **Roblox Open Cloud API key** unlocks
**custom sets**: outfits made from any Roblox catalog clothing, hair and accessories. An API key is Roblox's
official, safe way: it is NOT your password, it can only do what you allow, and you can delete it any time.

> **Never give anyone your password or your browser "cookie" (.ROBLOSECURITY).** Anyone who asks for those, or a
> tool that needs them, can steal your account. This project never asks for them.

**Make the key (about 3 minutes):**

1. Go to **https://create.roblox.com/dashboard/credentials** and sign in to Roblox.
2. Click **Create API Key**.
3. Name it `vic-story-engine`.
4. Under **Access Permissions**, open **Select API System**, pick **legacy-asset**, click **Add API System**, then
   in **Select Operations** tick **manage**.
5. Under **Security**, in **Accepted IP Addresses**, add `0.0.0.0/0` (means "from any computer"; or your own IP
   if you know it).
6. Pick an expiration date if you like, then click **Save & Generate Key**.
7. Click **Copy Key to Clipboard**. (You only see it once.)
8. Connect it: run `python sets.py connect` in this folder and paste the key at the hidden prompt. It is
   checked with Roblox, then saved only in `keys.env` on your computer (never printed, never uploaded).
   **Don't paste it into a chat.** Check the connection any time with `python sets.py status`.

It must be a key on **your own** account (keys made for a group don't work for this).

**Use it:** the catalog id is the number in an item's web address: roblox.com/catalog/**6456894334**/Cool-Shirt

```
python sets.py custom coach_kit --like dad --shirt 6456894334 --pants 6460587931 --accessory 119537025570923
python sets.py custom my_look --from-user SomeRobloxName    # custom set from what that account wears
python new_character.py sam --like ben --shirt 6456894334 --pants 6460587931 --hair 119537025570923
python new_character.py sam --copy-user SomeRobloxName      # copies what that account is wearing
```

`sets.py custom` does the whole job in one command: saves the set, downloads its items through Open Cloud,
dresses the character, and builds the 3D character (when Roblox is installed on that computer).

**If it says "refused the API key":** run `python sets.py status` — it tells you which problem it is. Usually
step 4 (legacy-asset, manage), step 5 (IP addresses), an expired key (unused keys expire after 60 days), or a
group key instead of your own account's. Delete the key at the same page any time to turn it off.

## Sets: what each character wears

Every character has an outfit set in `sets/` (`sets/holly.json`, `sets/santa.json`, ...):
hair, hat, shirt, pants and the rest, with the real Roblox catalog names. The AI
uses sets to dress characters, and — once your Open Cloud key is connected — to
make **custom sets** from any catalog items:

```
python sets.py connect
python sets.py list
python sets.py show santa
python sets.py custom elf_girl --character holly --accessory 5919566275
python sets.py custom my_look --from-user SomeRobloxName
python sets.py apply santa --as santa
```

Full guide: [`sets/README.md`](sets/README.md).

## Where characters live

- `avatars_classic/<name>.json`: the recipe (skin colours, shirt, pants, accessories).
- `assets/avatars_classic/<name>/`: the built character the renderer uses.
- `assets/cache/`: downloaded Roblox files (everything the bundled characters need is already here).
