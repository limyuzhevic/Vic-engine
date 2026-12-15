"""Outfit sets for Vic Story Engine.

A *set* is a named bundle of Roblox accessories (hair, hat, shirt, pants, ...)
that a character wears — e.g. ``sets/santa.json`` is everything Santa wears.
The AI can make new sets from Roblox catalog items, and apply a set to a
character, without touching the character's script or staging.

Connect your Roblox Open Cloud API key once, and custom sets unlock:

    python sets.py connect        connect your Open Cloud key (hidden prompt,
                                  checked with Roblox, saved only in keys.env)
    python sets.py status         is a key connected? does Roblox accept it?
    python sets.py custom elf_girl --character holly --accessory 5919566275
                                  make a custom set in one go: save it,
                                  download its items via Open Cloud, dress
                                  the character, build the 3D character
    python sets.py custom my_look --from-user SomeRobloxName
                                  custom set copied from what that account wears
    python sets.py custom coach --like dad --accessory 123 --shirt 456
                                  start from Dad's set, add/swap pieces

The everyday commands:

    python sets.py list                                  list all sets
    python sets.py show santa                            show one set
    python sets.py new elf_hat --character holly --accessory 5919566275
                                                         make a set from catalog ids
    python sets.py apply santa --as santa                write santa's recipe from the set
    python sets.py apply santa --as santa --build        ...and build the 3D character too
    python sets.py fetch santa                           download the set's items into assets/cache
    python sets.py from-character holly                  (re)build holly's set from avatars/
    python sets.py validate                              check every set file

How the Roblox Open Cloud API key fits in
------------------------------------------
Reading an item's *name and type* uses Roblox's public catalog pages and needs
no key. Downloading an item you don't already have bundled needs the free
Roblox Open Cloud API key (permission ``legacy-asset:manage``) connected with
``python sets.py connect`` — steps in CHARACTERS.md, Way 3. The key is stored
only in ``keys.env`` on your computer, is never printed, and ``keys.env`` is
git-ignored so it is never uploaded. This tool never asks for a Roblox
password or a browser cookie (.ROBLOSECURITY) — never give those to anyone.

Note: ``sets/`` here is *outfits*. The 3D places (school, baseplate, ...) live
in ``bounce/render/sets.py`` and are a different thing.
"""
import argparse
import copy
import getpass
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
SETS_DIR = os.path.join(ROOT, "sets")
AVATARS = os.path.join(ROOT, "avatars")            # painted outfit recipes
CLASSIC = os.path.join(ROOT, "avatars_classic")    # classic recipes (shirt/pants ids)
BUILT = os.path.join(ROOT, "assets", "avatars_classic")
CACHE = os.path.join(ROOT, "assets", "cache")

# Roblox asset-type id -> set slot (same ids as build_avatar.ACCESSORY_TYPES).
SLOT_NAMES = {8: "hat", 41: "hair", 42: "face_accessory", 43: "neck",
              44: "shoulders", 45: "front", 46: "back", 47: "waist",
              11: "shirt", 12: "pants", 18: "face", 19: "gear"}
REQUIRED_KEYS = ("name", "character", "description", "accessories")
SKINS = dict(light="#F5CDB0", fair="#EAB892", tan="#E0AC86", brown="#A0704B",
             dark="#6B4430", yellow="#F5CD30", green="#4B974B", blue="#6E99CA",
             white="#F2F3F3", grey="#A3A2A5")
BODY_PARTS = ("head", "torso", "left_arm", "right_arm", "left_leg", "right_leg")


# --------------------------------------------------------------------------
# Catalog metadata (public, no key needed)
# --------------------------------------------------------------------------

