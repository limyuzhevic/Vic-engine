"""Prop library metadata (no Blender). The geometry lives in render/proplib.py; this file says how big each prop is,
whether it can be held, how a hand holds it, and where the furniture surfaces are in each set.

Use in plan.json:
    "props": [{"prop": "cookie_jar", "on": "dining_table", "x": -3},            # sits on the table top
              {"prop": "lamp_broken", "pos": [1.6, -1.0, 0], "yaw": 30}]        # on the floor
    {"who": "leo", "do": "hold", "item": "controller", "at": "w2", "until": "w9"}   # in the right hand
"""
import math

# name: size (x, y, z studs, base at z=0, front = +y), hand: can be held. Held items use the classic Roblox tool
# hold: the right arm points forward and the item sits upright in the fist, its front (+y) pointing away from the
# body (grip computed by grip()). Optional per-item "grip" (x, y, z in arm space) / "hold_rot" overrides.
PROPS = {
    # hand props
    "controller":   dict(size=(1.4, 0.8, 0.45), hand=True),
    "mug":          dict(size=(0.9, 0.7, 0.9), hand=True),
    "knife":        dict(size=(0.25, 2.0, 0.12), hand=True),
    "soda":         dict(size=(0.55, 0.55, 1.0), hand=True),
    "toothbrush":   dict(size=(0.18, 1.5, 0.2), hand=True),
    "ticket":       dict(size=(1.0, 0.04, 0.55), hand=True),
    "remote":       dict(size=(0.4, 1.3, 0.18), hand=True),
    "cookie":       dict(size=(0.6, 0.6, 0.15), hand=True),
    "pizza_slice":  dict(size=(1.0, 1.4, 0.15), hand=True),
    "homework":     dict(size=(1.3, 1.7, 0.12), hand=True),
    "phone":        dict(size=(0.55, 0.12, 0.95), hand=True),          # built in blender_render._hand_item
    "camera":       dict(size=(1.0, 0.6, 0.65), hand=True),
    "trophy":       dict(size=(1.3, 0.9, 2.0), hand=True),          # gold cup: held up high or stood on a table/floor
    # common story props (2026-12-28: "a giant birthday cake drops on you" had no cake to show)
    "cake":         dict(size=(1.3, 1.3, 1.1), hand=True),          # small round cake with candles, held like a tray
    "cake_slice":   dict(size=(0.8, 1.0, 0.6), hand=True),
    "cupcake":      dict(size=(0.6, 0.6, 0.8), hand=True),
    "gift":         dict(size=(1.1, 1.1, 1.1), hand=True),          # wrapped present with a bow
    "balloon":      dict(size=(1.1, 1.1, 4.2), hand=True, grip=(0.0, 0.0, -1.7)),   # string in the fist, balloon up
    "sandwich":     dict(size=(1.0, 0.9, 0.45), hand=True),
    "ice_cream":    dict(size=(0.6, 0.6, 1.4), hand=True),
    "donut":        dict(size=(0.8, 0.8, 0.3), hand=True),
    "apple":        dict(size=(0.6, 0.6, 0.7), hand=True),
    "book":         dict(size=(1.2, 0.3, 1.5), hand=True),
    "flower":       dict(size=(0.5, 0.5, 1.6), hand=True),
    # storybook fable props (2026-12-29: town rules about money, treasure, magic seeds, keys, crowns...)
    "coin":         dict(size=(0.6, 0.12, 0.6), hand=True),         # big gold coin, held up
    "money_bag":    dict(size=(1.0, 1.0, 1.2), hand=True),          # sack with a $ sign
    "seed":         dict(size=(0.5, 0.5, 0.7), hand=True),          # glowing magic seed
    "key":          dict(size=(0.35, 0.12, 1.3), hand=True),        # big golden key
    "gem":          dict(size=(0.7, 0.7, 0.9), hand=True),          # glowing crystal
    "scroll":       dict(size=(1.3, 0.3, 0.4), hand=True),          # rolled paper with a ribbon
    "lantern":      dict(size=(0.7, 0.7, 1.3), hand=True),          # warm glowing lantern
    "wand":         dict(size=(0.15, 0.15, 1.5), hand=True),        # magic wand with a star
    "crown":        dict(size=(1.0, 1.0, 0.7), hand=True),          # gold crown
    "placeholder_hand": dict(size=(0.8, 0.8, 0.8), hand=True, internal=True),   # unknown held item (never planned)
    # table / floor props
    "lamp":         dict(size=(1.4, 1.4, 3.2)),
    "lamp_broken":  dict(size=(3.0, 2.4, 0.6)),
    "mud":          dict(size=(4.5, 3.5, 0.06)),
    "cookie_jar":   dict(size=(1.3, 1.3, 1.7)),
    "plates_broken": dict(size=(3.2, 2.6, 0.2)),
    "plate_stack":  dict(size=(1.6, 1.6, 0.7)),
    "pizza_box":    dict(size=(2.4, 2.4, 0.5), hand=True),          # held flat, like a tray
    "nest":         dict(size=(1.8, 1.8, 0.7)),
    "night_light":  dict(size=(0.5, 0.25, 0.7)),
    "homework_desk": dict(size=(2.2, 1.6, 0.2)),
    "console":      dict(size=(3.0, 1.6, 2.6)),
    "skateboard":   dict(size=(0.9, 2.8, 0.45)),
    "bike":         dict(size=(0.7, 4.6, 3.0)),
    "swing_set":    dict(size=(10.0, 4.0, 7.0)),
    "bleachers":    dict(size=(12.0, 6.0, 4.5)),
    "stairs":       dict(size=(5.0, 6.0, 3.0)),
    "remote_floor": dict(size=(0.4, 1.3, 0.18)),
    "tray":         dict(size=(1.8, 1.3, 0.55), hand=True),
    # cooties (2026-11-19)
    "marker":       dict(size=(0.5, 0.5, 2.7), hand=True),
    "pool_noodle":  dict(size=(0.64, 5.0, 0.64), hand=True, grip=(0.0, 0.0, -1.7)),
    "oven_mitt":    dict(size=(0.9, 0.7, 1.0), hand=True),
    "mailbag":      dict(size=(1.5, 0.6, 1.4), hand=True),
    "microphone":   dict(size=(1.2, 1.2, 4.9)),
    "soccer_ball":  dict(size=(1.3, 1.3, 1.3)),
    "cereal_bowl":  dict(size=(1.6, 1.6, 0.7)),
    "wedding_arch": dict(size=(8.0, 1.0, 7.8)),
    "rocking_chair": dict(size=(2.2, 2.8, 4.0)),
    "shelf_photo":  dict(size=(3.0, 0.9, 1.4)),
    "sandbox":      dict(size=(9.0, 8.4, 0.9)),
    "slide":        dict(size=(3.0, 11.0, 6.4)),
    "jungle_gym":   dict(size=(6.4, 3.4, 5.0)),
    "exam_bed":     dict(size=(2.7, 6.1, 3.2)),
    "medical_cabinet": dict(size=(4.1, 1.7, 5.2)),
    # the maze (2026-11-20)
    "maze_door":    dict(size=(7.4, 2.0, 36.0)),
    "maze_slab":    dict(size=(16.0, 3.0, 36.0)),
    "door_leaf":    dict(size=(3.6, 0.4, 5.6)),
    "statue_broken": dict(size=(4.4, 4.4, 8.4)),
    "puddle":       dict(size=(4.4, 4.4, 0.1)),
    "fallen_slab":  dict(size=(9.0, 7.0, 7.5)),
    "map_paper":    dict(size=(1.5, 0.05, 1.15), hand=True),
    "map_stack":    dict(size=(2.6, 2.0, 9.8)),
    "map_pile":     dict(size=(3.0, 2.0, 0.4)),
    "pizza_box_open": dict(size=(2.4, 2.4, 2.6), hand=True),
    "finish_ribbon": dict(size=(8.4, 0.6, 4.8)),
    "birthday_cake": dict(size=(2.6, 2.6, 2.9)),                     # big 3-tier cake with candles (drops, gets eaten)
    "gift_pile":    dict(size=(3.2, 2.4, 1.6)),
    "balloon_bunch": dict(size=(2.6, 1.6, 6.0)),
    "coin_pile":    dict(size=(2.6, 2.2, 1.0)),                     # heap of gold coins (money)
    "treasure_chest": dict(size=(2.4, 1.6, 2.0)),                   # open chest of gold
    "flower_pot":   dict(size=(1.0, 1.0, 1.7)),
    "flower_bed":   dict(size=(4.0, 1.4, 1.4)),                     # planter box full of flowers
    "sunflower":    dict(size=(1.4, 1.0, 4.4)),                     # tall sunflower
    "crystal_cluster": dict(size=(2.2, 2.0, 2.6)),                  # glowing crystals (magic, caves)
    "market_stall": dict(size=(4.4, 2.4, 4.0)),                     # striped awning stall with goods
    "fountain":     dict(size=(4.0, 4.0, 3.2)),                     # town-square fountain
    "lantern_post": dict(size=(0.8, 0.8, 4.6)),                     # street lantern
    "magic_seed":   dict(size=(1.2, 1.2, 1.6)),                     # big glowing seed on a pedestal (the treasure)
    "throne":       dict(size=(2.2, 2.0, 3.6)),                     # mayor's / king's golden chair
    "placeholder":  dict(size=(1.6, 1.6, 1.6), internal=True),          # unknown placed prop (never planned)
}
HAND = {k for k, v in PROPS.items() if v.get("hand")}
INTERNAL = {k for k, v in PROPS.items() if v.get("internal")}   # stand-ins the engine uses itself; agents never plan them

