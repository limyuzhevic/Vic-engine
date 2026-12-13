"""Outfit sets for Vic Story Engine.

A *set* is a named bundle of Roblox accessories (hair, hat, shirt, pants, ...)
that a character wears — e.g. ``sets/santa.json`` is everything Santa wears.
The AI can make new sets from Roblox catalog items, and apply a set to a
character, without touching the character's script or staging.

    python sets.py list                                  list all sets
    python sets.py show santa                            show one set
    python sets.py new elf_hat --character holly --accessory 5919566275
                                                         make a set from catalog ids
    python sets.py new santa_xmas --character santa --accessory 123 --shirt 456
    python sets.py apply santa --as santa                write santa's recipe from the set
    python sets.py apply santa --as santa --build        ...and build the 3D character too
    python sets.py fetch santa                           download the set's items into assets/cache
    python sets.py from-character holly                  (re)build holly's set from avatars/
    python sets.py validate                              check every set file

How the Roblox API key fits in
-------------------------------
Reading an item's *name and type* uses Roblox's public catalog pages and needs
no key. Downloading an item you don't already have bundled needs the free
ROBLOX_API_KEY in keys.env (steps in CHARACTERS.md, Way 3). This tool never
asks for a Roblox password or a browser cookie (.ROBLOSECURITY) — never give
those to anyone.

Note: ``sets/`` here is *outfits*. The 3D places (school, baseplate, ...) live
in ``bounce/render/sets.py`` and are a different thing.
"""
import argparse
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
SETS_DIR = os.path.join(ROOT, "sets")
AVATARS = os.path.join(ROOT, "avatars")            # painted outfit recipes
CLASSIC = os.path.join(ROOT, "avatars_classic")    # classic recipes (shirt/pants ids)
BUILT = os.path.join(ROOT, "assets", "avatars_classic")

# Roblox asset-type id -> set slot (same ids as build_avatar.ACCESSORY_TYPES).
SLOT_NAMES = {8: "hat", 41: "hair", 42: "face_accessory", 43: "neck",
              44: "shoulders", 45: "front", 46: "back", 47: "waist",
              11: "shirt", 12: "pants", 18: "face", 19: "gear"}
REQUIRED_KEYS = ("name", "character", "description", "accessories")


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


def accessory_entry(asset_id, source="bundled"):
    m = asset_meta(asset_id)
    return {"slot": m["slot"], "asset_id": int(asset_id),
            "name": m["name"], "source": source}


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


def new_set(name, character=None, accessories=(), shirt=None, pants=None, description=None):
    """Make a set from Roblox catalog ids. Metadata is public; downloading the
    items themselves (for offline use) is a separate step: sets.py fetch."""
    if not name.replace("_", "").isalnum():
        sys.exit("Use only letters, numbers and _ in the set name (like: elf_hat)")
    data = {
        "name": name.lower().strip(),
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
        "accessories": [accessory_entry(a, "catalog") for a in accessories],
    }
    if shirt:
        data["accessories"].insert(0, {"slot": "shirt", "asset_id": int(shirt),
                                        "name": asset_meta(shirt)["name"], "source": "catalog"})
    if pants:
        data["accessories"].insert(1 if shirt else 0,
                                    {"slot": "pants", "asset_id": int(pants),
                                     "name": asset_meta(pants)["name"], "source": "catalog"})
    return save_set(data)


def apply_set(set_name, as_name=None, build=False, dry_run=False):
    """Write a character recipe from a set, so the character wears it in videos.

    Writes avatars_classic/<name>.json (skin, height, face, shirt/pants ids,
    accessories). With --build it also builds the 3D character in
    assets/avatars_classic/ (needs Roblox installed, like new_character.py).
    """
    data = load_set(set_name)
    name = (as_name or data.get("character") or data["name"]).lower().strip()
    spec = {
        "name": name,
        "role": data.get("description", ""),
        "height": data.get("height") or 1.0,
        "body_colors": data.get("body_colors") or {p: "#F5CDB0" for p in
                        ("head", "torso", "left_arm", "right_arm", "left_leg", "right_leg")},
        "face": data.get("face") or "assets/generated/faces_classic/neutral.png",
        "accessories": [a["asset_id"] for a in data.get("accessories", [])
                        if a.get("slot") not in ("shirt", "pants")],
        "shirt": data.get("shirt_asset_id"),
        "pants": data.get("pants_asset_id"),
    }
    path = os.path.join(CLASSIC, name + ".json")
    if dry_run:
        print(json.dumps(spec, indent=2))
        return path
    os.makedirs(CLASSIC, exist_ok=True)
    json.dump(spec, open(path, "w", encoding="utf8"), indent=2)
    print("Wrote %s from set %r" % (path, set_name))
    if build:
        sys.path.insert(0, ROOT)
        import build_avatar
        build_avatar.build(path, out_root=BUILT)
        print("Built assets/avatars_classic/%s/" % name)
    return path


def fetch_set(set_name):
    """Download every item in a set into assets/cache (needs ROBLOX_API_KEY in
    keys.env for items that aren't already bundled — see CHARACTERS.md)."""
    sys.path.insert(0, ROOT)
    from rbx import fetch
    data = load_set(set_name)
    ids = [a["asset_id"] for a in data.get("accessories", [])]
    for k in ("shirt_asset_id", "pants_asset_id"):
        if data.get(k):
            ids.append(data[k])
    for aid in dict.fromkeys(ids):
        try:
            fetch.fetch(aid)
            print("cached %d" % aid)
        except fetch.NeedKey as e:
            print("SKIPPED %d: %s" % (aid, e))
            return False
    print("Set %r is fully cached." % set_name)
    return True


def main():
    ap = argparse.ArgumentParser(description="Outfit sets for Vic Story Engine (see sets/README.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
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
    s = sub.add_parser("fetch", help="download a set's items into assets/cache (needs ROBLOX_API_KEY)")
    s.add_argument("name")
    s = sub.add_parser("from-character", help="(re)build a set from a character's recipes")
    s.add_argument("name")
    sub.add_parser("validate", help="check every set file")
    a = ap.parse_args()

    if a.cmd == "list":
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
