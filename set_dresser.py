"""Set dresser + set gate (2026-12-29). Vic: "the sets maker is slacking off: it makes almost nothing and no animations."

Every beat of a plan gets a fully dressed set: several built-in props behind and beside the cast (chosen for the
place and the mood), mood lighting (dark / fog for spooky scenes), and animated elements tied to the narrated words:
a door creaks open, a chair rocks, a lamp shakes, objects hop and fall on the scare word, the lights flicker.
Used by story_format.compile_spec (every spec story) and by sets_agent.py (any plan).

    plan = dress_plan(plan, mood="spooky")     idempotent (beats already dressed are left alone)
    problems = dress_problems(plan)            the gate: [(beat, msg)] for too few props / zero animations / no mood

    python set_dresser.py <plan.json> [--mood spooky|day] [--write]
"""
import argparse
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "bounce", "core")]
import propinfo  # noqa: E402

MIN_PROPS = 4          # gate: props + creatures on screen per beat (story props count)
MIN_ANIMS = 2          # gate: 2+ animated props / creatures / light effects per beat (Vic 2026-12-29: 2-3 on the narrated words)
SPOOKY_MIN_ANIMS = 2   # spooky beats: at least two animated elements (one tied to a narrated word)

# what each place is dressed with: (prop, scale, animation kinds that suit it)
PALETTE = {
    "park":          [("swing_set", 0.8, "sway"), ("rocking_chair", 1.0, "rock"), ("lamp", 1.2, "shake"), ("nest", 1.0, "hop"),
                      ("soccer_ball", 1.0, "roll"), ("statue_broken", 0.55, "shake"), ("puddle", 0.8, None), ("flower", 1.4, "hop")],
    "school_front":  [("lamp", 1.3, "shake"), ("bike", 1.0, "shake"), ("skateboard", 1.0, "roll"), ("statue_broken", 0.55, "shake"),
                      ("door_leaf", 1.0, "door"), ("soccer_ball", 1.0, "roll"), ("puddle", 0.8, None), ("nest", 1.0, "hop")],
    "school_hall":   [("door_leaf", 1.0, "door"), ("lamp", 1.2, "shake"), ("trophy", 1.2, "hop"), ("book", 1.3, "fly"),
                      ("shelf_photo", 1.0, "shake"), ("homework", 1.4, "fly"), ("plate_stack", 1.0, "hop"), ("map_pile", 0.8, None)],
    "school_hall_night": None,
    "cafeteria":     [("plate_stack", 1.0, "hop"), ("cookie_jar", 1.0, "shake"), ("tray", 1.4, "fly"), ("lamp", 1.2, "shake"),
                      ("door_leaf", 1.0, "door"), ("plates_broken", 1.0, None), ("cereal_bowl", 1.0, "hop"), ("soda", 1.4, "hop")],
    "bedroom":       [("lamp", 1.0, "shake"), ("rocking_chair", 0.9, "rock"), ("door_leaf", 1.0, "door"), ("book", 1.3, "fly"),
                      ("night_light", 1.6, None), ("console", 0.8, "shake"), ("shelf_photo", 1.0, "shake"), ("remote_floor", 1.0, None)],
    "dining_room":   [("plate_stack", 1.0, "hop"), ("cookie_jar", 1.0, "shake"), ("lamp", 1.1, "shake"), ("rocking_chair", 0.9, "rock"),
                      ("door_leaf", 1.0, "door"), ("mug", 1.6, "hop"), ("plates_broken", 1.0, None), ("shelf_photo", 1.0, "shake")],
    "driveway":      [("bike", 1.0, "shake"), ("lamp", 1.3, "shake"), ("skateboard", 1.0, "roll"), ("door_leaf", 1.0, "door"),
                      ("rocking_chair", 1.0, "rock"), ("puddle", 0.8, None), ("soccer_ball", 1.0, "roll"), ("nest", 1.0, "hop")],
    "doctor_office": [("medical_cabinet", 0.8, "shake"), ("lamp", 1.1, "shake"), ("door_leaf", 1.0, "door"), ("book", 1.3, "fly"),
                      ("plate_stack", 0.8, "hop"), ("shelf_photo", 1.0, "shake"), ("mug", 1.5, "hop"), ("night_light", 1.6, None)],
    "north_pole":    [("gift_pile", 1.0, "hop"), ("lamp", 1.2, "shake"), ("rocking_chair", 1.0, "rock"), ("gift", 1.4, "fly"),
                      ("balloon_bunch", 0.8, "sway"), ("door_leaf", 1.0, "door"), ("nest", 1.0, "hop"), ("cookie_jar", 1.0, "shake")],
}
# storybook fable sets (2026-12-29)
PALETTE["town_square"] = [("flower_pot", 1.2, "hop"), ("lantern_post", 1.0, "shake"), ("market_stall", 0.8, "shake"),
                          ("coin_pile", 0.9, "hop"), ("flower_bed", 0.9, None), ("balloon_bunch", 0.8, "sway"),
                          ("bike", 1.0, "shake"), ("fountain", 0.6, None)]