# Story words -> a built-in prop (2026-12-28). "birthday cake", "five-layer cake", "massive cake", "present"... resolve to
# a prop the renderer builds instead of crashing the check or forcing the auto-plan fallback.
ALIASES = {
    "birthday_cake": "birthday_cake", "wedding_cake": "birthday_cake", "layer_cake": "birthday_cake",
    "cake": "cake", "cakes": "cake", "slice": "cake_slice", "cake_slice": "cake_slice", "cupcake": "cupcake",
    "cupcakes": "cupcake", "muffin": "cupcake", "present": "gift", "presents": "gift", "gift": "gift", "gifts": "gift",
    "gift_box": "gift", "package": "gift", "parcel": "gift", "balloon": "balloon", "balloons": "balloon",
    "sandwich": "sandwich", "sandwiches": "sandwich", "burger": "sandwich", "hamburger": "sandwich",
    "ice_cream": "ice_cream", "icecream": "ice_cream", "cone": "ice_cream", "donut": "donut", "doughnut": "donut",
    "donuts": "donut", "apple": "apple", "apples": "apple", "book": "book", "books": "book", "flower": "flower",
    "flowers": "flower", "rose": "flower", "pizza": "pizza_slice", "cookies": "cookie", "drink": "soda",
    "coffee": "mug", "cup": "mug", "lamp": "lamp", "ball": "soccer_ball", "football": "soccer_ball",
    "coins": "coin", "gold": "coin_pile", "money": "coin_pile", "cash": "coin_pile", "treasure": "treasure_chest",
    "chest": "treasure_chest", "pot": "flower_pot", "plant": "flower_pot", "plants": "flower_bed", "garden": "flower_bed",
    "sunflowers": "sunflower", "seeds": "seed", "keys": "key", "gems": "gem", "jewel": "gem", "jewels": "gem",
    "crystal": "gem", "crystals": "crystal_cluster", "diamond": "gem", "diamonds": "gem",
    "scrolls": "scroll", "lanterns": "lantern", "torch": "lantern", "wands": "wand", "crowns": "crown",
    "stall": "market_stall", "shop": "market_stall", "market": "market_stall", "fountains": "fountain",
    "streetlight": "lantern_post", "bag": "money_bag", "sack": "money_bag", "purse": "money_bag", "wallet": "money_bag",
    "thrones": "throne",
    "notebook": "homework", "paper": "homework", "letter": "homework", "map": "map_paper", "cereal": "cereal_bowl",
}
BIG_WORDS = {"giant", "huge", "big", "massive", "enormous", "gigantic", "layer", "tier", "tiered", "birthday", "wedding",
             "five", "three", "mega", "monster", "pile"}