def asset_meta(asset_id):
    """Name + type of a Roblox catalog item, from the public economy API.

    No API key needed for this: it only reads public catalog pages.
    Returns {"name": ..., "asset_type_id": ..., "slot": ...}; unknown items
    get name None and slot "accessory".
    """
    import time
    for attempt in range(3):  # Roblox rate-limits bursts; retry briefly before giving up
        try:
            req = urllib.request.Request(
                "https://economy.roblox.com/v2/assets/%d/details" % int(asset_id),
                headers={"User-Agent": "vic-story-engine"})
            d = json.loads(urllib.request.urlopen(req, timeout=20).read())
            tid = d.get("AssetTypeId")
            return {"name": d.get("Name"), "asset_type_id": tid,
                    "slot": SLOT_NAMES.get(tid, "accessory")}
        except Exception:  # noqa: BLE001
            if attempt < 2:
                time.sleep(1)
    # offline / unknown item: keep the id, slot unknown (re-resolvable later)
    return {"name": None, "asset_type_id": None, "slot": "accessory"}


def is_cached(asset_id):
    return os.path.exists(os.path.join(CACHE, "%d.bin" % int(asset_id)))


def accessory_entry(asset_id, source=None, name=None, slot=None):
    if name is None or slot is None:
        m = asset_meta(asset_id)
        name = m["name"] if name is None else name
        slot = m["slot"] if slot is None else slot
    if source is None:
        source = "bundled" if is_cached(asset_id) else "catalog"
    return {"slot": slot, "asset_id": int(asset_id), "name": name, "source": source}


def set_path(name):
    return os.path.join(SETS_DIR, name.lower().strip() + ".json")


def load_set(name):
    p = set_path(name)
    if not os.path.exists(p):
        sys.exit("There is no set called %r. See: python sets.py list" % name)
    return json.load(open(p, encoding="utf8"))


def list_sets():
    out = []
    for f in sorted(os.listdir(SETS_DIR)):
        if f.endswith(".json") and f != "schema.json":
            d = json.load(open(os.path.join(SETS_DIR, f), encoding="utf8"))
            out.append((d["name"], d.get("character"), len(d.get("accessories", [])),
                        d.get("description", "")))
    return out


def validate_set(data):
    problems = []
    for k in REQUIRED_KEYS:
        if k not in data:
            problems.append("missing %r" % k)
    for a in data.get("accessories", []):
        if not isinstance(a.get("asset_id"), int):
            problems.append("accessory without a numeric asset_id: %r" % (a,))
        if not a.get("slot"):
            problems.append("accessory without a slot: %r" % (a,))
    return problems


def check_name(name, what="set"):
    name = (name or "").lower().strip()
    if not name or not name.replace("_", "").isalnum():
        sys.exit("Use only letters, numbers and _ in the %s name (like: elf_hat)" % what)
    return name


# --------------------------------------------------------------------------
# Roblox Open Cloud: connect / status
# --------------------------------------------------------------------------

def connect_opencloud(check=False, from_env=False, force=False):
    """Connect a Roblox Open Cloud API key so custom sets can download items.

    The key is typed at a hidden prompt (or taken from the environment with
    --from-env), checked live with Roblox, and saved only in keys.env.
    It is never printed. Returns True when a working key is connected.
    """
    from rbx import opencloud
    if check:
        return status_opencloud()
    if from_env:
        key = None
        for name in opencloud.KEY_NAMES:
            if os.environ.get(name, "").strip():
                key = os.environ[name].strip()
                break
        if not key:
            print("No key found in the environment (%s). Set one, or run "
                  "python sets.py connect and paste it at the hidden prompt."
                  % " or ".join(opencloud.KEY_NAMES))
            return False
    else:
        print(opencloud.CONNECT_STEPS)
        print()
        try:
            key = getpass.getpass("Paste your Roblox Open Cloud API key (hidden): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled — nothing saved.")
            return False
        if not key:
            print("Nothing pasted — nothing saved. Run python sets.py connect when you're ready.")
            return False
    print("Checking the key with Roblox (nothing is downloaded)...")
    ok, message = opencloud.validate_key(key)
    print(("OK: " if ok else "Not connected: ") + message)
    if not ok and not force:
        print("The key was NOT saved, so any key you had connected before still works. "
              "Fix the problem above and run python sets.py connect again.")
        return False
    try:
        opencloud.save_key(key)
    except ValueError as e:
        print("Not saved: %s" % e)
        return False
    print("Connected. The key is saved only in keys.env on this computer "
          "(hidden, git-ignored, never uploaded).")
    print("Custom sets are unlocked. Try:")
    print("  python sets.py custom my_look --from-user YourRobloxName")
    print("  python sets.py custom elf_girl --character holly --accessory 5919566275")
    return ok


