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
print("ALL PASSED")
