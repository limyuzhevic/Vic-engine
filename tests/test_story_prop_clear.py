"""Offline test (no Blender, no network): big story props never hide the cast (2026-12-28 v9).
birthday_cake / gift_pile / balloon_bunch are capped at propinfo.STORY_MAX_SCALE (~1.8x) and land with their edge at
least propinfo.STORY_CLEAR (~3) studs from every character, whoever planned them (director plan, auto-plan, sets agent)."""
import json, math, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT] + [os.path.join(ROOT, "bounce", d) for d in ("core", "tools", "moves", "camera")]
import propinfo  # noqa: E402

P = propinfo
assert P.STORY_MAX_SCALE <= 1.8 and P.STORY_CLEAR >= 3.0
assert P.story_scale("birthday_cake", 4.0) == 1.8 and P.story_scale("birthday_cake", 1.2) == 1.2
assert P.story_scale("gift_pile", 3) == 1.8 and P.story_scale("balloon_bunch", 2.5) == 1.8
assert P.story_scale("statue", 4.0) == 4.0                  # other props untouched
chars = [(-3.5, 0.0), (3.5, 0.0)]
for name in P.STORY_BIG:
    need = P.story_clearance(name, 4.0)
    x, y = P.story_spot(name, 0.0, -0.6, 4.0, chars)
    assert all(math.hypot(cx - x, cy - y) >= need - 1e-6 for cx, cy in chars), (name, x, y)
    sx, sy, _ = P.size(name)
    assert min(math.hypot(cx - x, cy - y) for cx, cy in chars) - max(sx, sy) * 1.8 / 2 >= 3.0 - 1e-6
assert P.story_spot("statue", 0.0, 0.0, 4.0, chars) == (0.0, 0.0)
assert P.story_spot("birthday_cake", 9.0, 0.0, 1.0, chars) == (9.0, 0.0)   # already clear: unchanged

# director plan through plan_story: a 4x cake dropped right on Leo
import plan_story  # noqa: E402
plan = {"cast": {"leo": "red", "mia": "blue"},
        "beats": [{"text": "a giant birthday cake drops right on top of Leo today", "set": "baseplate",
                   "place": {"leo": [0, 0, 0], "mia": [4, 0, 0]}, "do": [],
                   "props": [{"prop": "birthday_cake", "pos": [0.5, -0.4, 0], "scale": 4.0,
                              "anim": [{"type": "drop", "at": "w4", "height": 9}]},
                             {"prop": "gift_pile", "pos": [4, 0, 0], "scale": 3.0, "show": "w2"}]}]}
import shutil, tempfile  # noqa: E402
clip = tempfile.mkdtemp(prefix="_test_story_prop_clear")
try:
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    S = plan_story.build_beat(plan_story.Plan(clip), 0)
    actors = [p for p in S.props if p.get("kind") == "lib" and p["prop"] in P.STORY_BIG]
    assert len(actors) == 2, S.props
    who = [(a.value("root.x", 1.5), a.value("root.y", 1.5)) for a in S.actors] if hasattr(S, "actors") else chars
    if isinstance(getattr(S, "actors", None), dict):
        who = [(a.value("root.x", 1.5), a.value("root.y", 1.5)) for a in S.actors.values()]
    for lp in actors:
        sx, sy, _ = P.size(lp["prop"])
        assert lp["scale"] <= 1.8 and max(lp["size"][:2]) <= max(sx, sy) * 1.8 + 1e-6, lp
        for k in lp.get("path") or []:
            assert len(k) < 7 or k[6] <= 1.8 + 1e-6, k
        pts = [(k[1], k[2]) for k in lp.get("path") or []] or [lp["pos"][:2]]
        for x, y in pts:
            gap = min(math.hypot(cx - x, cy - y) for cx, cy in [(0, 0), (4, 0)]) - max(sx, sy) * lp["scale"] / 2
            assert gap >= 3.0 - 1e-6, (lp["prop"], x, y, gap)
finally:
    shutil.rmtree(clip, ignore_errors=True)

# sets agent built-in placement: capped + clear of the actor
import sets_agent  # noqa: E402
plan = {"beats": [{"text": "a giant birthday cake drops on you", "set": "school_front", "place": {"leo": [0, 0.5, 0]}}]}
sets_agent.place_builtin(plan, {"name": "birthday cake", "height": 12,
                                "uses": [{"beat": 0, "pos": [0.5, 0], "anim": [{"type": "drop", "at": "w4"}]}]},
                         "birthday_cake")
pr = plan["beats"][0]["props"][0]
assert pr["scale"] <= 1.8, pr
assert math.hypot(pr["pos"][0] - 0, pr["pos"][1] - 0.5) >= P.story_clearance("birthday_cake", pr["scale"]) - 1e-6, pr

# engine auto-plan: dropped cake beside the character is clear too
sys.path.insert(0, ROOT)
import make_video  # noqa: E402
ap = make_video.auto_stage("In this town, every time you clap, a giant birthday cake falls on you. Leo clapped.")
for b in ap["beats"]:
    for prp in b.get("props", []):
        if prp.get("prop") in P.STORY_BIG:
            need = P.story_clearance(prp["prop"], prp.get("scale", 1.0))
            for x, y, *_ in b["place"].values():
                assert math.hypot(prp["pos"][0] - x, prp["pos"][1] - y) >= need - 1e-6, (prp, b["place"])
print("ALL PASSED")