def status_opencloud():
    """Say whether an Open Cloud key is connected and Roblox accepts it."""
    from rbx import opencloud
    source = opencloud.key_source()
    if not source:
        print("Roblox Open Cloud: not connected.")
        print("Bundled sets and characters work fine. To make custom sets from "
              "any Roblox item, connect a free key: python sets.py connect")
        return False
    print("Roblox Open Cloud: key connected (from %s, hidden)." % source)
    ok, message = opencloud.validate_key(opencloud.read_key())
    print(("OK: " if ok else "Problem: ") + message)
    if ok:
        print("Make a custom set: python sets.py custom <name> --accessory <catalog id>")
    return ok


# --------------------------------------------------------------------------
# Building sets
# --------------------------------------------------------------------------

def set_from_character(name):
    """Build a set dict from a character's existing recipes.

    Painted outfit + colours come from avatars/<name>.json; the real catalog
    shirt/pants ids and face come from avatars_classic/<name>.json when it exists.
    """
    p = os.path.join(AVATARS, name + ".json")
    if not os.path.exists(p):
        sys.exit("There is no character called %r in avatars/" % name)
    painted = json.load(open(p, encoding="utf8"))
    classic = {}
    cp = os.path.join(CLASSIC, name + ".json")
    if os.path.exists(cp):
        classic = json.load(open(cp, encoding="utf8"))
    accessories = [accessory_entry(aid, "bundled") for aid in painted.get("accessories", [])]
    desc = painted.get("role") or classic.get("role") or ""
    return {
        "name": name,
        "character": name,
        "description": desc,
        "version": 1,
        "source": "avatars/%s.json%s" % (name, " + avatars_classic/%s.json" % name if classic else ""),
        "outfit": painted.get("outfit", {}),
        "body_colors": painted.get("body_colors", {}),
        "height": painted.get("height"),
        "face": classic.get("face") or painted.get("face"),
        "shirt_asset_id": classic.get("shirt") if isinstance(classic.get("shirt"), int) else None,
        "pants_asset_id": classic.get("pants") if isinstance(classic.get("pants"), int) else None,
        "accessories": accessories,
    }


def save_set(data):
    problems = validate_set(data)
    if problems:
        sys.exit("Set %r is not valid: %s" % (data.get("name"), "; ".join(problems)))
    os.makedirs(SETS_DIR, exist_ok=True)
    path = set_path(data["name"])
    json.dump(data, open(path, "w", encoding="utf8"), indent=2)
    return path


def _sync_clothing_entries(data):
    """Keep the shirt/pants entries in accessories[] matching the id fields."""
    rest = [a for a in data["accessories"] if a.get("slot") not in ("shirt", "pants")]
    front = []
    if data.get("shirt_asset_id"):
        front.append(accessory_entry(data["shirt_asset_id"], slot="shirt"))
    if data.get("pants_asset_id"):
        front.append(accessory_entry(data["pants_asset_id"], slot="pants"))
    seen, out = set(), []
    for a in front + rest:
        if a["asset_id"] not in seen:
            seen.add(a["asset_id"])
            out.append(a)
    data["accessories"] = out
    return data