PALETTE["cave"] = [("crystal_cluster", 1.0, "shake"), ("treasure_chest", 0.9, "hop"), ("coin_pile", 0.9, "hop"),
                   ("lantern", 1.5, "fly"), ("gem", 1.4, "fly"), ("flower_pot", 1.0, "hop"), ("sunflower", 0.8, "sway"),
                   ("crystal_cluster", 0.7, None)]
PALETTE["school_hall_night"] = PALETTE["school_hall"]
PALETTE["playground"] = PALETTE["park"]
DEFAULT_PALETTE = PALETTE["park"]

# mood lighting per set (plan beat "look": a look name or a dict over the set's own look)
FOG_OUT = dict(color="#1a2430", start=6.0, scale=26.0, max=0.8)
FOG_IN = dict(color="#141a26", start=4.0, scale=20.0, max=0.6)
SPOOKY_LOOK = {
    "park": {"base": "night", "haze": FOG_OUT}, "school_front": {"base": "night", "haze": FOG_OUT},
    "driveway": {"base": "night", "haze": FOG_OUT}, "north_pole": {"base": "night", "haze": FOG_OUT},
    "playground": {"base": "night", "haze": FOG_OUT},
    "school_hall": {"base": "hall_night", "haze": FOG_IN}, "cafeteria": {"base": "hall_night", "haze": FOG_IN},
    "school_hall_night": {"base": "hall_night", "haze": FOG_IN},
    "bedroom": {"base": "hall_night", "haze": FOG_IN, "lights": 0.3},
    "dining_room": {"base": "hall_night", "haze": FOG_IN, "lights": 0.3},
    "doctor_office": {"base": "hall_night", "haze": FOG_IN, "lights": 0.3},
}
SCARE_VERBS = {"shock", "vanish", "show", "fall", "fall_back", "drop", "pop", "sink", "fly", "turkey", "jump", "run"}


def _stage(set_name):
    try:
        import setinfo
        st = (setinfo.get(set_name) or {}).get("stage")
        if st:
            return tuple(st)
    except Exception:  # noqa: BLE001
        pass
    return (-12.0, -3.0, 12.0, 4.0)


def _words(text):
    return [w for w in str(text).split() if w.strip()]


def mood_look(set_name, mood):
    """Plan beat "look" for a mood: {"base": look name, ...keys over it} (render/sets.look_for), or None."""
    if mood != "spooky":
        return None
    return json.loads(json.dumps(SPOOKY_LOOK.get(set_name, {"base": "night", "haze": FOG_OUT})))


def _cue_index(v):
    m = re.match(r"w(\d+)", str(v))
    return int(m.group(1)) if m else 0