HAND_TO_BIG = {"cake": "birthday_cake", "cake_slice": "birthday_cake", "cupcake": "birthday_cake", "gift": "gift_pile",
               "balloon": "balloon_bunch"}
BIG_TO_HAND = {"birthday_cake": "cake", "gift_pile": "gift", "balloon_bunch": "balloon"}

# Big story props that drop / pop in next to a character (2026-12-28 v9: a 4x cake landed on top of the cast and hid
# them). Whoever plans them (director, auto-plan, sets agent), they are capped at STORY_MAX_SCALE and land with their
# nearest edge at least STORY_CLEAR studs from every character's centre.
STORY_BIG = ("birthday_cake", "gift_pile", "balloon_bunch")
STORY_MAX_SCALE = 1.8
STORY_CLEAR = 3.0


def story_scale(name, scale):
    """Cap a big story prop's scale (other props unchanged)."""
    scale = float(scale if scale is not None else 1.0)
    return min(scale, STORY_MAX_SCALE) if name in STORY_BIG else scale


def story_clearance(name, scale):
    """Centre-to-character distance a big story prop needs (its half footprint + STORY_CLEAR), else 0."""
    if name not in STORY_BIG:
        return 0.0
    sx, sy, _sz = size(name)
    return STORY_CLEAR + max(sx, sy) * story_scale(name, scale) / 2.0