def new_set(name, character=None, accessories=(), shirt=None, pants=None, description=None):
    """Make a set from Roblox catalog ids. Metadata is public; downloading the
    items themselves (for offline use) is a separate step: sets.py fetch.
    For the all-in-one version (save + download + dress + build) use
    sets.py custom."""
    name = check_name(name)
    data = {
        "name": name,
        "character": (character or "").lower().strip() or None,
        "description": description or ("Set made from Roblox catalog items"
                                       + (" for %s" % character if character else "")),
        "version": 1,
        "source": "Roblox catalog (public pages)",
        "outfit": {},
        "body_colors": {},
        "height": None,
        "face": None,
        "shirt_asset_id": int(shirt) if shirt else None,
        "pants_asset_id": int(pants) if pants else None,
        "accessories": [accessory_entry(a) for a in accessories],
    }
    return save_set(_sync_clothing_entries(data))


def set_from_user(username):
    """What a Roblox account is wearing right now, as set ingredients.

    Uses only public avatar data (no key needed to *look*); downloading the
    items for a custom set is the part that needs the Open Cloud key.
    """
    def call(url, body=None):
        req = urllib.request.Request(
            url, data=json.dumps(body).encode() if body else None,
            headers={"Content-Type": "application/json", "User-Agent": "vic-story-engine"})
        try:
            return json.loads(urllib.request.urlopen(req, timeout=30).read())
        except urllib.error.HTTPError as e:
            sys.exit("Roblox would not answer for user %r (HTTP %d). Check the username "
                     "and your internet, then try again." % (username, e.code))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            sys.exit("Could not reach Roblox (%s). Check your internet and try again." % e)

    hit = call("https://users.roblox.com/v1/usernames/users",
               {"usernames": [username], "excludeBannedUsers": False})["data"]
    if not hit:
        sys.exit("No Roblox user named %r" % username)
    uid, real_name = hit[0]["id"], hit[0]["name"]
    av = call("https://avatar.roblox.com/v2/avatar/users/%d/avatar" % uid)
    c3 = av.get("bodyColor3s") or {}

    def col(key):
        return "#" + (c3.get(key) or "F5CDB0").lstrip("#")

    data = {
        "body_colors": {"head": col("headColor3"), "torso": col("torsoColor3"),
                        "left_arm": col("leftArmColor3"), "right_arm": col("rightArmColor3"),
                        "left_leg": col("leftLegColor3"), "right_leg": col("rightLegColor3")},
        "shirt_asset_id": None, "pants_asset_id": None, "face": None,
        "accessories": [], "source_user": real_name,
    }
    skipped = []
    for a in av.get("assets", []):
        tid = a["assetType"]["id"]
        slot = SLOT_NAMES.get(tid)
        if tid == 11:
            data["shirt_asset_id"] = a["id"]
        elif tid == 12:
            data["pants_asset_id"] = a["id"]
        elif tid == 18:
            data["face"] = a["id"]
        elif slot and slot not in ("gear",):
            data["accessories"].append(accessory_entry(
                a["id"], name=a.get("name"), slot=slot))
        elif tid not in (48, 50, 51, 52, 53, 54, 55, 56, 61, 78):
            skipped.append(a["assetType"]["name"])  # animations/emotes don't apply
    if skipped:
        print("Note: not copied (Vic Engine can't wear these yet): %s"
              % ", ".join(sorted(set(skipped))))
    return data


