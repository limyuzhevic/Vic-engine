"""story_format (2026-12-29): spec check + compile + bare-script fallback. Run: python tests/test_story_format.py"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import story_format as F  # noqa: E402

spec = json.load(open(os.path.join(ROOT, "examples", "story_spec", "laugh_race.json"), encoding="utf8"))
assert F.check(spec) == [], F.check(spec)
p1, p2 = F.compile_spec(spec), F.compile_spec(spec)
assert json.dumps(p1) == json.dumps(p2), "compile must be deterministic"
assert len({b["set"] for b in p1["beats"]}) in (2, 3)
for b, sb in zip(p1["beats"], spec["beats"]):
    assert b["text"] == sb["line"] and b["shots"], b
# every event is staged on the word that says it
b0 = p1["beats"][0]
assert {"who": "leo", "do": "fly", "h": 4.5, "at": "w8"} in b0["do"], b0["do"]
# a wrong anchor ("fly" on "into") is re-anchored to the word that says it
s2 = copy.deepcopy(spec)
s2["beats"][0]["events"][1] = {"event": "fly", "who": "leo", "word": "into", "word_index": 11}
fx = F.anchor(s2)
assert s2["beats"][0]["events"][1]["word_index"] == 8 and fx, fx
# one location, no loophole, an unshowable claim -> problems
s3 = copy.deepcopy(spec)
for b in s3["beats"]:
    b["set"] = "park"
s3["beats"][5]["arc"] = "problem"
s3["beats"][2]["line"] = "At the starting line, a dog stole his shoe and Leo giggled."
codes = {p[1] for p in F.check(s3)}
assert {"LOCATIONS", "ARC", "UNSHOWABLE"} <= codes, codes
# bare-script fallback: 2-3 sets, every claim word staged, unshowable words reported
txt = ("In this town, every time you whistle, a stray dog steals your shoe. Leo whistled at the park and lost his "
       "favorite sneaker to a fast puppy. Then he whistled again and lost the other one. But the rule only says "
       "whistling out loud, it never mentions humming a tune. So Leo hummed his favorite song while walking past the "
       "pack of dogs. Now all the kids hum their tunes and get to keep their shoes safe.")
fs = F.spec_from_script(txt)
assert 2 <= len({b["set"] for b in fs["beats"]}) <= 3
assert any(e["event"] == "dog" for e in fs["beats"][0]["events"])
assert "UNSHOWABLE" in {p[1] for p in F.check(fs)}
pl = F.compile_spec(fs)
assert any(t.get("style") == "dog" for b in pl["beats"] for t in b.get("turkeys", []))
cat = F.catalog()
json.dumps(cat, default=list)
assert "disney4" in cat["formats"] and "fly" in cat["events"]
# set dresser + gate (2026-12-29)
import set_dresser as SD  # noqa: E402
bare = {"cast": {"leo": "red"}, "beats": [{"text": "Leo ran to the door and gasped loudly.", "set": "school_hall",
         "place": {"leo": [0, 0.5, 0]}, "do": [{"who": "leo", "do": "run", "to": [3, 0.5], "at": "w1"},
                                              {"who": "leo", "do": "shock", "at": "w5"}]}], "dressed": "spooky"}
assert SD.dress_problems(bare), "an undressed beat must fail the set gate"
bare.pop("dressed")
SD.dress_plan(bare, mood="spooky")
assert not SD.dress_problems(bare), SD.dress_problems(bare)
b = bare["beats"][0]
assert len(b["props"]) >= 4 and sum(1 for p in b["props"] if p.get("anim")) >= 2 and b.get("look") and b.get("fx"), b
assert len({p["anim"][0]["at"] for p in b["props"] if p.get("anim")}) >= 2, "animations spread over the narrated words"
sp = copy.deepcopy(spec); sp["format"] = "spooky4"
pl = F.compile_spec(sp)
assert pl["dressed"] == "spooky" and not SD.dress_problems(pl)
assert all(bb.get("look") for bb in pl["beats"])
# spooky set geometry (2026-12-29 v12): nothing in front of the cast, one monster beside the group, Leo never hidden
import propinfo  # noqa: E402
ms = copy.deepcopy(spec); ms["format"] = "spooky4"
ms["beats"][0]["line"] = "In this town, Leo walked to school where the lights flicker and a shadow monster appears."
ms["beats"][0]["events"] = []
F.anchor(ms); F.autostage_claims(ms)
mp = F.compile_spec(ms)
b0 = mp["beats"][0]
assert len(b0.get("turkeys", [])) == 1, b0.get("turkeys")          # "shadow monster": one monster, not two
assert not any(d.get("do") in ("hide", "show") and d.get("who") == "leo" for d in b0["do"]), b0["do"]
assert "leo" not in json.dumps(b0.get("hidden", [])), b0
mxs = [v[0] for v in b0["place"].values()] + [d["to"][0] for d in b0["do"] if isinstance(d.get("to"), list)]
mx = b0["turkeys"][0]["at"][0]
assert mx > max(mxs) + 3 or mx < min(mxs) - 3, (mx, mxs)            # beside the group, never in it
for bb in mp["beats"] + pl["beats"]:
    ys = [v[1] for v in bb["place"].values()] + [d["to"][1] for d in bb["do"] if isinstance(d.get("to"), list)]
    xs = [v[0] for v in bb["place"].values()] + [d["to"][0] for d in bb["do"] if isinstance(d.get("to"), list)]
    for pr in bb.get("props", []):
        if not pr.get("dressing"):
            continue
        assert pr["pos"][1] <= min(ys) - 2.0, ("dressing prop level with / in front of the cast", pr, ys)
        tall = propinfo.size(pr["prop"])[2] * pr.get("scale", 1) > 1.8
        if tall and pr["pos"][1] > min(ys) - 4.0:                      # tall props: on the flanks or far back
            assert pr["pos"][0] <= min(xs) - 2.5 or pr["pos"][0] >= max(xs) + 2.5, ("tall prop right behind the cast", pr, xs)
    for sh in bb["shots"]:                                             # reaction cuts on two people: wide, front-on
        if isinstance(sh["on"], list) and len(sh["on"]) == 2 and sh.get("world_az"):
            assert sh["size"] == "wide" and abs(sh["az"]) <= 20, sh
# a single-subject shot after the subject turned sideways is framed from the front, on the side they face
fb = {"cast": {"leo": "red", "mia": "girl"}, "beats": []}
sh = [{"at": "w4", "on": "leo", "size": "medium", "az": 45}, {"at": "w5", "on": "leo", "size": "wide", "az": 45, "follow": True}]
F._face_front(sh, [{"who": "leo", "do": "give", "to": "mia", "item": "book", "at": "w1"},
                   {"who": "leo", "do": "walk", "to": [-6, 0.6], "at": "w5"}], {"leo": [-2, 0.6, 0], "mia": [2, 0.4, 0]})
assert sh[0]["world_az"] and sh[0]["az"] == -30, sh[0]                  # faces mia (+x): camera front, toward +x
assert sh[1]["az"] == -45 and not sh[1].get("world_az"), sh[1]          # walking to -x: the follow cam stays ahead
print("ALL PASSED")
