"""Offline test (no Blender, no network): common story props (2026-12-28).
The 28 Dec 15:00 Short said "a giant birthday cake drops on you" but the engine had no cake: the sets agent's Roblox
fetch failed, the plan fell back to the auto-plan, and the cake (and Leo) never appeared on screen. Now:
 - cake / birthday_cake / gift / balloon / sandwich ... are built-in hand or placed props (capabilities list them);
 - any story name resolves to the nearest built-in prop (propinfo.canon), unknown names to a placeholder crate;
 - a library prop takes "anim" (drop / hop / rise ...) like sets-agent models, and the picture check counts it;
 - the sets agent uses a built-in prop before any Roblox search;
 - the engine auto-plan keeps the story's own named characters and shows its key objects;
 - the clap verb exists and "clap" is a picture word."""
import json, os, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "bounce", "core"), os.path.join(ROOT, "bounce", "tools")]
import propinfo  # noqa: E402
import picture_check  # noqa: E402

# 1. inventory + builders
import re  # noqa: E402
src = open(os.path.join(ROOT, "bounce", "render", "proplib.py"), encoding="utf8").read()
names = set(" ".join(re.findall(r'"([^"]*)"', src[src.index("BUILDERS = {"):src.index(".split()}")])).split())
for k in propinfo.PROPS:
    if k not in ("phone", "camera"):
        assert ("def %s(k" % k) in src and k in names, "no builder for " + k
caps = json.load(open(os.path.join(ROOT, "capabilities.json"), encoding="utf8"))
for k in ("cake", "cake_slice", "cupcake", "gift", "balloon", "sandwich", "ice_cream", "donut", "apple", "book", "flower"):
    assert k in propinfo.HAND and k in caps["hand_items"], k
for k in ("birthday_cake", "gift_pile", "balloon_bunch"):
    assert k in caps["placed_props"], k
assert "placeholder" not in caps["placed_props"] and "placeholder_hand" not in caps["hand_items"]
assert "clap" in caps["verbs"]
assert any("cake" in w for w, _n in caps["picture_words"]) and any("clap" in w for w, _n in caps["picture_words"])

# 2. names -> built-in props
C = propinfo.canon
assert C("birthday cake", hand=False) == "birthday_cake"
assert C("five-layer cake", hand=False) == "birthday_cake" and C("massive cake") == "birthday_cake"
assert C("cake", hand=True) == "cake" and C("birthday_cake", hand=True) == "cake"
assert C("present", hand=True) == "gift" and C("balloons") == "balloon" and C("gold trophy") == "trophy"
assert C("rocket ship", hand=True) == "placeholder_hand" and C("space cow", hand=False) == "placeholder"

# 3. picture check: a dropping cake prop covers "cake" + "fall"; an unknown prop is a placeholder, not a crash
b = {"text": "a giant birthday cake is said to fall right on top of you",
     "props": [{"prop": "birthday cake", "pos": [2, 0, 0], "anim": [{"type": "drop", "at": "w8"}]}], "do": []}
m, _w, _x = picture_check.check_beat(b)
assert not m, m
rep = picture_check.prop_report(b)
assert rep and rep[0][0] == "substitute", rep
assert picture_check.unknown_props({"text": "x", "props": [{"prop": "space_cow"}], "do": []})
b2 = {"text": "Leo clapped his hands", "do": [{"who": "leo", "do": "clap", "at": "w1"}]}
assert not picture_check.check_beat(b2)[0]

# 4. sets agent: a cake need is a built-in prop (no Roblox key, no download)
import sets_agent  # noqa: E402
assert sets_agent.builtin_for({"name": "birthday cake"}) == "birthday_cake"
assert sets_agent.builtin_for({"name": "five-layer cake", "query": "five layer cake"}) == "birthday_cake"
assert sets_agent.builtin_for({"name": "flying saucer"}) is None
plan = {"beats": [{"text": "a giant birthday cake drops on you", "set": "school_front", "place": {"leo": [0, 0.5, 0]}}]}
pl = sets_agent.place_builtin(plan, {"name": "birthday cake", "height": 4,
                                     "uses": [{"beat": 0, "pos": [4, -2], "anim": [{"type": "drop", "at": "w4"}]}]},
                              "birthday_cake")
pr = plan["beats"][0]["props"][0]
assert pl and pr["prop"] == "birthday_cake" and pr["anims"] == ["drop"] and pr.get("path"), pr

# 5. end to end through make_video.py: auto-plan keeps Leo + shows the cake; check never crashes
S = ("In this town, every time you clap your hands, a giant birthday cake falls on you. Leo clapped after winning "
     "a game and got slammed by a five-layer cake. But Leo noticed the rule says hands, so he high-fived with one "
     "hand. Now the whole school eats free cake.")
clip = os.path.join(ROOT, "bounce", "clips", "_test_story_props")
shutil.rmtree(clip, ignore_errors=True)
try:
    r = subprocess.run([sys.executable, "make_video.py", "new", "_test_story_props", "--text", S], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    plan = json.load(open(os.path.join(clip, "plan.json")))
    assert plan["cast"].get("leo") == "red", plan["cast"]
    assert any("leo" in b["place"] for b in plan["beats"])
    cakes = [p for b in plan["beats"] for p in b.get("props", []) if p.get("prop") == "birthday_cake"]
    assert cakes and any(a.get("type") == "drop" for p in cakes for a in p.get("anim", [])), plan
    assert any(d["do"] == "clap" for b in plan["beats"] for d in b["do"])
    eats = [d for b in plan["beats"] for d in b["do"] if d["do"] == "eat"]
    assert eats and eats[0]["item"] == "cake_slice", eats
    plan["beats"][1].setdefault("props", []).append({"prop": "space_cow", "pos": [3, 0, 0]})
    plan["beats"][2]["do"].append({"who": "leo", "do": "hold", "item": "birthday cake", "at": "w1"})
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    r = subprocess.run([sys.executable, "make_video.py", "check", "_test_story_props"], cwd=ROOT,
                       capture_output=True, text=True)
    assert "CRASH" not in r.stdout and r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert "PLACEHOLDER: prop 'space_cow'" in r.stdout, r.stdout[-1500:]
    assert "prop substitute: held item 'birthday cake'" in r.stdout, r.stdout[-1500:]
    assert "problem(s)" in r.stdout
finally:
    shutil.rmtree(clip, ignore_errors=True)
print("ALL PASSED")