def custom_set(name, character=None, like=None, from_user=None, accessories=(),
               shirt=None, pants=None, face_id=None, skin=None, height=None,
               description=None, as_name=None, build=True, dry_run=False):
    """Make a custom set in one go — the Open Cloud way.

    Saves sets/<name>.json, downloads every item through Roblox Open Cloud
    (items already bundled/cached are reused), dresses the character, and
    builds the 3D character when Roblox is installed on this computer.

    Start from an existing set (--like dad: keep everything, add/swap pieces),
    from a character (--character holly: Holly's body/face, your outfit), from
    a Roblox account (--from-user Name: copy what they wear), or from nothing.
    Catalog ids passed with --accessory are sorted into their real slots, so a
    shirt id passed as an accessory still becomes the shirt.
    """
    from rbx import opencloud
    name = check_name(name)
    character = check_name(character, "character") if character else None
    as_name = check_name(as_name, "character") if as_name else None

    base, base_label = None, None
    if from_user:
        base = set_from_user(from_user)
        base_label = "copied from Roblox user %s" % base.pop("source_user")
    elif like:
        base = copy.deepcopy(load_set(check_name(like)))
        base_label = "based on set %r" % like
    elif character and os.path.exists(set_path(character)):
        base = copy.deepcopy(load_set(character))
        base_label = "for %s" % character
    base = base or {}

    extra = [accessory_entry(a) for a in accessories]
    shirt_id = int(shirt) if shirt else base.get("shirt_asset_id")
    pants_id = int(pants) if pants else base.get("pants_asset_id")
    face = int(face_id) if face_id else base.get("face")
    worn = []
    for entry in extra:  # sort clothing passed as accessories into place
        if entry["slot"] == "shirt":
            shirt_id = entry["asset_id"]
        elif entry["slot"] == "pants":
            pants_id = entry["asset_id"]
        elif entry["slot"] == "face":
            face = entry["asset_id"]
        else:
            worn.append(entry)
    if like or from_user:
        kept = [a for a in base.get("accessories", [])
                if a.get("slot") not in ("shirt", "pants", "face")]
        accessories_out = kept + worn
    elif worn:
        accessories_out = worn          # --character: exactly the outfit given
    else:
        accessories_out = [a for a in base.get("accessories", [])
                           if a.get("slot") not in ("shirt", "pants", "face")]

    body_colors = dict(base.get("body_colors") or {})
    if skin:
        colour = SKINS.get(skin.lower(), skin)
        if not (colour.startswith("#") and len(colour) == 7):
            sys.exit("--skin must be a colour like #E0AC86 or one of: " + ", ".join(SKINS))
        body_colors = {p: colour for p in BODY_PARTS}

    data = {
        "name": name,
        "character": character or base.get("character") or as_name or name,
        "description": description or ("Custom set" + (" " + base_label if base_label else "")),
        "version": 1,
        "source": "custom set (Roblox Open Cloud)" + (" — " + base_label if base_label else ""),
        "outfit": {},
        "body_colors": body_colors,
        "height": height if height is not None else base.get("height"),
        "face": face,
        "shirt_asset_id": shirt_id,
        "pants_asset_id": pants_id,
        "accessories": accessories_out,
    }
    _sync_clothing_entries(data)

    ids = [a["asset_id"] for a in data["accessories"]]
    if isinstance(face, int):
        ids.append(face)
    missing = [aid for aid in dict.fromkeys(ids) if not is_cached(aid)]

    if dry_run:
        print(json.dumps(data, indent=2))
        print("Dry run: nothing saved. %d item(s) already here, %d would download "
              "via Roblox Open Cloud." % (len(set(ids)) - len(missing), len(missing)))
        return {"path": None, "fetched": False, "applied": False, "built": False,
                "dry_run": True}
    if missing and not opencloud.read_key():
        sys.exit("This custom set needs %d Roblox item(s) that aren't bundled yet, and no "
                 "Roblox Open Cloud API key is connected.\nConnect one (free) and run this "
                 "again:\n  python sets.py connect\nNothing was saved." % len(missing))

    path = save_set(data)
    print("Custom set saved: %s (%d item(s))" % (path, len(data["accessories"])))
    if not fetch_set(name):
        print("The set is saved, but its items could not all download. Fix the key "
              "(python sets.py status), then finish with: python sets.py fetch %s" % name)
        return {"path": path, "fetched": False, "applied": False, "built": False}

    target = as_name or character or data["character"] or name
    recipe, built, build_note = _apply_set(name, target, build=build)
    print("Character %r now wears set %r (%s)." % (target, name, recipe))
    if build and built:
        print("3D character built: assets/avatars_classic/%s/" % target)
    elif build and build_note:
        print("3D build skipped: %s" % build_note)
        print("The set and recipe are ready; build later with: "
              "python sets.py apply %s --as %s --build" % (name, target))
    print('Use the name "%s" in a video\'s cast.' % target)
    return {"path": path, "fetched": True, "applied": True, "built": built}