def _anim_for(kind, cue, z=0.0):
    """Animation keys (sets_agent.compile_anim types) for a dressing prop's kind, on a word cue."""
    if kind == "door":
        return [{"type": "spin", "at": cue, "turns": 0.25, "dur": 0.9}]          # creaks open a quarter turn
    if kind == "rock":
        return [{"type": "shake", "at": cue, "dur": 2.4}]
    if kind == "sway":
        return [{"type": "shake", "at": cue, "dur": 1.6}]
    if kind == "shake":
        return [{"type": "shake", "at": cue, "dur": 0.9}]
    if kind == "hop":
        return [{"type": "hop", "at": cue, "height": 1.6}, {"type": "hop", "at": cue + "+0.5", "height": 1.0}]
    if kind == "fly":
        return [{"type": "rise", "at": cue, "height": 3.5, "dur": 0.9}, {"type": "spin", "at": cue + "+0.2", "turns": 1, "dur": 0.9}]
    if kind == "roll":
        return [{"type": "move", "at": cue, "to": None, "dur": 1.2}]
    return []


def dress_beat(b, i, mood="day", cast=(), seed=0):
    """Dress one beat in place. Returns a list of what was added."""
    if b.get("dressed"):
        return []
    set_name = b.get("set", "park")
    x0, y0, x1, y1 = _stage(set_name)
    words = _words(b.get("text", ""))
    nw = max(1, len(words))
    actors = [(v[0], v[1]) for v in (b.get("place") or {}).values()]
    actors += [(d["to"][0], d["to"][1]) for d in b.get("do", []) if isinstance(d.get("to"), (list, tuple)) and len(d["to"]) >= 2]
    ax = [p[0] for p in actors] or [0.0]
    cx = sum(ax) / len(ax)
    props = b.setdefault("props", [])
    have = {p.get("prop") for p in props}
    pal = [p for p in (PALETTE.get(set_name) or DEFAULT_PALETTE) if p[0] not in have]
    k0 = (seed * 3 + i * 2) % max(1, len(pal))
    pal = pal[k0:] + pal[:k0]
    added = []
    # background row behind the cast (-y = away from the camera side) and two flanks
    # every slot is BEHIND the cast (the cameras sit in front, +y): a prop level with the cast ends up on a lens line
    # when the camera swings to the side (the statue/swing-set BLOCKs of 29 Dec)
    creatures = [(t["at"][0], t["at"][1]) for t in b.get("turkeys", []) if isinstance(t.get("at"), (list, tuple)) and len(t["at"]) >= 2]
    ay = min([p[1] for p in actors] or [0.0])
    back = min(y0 + 1.2, ay - 2.2)
    xs = [p[0] for p in actors] or [0.0]
    lo_x, hi_x = min(xs + [cx]), max(xs + [cx])
    slots = [(lo_x - 2.9, back), (hi_x + 3.0, back + 0.2), (cx - 1.0, min(y0 + 0.9, ay - 2.4)), (cx + 2.4, min(y0 + 1.0, ay - 2.4)),
             (lo_x - 6.5, back - 0.3), (hi_x + 6.6, back - 0.3),
             (cx - 3.6, back - 1.4), (cx + 4.4, back - 1.2), (cx + 0.6, back - 2.2), (cx - 6.0, back - 2.0)]
    need = max(0, MIN_PROPS + 1 - len([p for p in props if p.get("prop") or p.get("model")]))
    need = max(need, 4)                    # 4+ props every beat (Vic 2026-12-29), any mood
    # scare / event words of this beat (where the set reacts)
    cues = sorted({_cue_index(d.get("at")) for d in b.get("do", []) if isinstance(d.get("at"), str)
                   and d.get("do") in SCARE_VERBS}) or sorted({_cue_index(d.get("at")) for d in b.get("do", [])
                                                               if isinstance(d.get("at"), str)}) or [min(2, nw - 1)]
    n_anim = 0
    # tall things go on the flanks; the slots right behind the cast only take low props (never block the lens), and so
    # does a flank that a narrow room squeezes in right behind the group
    low = [p for p in pal if propinfo.size(p[0])[2] * p[1] <= 1.8]
    tall = [p for p in pal if p not in low]
    placed = 0
    for k, (sx, sy) in enumerate(slots):
        if placed >= need:
            break
        sx = max(x0 + 1.5, min(x1 - 1.5, sx))
        sy = max(y0 + 0.6, min(y1 - 0.6, sy))
        inner = k in (2, 3) or (lo_x - 2.5 < sx < hi_x + 2.5 and sy > ay - 4.0)   # far back (4+ studs) is fine
        src = low if inner else (tall or low)
        if not src:
            continue
        prop, sc, kind = src.pop(0)
        sz = propinfo.size(prop)
        r = max(sz[0], sz[1]) * sc / 2 + 1.0
        if any(math.hypot(sx - a, sy - b_) < r for a, b_ in actors):         # never on top of the cast
            sx = sx - 3.0 if sx < cx else sx + 3.0
            sx = max(x0 + 1.5, min(x1 - 1.5, sx))
        if any(math.hypot(sx - a, sy - b_) < r + 1.5 for a, b_ in creatures):  # nor inside a monster / dog
            continue
        pr = {"prop": prop, "name": prop, "pos": [round(sx, 2), round(sy, 2), 0], "yaw": (15 * (k % 3) - 15),
              "scale": sc, "dressing": True}
        if kind and n_anim < 3:            # 2-3 animated props on the narrated words
            ci = cues[n_anim] if n_anim < len(cues) else min(nw - 1, cues[-1] + 3 * (n_anim - len(cues) + 1))
            cue = "w%d" % ci
            an = _anim_for(kind, cue)
            for a in an:
                if a["type"] == "move":
                    a["to"] = [round(sx + (2.5 if sx < cx else -2.5), 2), round(sy, 2)]
            if an:
                pr["anim"] = an
                n_anim += 1
        props.append(pr)
        placed += 1
        added.append(prop + (" (" + kind + " @" + pr["anim"][0]["at"] + ")" if pr.get("anim") else ""))
    if mood == "spooky":
        if not b.get("look"):
            b["look"] = mood_look(set_name, mood)
        fx = b.setdefault("fx", [])
        if not any(f.get("type") == "flicker" for f in fx):
            fx.append({"type": "flicker", "at": "w%d" % cues[0]})          # the lights flicker on the scare word
            added.append("flicker @w%d" % cues[0])
    b["life"] = [1, 0] if mood == "spooky" else b.get("life", [2, 1])        # spooky: almost nobody around
    b["dressed"] = mood
    return added


