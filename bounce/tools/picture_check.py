"""Picture check: does each beat STAGE what its line names? (user rule 2026-11-19)

The vocabulary is bounce/core/picture_words.json. For every word of a beat's text that is in it, the beat must carry
one of the listed kinds of evidence (a set, a named prop, a held item, a verb, a face, a creature, a bus, a crowd).
Waivers: "not_shown": {"word": "why"} in the beat; every waiver is printed so the user sees it.

    problems, waivers, warnings = check_plan(plan_dict)
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
VOCAB = json.load(open(os.path.join(HERE, "..", "core", "picture_words.json"), encoding="utf8"))["entries"]
import sys  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "..", "core"))
import propinfo  # noqa: E402
RENDERABLE_HELD = set(propinfo.HAND) | {"phone", "camera"}            # hand items the renderer builds (proplib + phone/camera)


def _evidence(b):
    ev = set()
    ev.add("set:" + b.get("set", ""))
    for p in b.get("props", []):
        for nm in {p.get("name"), p.get("prop")} - {None}:
            ev.add("prop:" + nm.lower())
            if p.get("prop") or p.get("kind") == "model" or p.get("model"):
                ev.add("model:" + nm.lower())
        if p.get("prop") in ("homework", "homework_desk"):
            ev.add("prop:homework")
        if p.get("prop") and not p.get("model"):
            ev.add("prop:" + propinfo.canon(p["prop"], hand=False))
        for an in (p.get("anims") or []) + [a.get("type") for a in (p.get("anim") or []) if isinstance(a, dict)]:                  # an object that drops / hops / rises on screen (shot plan,
            ev.add("verb:" + {"hop": "jump", "rise": "fly"}.get(an, an))   # sets agent): "the trophy fell" is staged
            if an == "hop":
                ev.add("verb:hop")
    for d in b.get("do", []):
        v = d.get("do")
        ev.add("verb:" + str(v))
        if v == "hold":
            ev.add("held:" + d.get("item", "phone"))
            ev.add("held:" + propinfo.canon(d.get("item", "phone"), hand=True))
            ev.add("held:*")
        if v == "selfie":
            ev.add("held:phone")
            if d.get("sink", 0.3):
                ev.add("verb:sink")
        if v == "photo":
            ev.add("held:" + d.get("item", "camera"))
        if d.get("face"):
            ev.add("face:" + d["face"])
        if v == "sit" and str(d.get("on", "")).startswith("swing"):
            ev.update({"verb:swing", "prop:swing"})
        if v == "sleep":
            ev.update({"verb:lie", "face:sleep"})
        if v in ("eat", "give") and d.get("item"):
            ev.add("held:" + d["item"])
            ev.add("held:" + propinfo.canon(d["item"], hand=True))
            ev.add("held:*")
        if v == "ride":
            ev.add("prop:bike")
        if v == "bug":                                   # cooties stages: 0-1 spots, 2 antennae, 3 wings
            st = float(d.get("to", 1))
            ev.update({"bug:spots"} | ({"bug:antennae"} if st >= 2 else set()) | ({"bug:wings"} if st >= 3 else set()))
        if v == "draw":
            ev.update({"held:" + d.get("item", "marker"), "held:*"})
        if v == "scoop":
            ev.update({"verb:carry", "held:*"})
    for _n, st in (b.get("bugs") or {}).items():
        st = float(st)
        if st > 0:
            ev.update({"bug:spots"} | ({"bug:antennae"} if st >= 2 else set()) | ({"bug:wings"} if st >= 3 else set()))
    if b.get("flying"):
        ev.add("verb:fly")
    if b.get("signs"):
        ev.add("sign")
    for tk in b.get("turkeys", []):
        style = str(tk.get("style", "turkey"))
        ev.add("creature:" + style)
        ev.add("creature:" + style.partition(":")[0])
        if tk.get("walk"):                               # a creature walking counts as walking (the Gatekeeper)
            ev.update({"verb:walk", "verb:run"} if tk.get("speed", 5.5) > 7 else {"verb:walk"})
        if style.partition(":")[0] in ("beetle", "ladybug", "firefly", "cootie", "queen"):  # (dog is not a bug)
            ev.add("creature:bug")
    if b.get("bus") is not None:
        ev.add("bus")
    life = b.get("life", [0, 0])
    if b.get("followers") or (life and sum(life) >= 6):
        ev.add("crowd")
    return ev


def _words(text):
    return [w for w in re.findall(r"[a-z][a-z'\-]*", text.lower())]


NOUN_BEFORE = {"your", "his", "her", "their", "my", "our", "its", "both", "two", "one", "the", "a", "an", "left", "right",
               "own", "bare", "raised", "free", "other", "each", "with", "helping", "shake", "clap", "clapping", "claps"}


def check_beat(b):
    """-> (missing [(word, need)], waived [(word, why)], warnings [str])"""
    ev = _evidence(b)
    wl = _words(b["text"])
    words = set(wl)
    for w in ("hand", "hands"):                  # "clap your hands" / "with one hand" = the noun, not "hands it over"
        if w in words and all(j > 0 and wl[j - 1] in NOUN_BEFORE for j, x in enumerate(wl) if x == w):
            words.discard(w)
    waive = {k.lower(): v for k, v in (b.get("not_shown") or {}).items()}
    missing, waived, warn = [], [], []
    for e in VOCAB:
        hit = next((w for w in e["words"] if w in words), None)
        if hit is None:
            continue
        ok = any(all(part in ev for part in need.split("+")) for need in e["need"])
        if ok:
            continue
        key = next((w for w in e["words"] if w in waive), None)
        if key:
            waived.append((hit, waive[key]))
        else:
            missing.append((hit, " or ".join(e["need"])))
    for p in b.get("props", []):
        if p.get("name") and not (p.get("prop") or p.get("kind") == "model" or p.get("model")):
            warn.append("prop %r is a plain box (looks like a placeholder)" % p["name"])
    return missing, waived, warn


HELD_VERBS = ("hold", "eat", "give", "photo")


def prop_report(b):
    """Props / held items in beat `b` that are not built-in names -> [(kind, message)]. kind "substitute": the engine
    renders the nearest built-in prop ("birthday cake" -> birthday_cake); kind "placeholder": nothing matches, so a
    placeholder crate stands in (a soft problem: the check counts it, the render never crashes)."""
    out = []
    for d in b.get("do", []):
        v = d.get("do")
        if v not in HELD_VERBS:
            continue
        item = d.get("item", "camera" if v == "photo" else "phone" if v == "hold" else None)
        if item is None or item in RENDERABLE_HELD:
            continue
        new = propinfo.canon(item, hand=True)
        if propinfo.is_placeholder(new):
            out.append(("placeholder", "held item %r (%s) is not a built-in hand item: a placeholder crate stands in; use "
                        "one of %s, or a model the sets agent fetches" % (item, v, ", ".join(sorted(RENDERABLE_HELD - propinfo.INTERNAL)))))
        else:
            out.append(("substitute", "held item %r (%s) -> built-in %r" % (item, v, new)))
    for p in b.get("props", []):
        if p.get("prop") and not (p.get("kind") == "model" or p.get("model")) and not propinfo.known(p["prop"]):
            new = propinfo.canon(p["prop"], hand=False)
            if propinfo.is_placeholder(new):
                out.append(("placeholder", "prop %r is not in the prop library: a placeholder crate stands in; use a "
                            "built-in prop or a model the sets agent fetches" % p["prop"]))
            else:
                out.append(("substitute", "prop %r -> built-in %r" % (p["prop"], new)))
    return out


def unknown_props(b):
    """Messages for props / held items that only a placeholder can stand in for (see prop_report)."""
    return [m for k, m in prop_report(b) if k == "placeholder"]


def check_plan(plan):
    out = []
    for i, b in enumerate(plan["beats"]):
        m, w, x = check_beat(b)
        out.append((i, m, w, x))
    return out


if __name__ == "__main__":
    import sys
    p = json.load(open(sys.argv[1], encoding="utf8"))
    bad = 0
    for i, m, w, x in check_plan(p):
        for word, need in m:
            bad += 1
            print("beat %2d PICTURE: line says %r but the beat stages none of: %s" % (i, word, need))
        for word, why in w:
            print("beat %2d waived %r: %s" % (i, word, why))
        for s in x:
            print("beat %2d warn: %s" % (i, s))
    print(bad, "picture problem(s)")