# --------------------------------------------------------------------------
# Applying and downloading sets
# --------------------------------------------------------------------------

def _apply_set(set_name, as_name=None, build=False, dry_run=False):
    """Write a character recipe from a set. Returns (recipe_path, built, note)."""
    data = load_set(set_name)
    name = (as_name or data.get("character") or data["name"]).lower().strip()
    spec = {
        "name": name,
        "role": data.get("description", ""),
        "height": data.get("height") or 1.0,
        "body_colors": data.get("body_colors") or {p: "#F5CDB0" for p in BODY_PARTS},
        "face": data.get("face") or "assets/generated/faces_classic/neutral.png",
        "accessories": [a["asset_id"] for a in data.get("accessories", [])
                        if a.get("slot") not in ("shirt", "pants", "face")],
        "shirt": data.get("shirt_asset_id"),
        "pants": data.get("pants_asset_id"),
    }
    path = os.path.join(CLASSIC, name + ".json")
    if dry_run:
        print(json.dumps(spec, indent=2))
        return path, False, "dry run"
    os.makedirs(CLASSIC, exist_ok=True)
    json.dump(spec, open(path, "w", encoding="utf8"), indent=2)
    print("Wrote %s from set %r" % (path, set_name))
    if not build:
        return path, False, None
    try:
        import build_avatar
        build_avatar.build(path, out_root=BUILT)
    except Exception as e:  # noqa: BLE001 - report plainly, recipe still counts
        return path, False, str(e)
    print("Built assets/avatars_classic/%s/" % name)
    return path, True, None


def apply_set(set_name, as_name=None, build=False, dry_run=False):
    """Write a character recipe from a set, so the character wears it in videos.

    Writes avatars_classic/<name>.json (skin, height, face, shirt/pants ids,
    accessories). With --build it also builds the 3D character in
    assets/avatars_classic/ (needs Roblox installed, like new_character.py).
    """
    path, built, note = _apply_set(set_name, as_name, build, dry_run)
    if build and not built and not dry_run:
        print("3D build skipped: %s" % note)
    return path