def story_spot(name, x, y, scale, chars, bounds=(-14.0, -6.0, 14.0, 4.0)):
    """Nearest spot to (x, y) where a big story prop clears every character position in `chars` [(x, y), ...].
    Moves sideways first (y changes cost 1.5x); stays inside `bounds` (x0, y0, x1, y1). Other props: unchanged."""
    need = story_clearance(name, scale)
    pts = [(float(c[0]), float(c[1])) for c in chars or []]
    if not need or not pts:
        return float(x), float(y)
    if all(math.hypot(cx - x, cy - y) >= need - 1e-6 for cx, cy in pts):
        return float(x), float(y)
    best = None
    x0, y0, x1, y1 = bounds
    n = int(round((x1 - x0) / 0.25))
    m = int(round((y1 - y0) / 0.25))
    for i in range(n + 1):
        xi = x0 + i * 0.25
        for j in range(m + 1):
            yj = y0 + j * 0.25
            if all(math.hypot(cx - xi, cy - yj) >= need for cx, cy in pts):
                d = math.hypot(xi - x, (yj - y) * 1.5)
                if best is None or d < best[0]:
                    best = (d, xi, yj)
    if best is None:                       # crowded stage: the spot farthest from every character
        cand = [(x0 + i * 0.25, y0 + j * 0.25) for i in range(n + 1) for j in range(m + 1)]
        bx, by = max(cand, key=lambda c: min(math.hypot(cx - c[0], cy - c[1]) for cx, cy in pts))
        return round(bx, 2), round(by, 2)
    return round(best[1], 2), round(best[2], 2)


def canon(name, hand=None):
    """Any prop / item name from a plan or a story -> a prop the renderer can build (never raises).
    hand=True: a held item (falls back to a hand-sized version); hand=False: a placed prop (big version when the
    name says giant/birthday/five-layer...); None: whatever matches. Unknown names -> "placeholder(_hand)"."""
    k = str(name or "").strip().lower()
    k = "".join(c if c.isalnum() else "_" for c in k).strip("_")
    while "__" in k:
        k = k.replace("__", "_")
    parts = [x for x in k.split("_") if x]
    hit = k if k in PROPS and k not in INTERNAL else ALIASES.get(k)
    if hit is None:
        for x in reversed(parts):                    # "five_layer_cake" -> cake, "shiny_gold_trophy" -> trophy
            if x in PROPS and x not in INTERNAL:
                hit = x
                break
            if x in ALIASES:
                hit = ALIASES[x]
                break
    if hit is None:
        return "placeholder_hand" if hand else "placeholder"
    big = any(x in BIG_WORDS for x in parts)
    if hand is False and hit in HAND_TO_BIG and (big or hit == "cake"):
        hit = HAND_TO_BIG[hit]
    if hand is True and hit not in HAND:
        hit = BIG_TO_HAND.get(hit, hit if hit in HAND else "placeholder_hand")
    if hand is None and big and hit in HAND_TO_BIG:
        hit = HAND_TO_BIG[hit]
    return hit