def dress_plan(plan, mood="day", seed=0):
    out = []
    cast = list((plan.get("cast") or {}).keys())
    for i, b in enumerate(plan.get("beats", [])):
        a = dress_beat(b, i, mood=mood, cast=cast, seed=seed)
        if a:
            out.append("beat %d: %s" % (i, ", ".join(a)))
    plan["dressed"] = mood
    return out


def dress_problems(plan):
    """The set gate: [(beat, message)]. A beat fails with fewer than MIN_PROPS props/creatures on screen, with no
    animated element, or (spooky) with no mood lighting or fewer than SPOOKY_MIN_ANIMS animated elements."""
    P = []
    mood = plan.get("dressed") or plan.get("mood") or "day"
    for i, b in enumerate(plan.get("beats", [])):
        props = [p for p in b.get("props", []) if (p.get("prop") or p.get("model")) and not str(p.get("prop", "")).startswith("placeholder")]
        n = len(props) + len(b.get("turkeys", []))
        anims = len([p for p in props if p.get("anim") or p.get("path")]) + len([t for t in b.get("turkeys", []) if t.get("walk") or t.get("z_keys")]) \
            + len(b.get("fx", []))
        if n < MIN_PROPS:
            P.append((i, "set dressing: %d props on screen (needs %d+)" % (n, MIN_PROPS)))
        need_a = SPOOKY_MIN_ANIMS if mood == "spooky" else MIN_ANIMS
        if anims < need_a:
            P.append((i, "set animation: %d animated elements (needs %d+: moving props, doors, flicker...)" % (anims, need_a)))
        if mood == "spooky" and not b.get("look"):
            P.append((i, "set mood: spooky beat with no dark/fog lighting"))
    return P


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--mood", default="day")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf8"))
    for line in dress_plan(plan, a.mood):
        print(line)
    for i, m in dress_problems(plan):
        print("SETS: beat %d %s" % (i, m))
    if a.write:
        json.dump(plan, open(a.plan, "w", encoding="utf8"), indent=1)


if __name__ == "__main__":
    main()