def fetch_set(set_name):
    """Download every item in a set into assets/cache via Roblox Open Cloud
    (needs a connected key for items that aren't already bundled — connect
    one with: python sets.py connect)."""
    from rbx import fetch
    data = load_set(set_name)
    ids = [a["asset_id"] for a in data.get("accessories", [])]
    for k in ("shirt_asset_id", "pants_asset_id"):
        if data.get(k):
            ids.append(data[k])
    if isinstance(data.get("face"), int):
        ids.append(data["face"])
    ok = True
    for aid in dict.fromkeys(ids):
        was_cached = is_cached(aid)
        try:
            fetch.fetch(aid)
            print("%s %d" % ("already here" if was_cached else "downloaded", aid))
            for a in data.get("accessories", []):
                if a["asset_id"] == aid:
                    a["source"] = "bundled" if was_cached else "opencloud"
        except fetch.NeedKey as e:
            print("SKIPPED %d: %s" % (aid, e))
            ok = False
            break
        except Exception as e:  # noqa: BLE001
            print("SKIPPED %d: %s" % (aid, e))
            ok = False
            break
    save_set(data)  # remember which items are now here, even on a partial fetch
    if ok:
        print("Set %r is fully cached." % set_name)
    return ok


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Outfit sets for Vic Story Engine (see sets/README.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("connect", help="connect your Roblox Open Cloud API key (unlocks custom sets)")
    s.add_argument("--check", action="store_true", help="only check the connected key")
    s.add_argument("--from-env", action="store_true",
                   help="take the key from ROBLOX_API_KEY / ROBLOX_OPEN_CLOUD_API_KEY in the environment")
    s.add_argument("--force", action="store_true", help="save the key even if Roblox refuses it")
    sub.add_parser("status", help="is an Open Cloud key connected, and does Roblox accept it?")

    s = sub.add_parser("custom", help="make a custom set in one go (save + download + dress + build)")
    s.add_argument("name")
    s.add_argument("--character", help="who it's for (keeps their body/face; your outfit replaces theirs)")
    s.add_argument("--like", help="start from this existing set and add/swap pieces")
    s.add_argument("--from-user", help="copy what this Roblox account is wearing")
    s.add_argument("--accessory", action="append", type=int, default=[],
                   help="catalog asset id of a hat/hair/accessory/shirt/pants (repeatable)")
    s.add_argument("--shirt", type=int); s.add_argument("--pants", type=int)
    s.add_argument("--face-id", type=int, help="catalog asset id of a face")
    s.add_argument("--skin", help="light/fair/tan/brown/dark/yellow/green/blue or #RRGGBB")
    s.add_argument("--height", type=float, help="1.0 = kid, 1.1-1.2 = grown-up")
    s.add_argument("--description")
    s.add_argument("--as", dest="as_name", help="character name to dress (default: --character or the set name)")
    s.add_argument("--no-build", action="store_true", help="save/download/dress only, skip the 3D build")
    s.add_argument("--dry-run", action="store_true", help="print the set, change nothing")

    sub.add_parser("list", help="list all sets")
    s = sub.add_parser("show", help="show one set"); s.add_argument("name")
    s = sub.add_parser("new", help="make a set from Roblox catalog ids")
    s.add_argument("name"); s.add_argument("--character")
    s.add_argument("--accessory", action="append", type=int, default=[],
                   help="catalog asset id of a hat/hair/accessory (repeatable)")
    s.add_argument("--shirt", type=int); s.add_argument("--pants", type=int)
    s.add_argument("--description")
    s = sub.add_parser("apply", help="dress a character in a set")
    s.add_argument("name"); s.add_argument("--as", dest="as_name")
    s.add_argument("--build", action="store_true", help="also build the 3D character")
    s.add_argument("--dry-run", action="store_true", help="print the recipe, change nothing")
    s = sub.add_parser("fetch", help="download a set's items into assets/cache (Open Cloud key)")
    s.add_argument("name")
    s = sub.add_parser("from-character", help="(re)build a set from a character's recipes")
    s.add_argument("name")
    sub.add_parser("validate", help="check every set file")
    a = ap.parse_args()

    if a.cmd == "connect":
        sys.exit(0 if connect_opencloud(a.check, a.from_env, a.force) else 1)
    elif a.cmd == "status":
        sys.exit(0 if status_opencloud() else 1)
    elif a.cmd == "custom":
        result = custom_set(a.name, character=a.character, like=a.like,
                            from_user=a.from_user, accessories=a.accessory,
                            shirt=a.shirt, pants=a.pants, face_id=a.face_id,
                            skin=a.skin, height=a.height, description=a.description,
                            as_name=a.as_name, build=not a.no_build, dry_run=a.dry_run)
        sys.exit(0 if (result["dry_run"] if "dry_run" in result else result["fetched"]) else 1)
    elif a.cmd == "list":
        for name, ch, n, desc in list_sets():
            print("%-14s %-12s %2d accessories  %s" % (name, ch or "-", n, desc))
    elif a.cmd == "show":
        print(json.dumps(load_set(a.name), indent=2))
    elif a.cmd == "new":
        print("Saved", new_set(a.name, a.character, a.accessory, a.shirt, a.pants, a.description))
    elif a.cmd == "apply":
        apply_set(a.name, a.as_name, a.build, a.dry_run)
    elif a.cmd == "fetch":
        sys.exit(0 if fetch_set(a.name) else 1)
    elif a.cmd == "from-character":
        print("Saved", save_set(set_from_character(a.name)))
    elif a.cmd == "validate":
        bad = 0
        for name, _, _, _ in list_sets():
            probs = validate_set(load_set(name))
            if probs:
                bad += 1
                print("%s: %s" % (name, "; ".join(probs)))
        print("OK: %d sets valid" % (len(list_sets()) - bad) if not bad else "%d set(s) invalid" % bad)
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