def is_placeholder(name):
    return name in INTERNAL

# Furniture tops per set: name -> (x0, y0, x1, y1, z). A prop "on" one gets z = top and x/y clamped inside.
SURFACES = {
    "dining_room": {"dining_table": (-10.0, -8.4, 10.0, -3.6, 3.05)},
    "bedroom": {"desk": (8.7, -0.5, 11.6, 5.3, 3.15), "bed": (-11.4, -8.0, -5.4, 2.0, 2.5)},
    "cafeteria": {"caf_table_l": (-26.0, 3.8, -17.0, 6.2, 3.1), "caf_table_r": (17.0, 3.8, 26.0, 6.2, 3.1)},
    "map_room": {"desk": (-4.0, -4.4, 4.0, -1.6, 3.1)},
}


# Seats per set: name -> (x, y, yaw, h). yaw = the way the sitter faces (0 = toward the camera side +y).
SEATS = {
    "dining_room": {"chair%d" % (i + 1): (x, -10.0, 0.0, 1.55) for i, x in enumerate((-8, -4, 0, 4, 8))},
    "park": {"bench%d" % (i + 1): (x, -4.6, 0.0, 1.45) for i, x in enumerate((-22.0, -6.0, 10.0, 34.0))},
    "school_front": {"bench": (30.0, 3.9, 0.0, 1.6)},
    "bedroom": {"bed": (-5.9, -3.0, -90.0, 2.5)},
    "map_room": {"chair": (0.0, -6.4, 0.0, 1.6)},
}
SWING_SEATS = ((-2.2, 0.0), (2.2, 0.0))       # seat offsets inside a swing_set prop; seat top 1.66


def seat(set_name, name, props=()):
    """-> dict(x, y, yaw, h) for a named seat in the set, or "swing1"/"swing2" on a swing_set prop in the beat."""
    import math
    if name.startswith("swing"):
        k = int(name[5:] or 1) - 1
        for p in props:
            if p.get("prop") == "swing_set":
                ox, oy = SWING_SEATS[k]
                c, s = math.cos(math.radians(p.get("yaw", 0))), math.sin(math.radians(p.get("yaw", 0)))
                x, y = p["pos"][0] + ox * c - oy * s, p["pos"][1] + ox * s + oy * c
                return dict(x=x, y=y, yaw=p.get("yaw", 0), h=1.66)
        raise ValueError("sit on %r: the beat has no swing_set prop" % name)
    x, y, yaw, h = SEATS[set_name][name]
    return dict(x=x, y=y, yaw=yaw, h=h)


def grip(name):
    """-> (loc, rot_deg) of a held item in the right arm's space (arm local -z runs shoulder -> fist, arm local +y
    = world up when the arm points forward)."""
    info = PROPS.get(name, {})
    sx, sy, sz = info.get("size", (0.5, 0.5, 0.5))
    loc = info.get("grip", (0.0, -sz * 0.5 + 0.25, -1.6 - max(0.0, sy / 2 - 0.35)))
    return loc, info.get("hold_rot", (-90.0, 0.0, 0.0))


def size(name):
    return PROPS[name]["size"]


def known(name):
    """True when `name` is a prop-library prop the renderer can build (hand items include phone/camera)."""
    return name in PROPS


def place_on(set_name, on, x=None, y=None):
    """-> (x, y, z) on top of furniture `on` in `set_name` (x/y default to its middle, clamped inside)."""
    x0, y0, x1, y1, z = SURFACES[set_name][on]
    x = (x0 + x1) / 2 if x is None else min(max(x, x0 + 0.5), x1 - 0.5)
    y = (y0 + y1) / 2 if y is None else min(max(y, y0 + 0.5), y1 - 0.5)
    return x, y, z
