"""Offline tests for shot_plan.py (no network, no keys, no Blender): the capability list comes from the engine's own
code, the checker rejects narrated events nobody shows / unsupported actions / props the sets agent couldn't supply /
loopholes that ignore the rule, compile puts each action on the word that narrates it, every compiled beat builds,
the camera fit clears planned shots, and verify flags a prop the sets agent skipped."""
import copy, json, os, re, shutil, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import shot_plan as SP
sys.path[:0] = [os.path.join(ROOT, "bounce", d) for d in ("tools", "core", "moves", "camera")]
import plan_story, shot_check, picture_check

if not os.path.isdir(os.path.join(ROOT, "assets", "avatars_classic")):
    print("SKIPPED (no assets: python setup_check.py --fetch-assets)"); sys.exit(0)

cp = SP.caps()
# 1. capabilities = what plan_story.py really implements (and the committed capabilities.json is current)
src = open(os.path.join(ROOT, "bounce", "tools", "plan_story.py")).read()
for v in cp["verbs"]:
    assert re.search(r'verb == "%s"|verb in \([^)]*"%s"' % (v, v), src), v
for v in ("run", "fall", "vanish", "hug", "turkey", "sit"):
    assert v in cp["verbs"], v
assert "teleport" not in cp["verbs"] and "alive" not in cp["verbs"]
assert set(cp["placed_props"]) & set(cp["hand_items"]) == set()
assert "park" in cp["sets"] and "drop" in cp["prop_anims"] and "appear" in cp["prop_anims"]
committed = json.load(open(os.path.join(ROOT, "capabilities.json")))
assert committed == json.loads(json.dumps(cp, sort_keys=True)), "capabilities.json is stale: python shot_plan.py caps --out capabilities.json"

shot = json.load(open(os.path.join(ROOT, "tests", "fixtures", "shot_sneeze.json")))
assert SP.check(shot, cp) == [], SP.check(shot, cp)

def kinds(s, **kw):
    return sorted({p["kind"] for p in SP.check(s, cp, **kw)})

# 2. the checker
s = copy.deepcopy(shot); s["lines"][1]["events"].append("the whole class laughs")       # narrated, never shown
P = SP.check(s, cp); assert any(p["kind"] == "unshown" and p["line"] == 1 and p["owner"] == "director" for p in P), P
s = copy.deepcopy(shot); s["lines"][0]["beats"][0]["do"] = "teleport"                   # the engine can't do it
assert "action" in kinds(s)
s = copy.deepcopy(shot); s["lines"][2]["beats"][1]["covers"] = "volcano"                # covers words not in the line
assert "covers" in kinds(s)
s = copy.deepcopy(shot); s["lines"][2]["beats"][0]["prop"] = "spaceship"                # not placed, not in needs
assert "prop" in kinds(s)
P = SP.check(shot, cp, unavailable=["trophy"])                                          # sets agent couldn't get it
assert any(p["kind"] == "prop_unavailable" and p["owner"] == "sets" and p["line"] == 2 for p in P), P
s = copy.deepcopy(shot); s["lines"][3]["text"] = "But Leo had a really clever idea."     # loophole ignores the rule
s["lines"][3]["beats"][0]["covers"] = "clever"; s["lines"][3]["beats"][1]["covers"] = "idea"
assert "loophole" in kinds(s)
s = copy.deepcopy(shot); del s["lines"][4]                                              # no solution part
assert "arc" in kinds(s)
s = copy.deepcopy(shot); s["lines"][0]["beats"] = [{"event": 0, "covers": "fall over", "who": "leo", "do": "fall"}]
assert "hook" in kinds(s)                                                               # nothing moves in the first words
s = copy.deepcopy(shot); s["needs"].append({"name": "sword", "query": "sword"})
assert "needs" in kinds(s)

# 3. compile: one engine beat per line, each action on the first word it covers, sets-agent shopping list
plan, need, notes = SP.compile_shot(shot, None, cp)
assert [b["text"] for b in plan["beats"]] == [l["text"] for l in shot["lines"]]
b1 = plan["beats"][1]
fall = next(d for d in b1["do"] if d["do"] == "fall_back")
assert fall["at"] == "w%d" % b1["text"].split().index("knocked"), fall
assert need and need[0]["name"] == "trophy" and need[0]["uses"][0]["beat"] == 2
assert need[0]["uses"][0]["anim"][0] == {"type": "drop", "at": "w%d" % plan["beats"][2]["text"].split().index("trophy")}
assert plan["beats"][3]["signs"][0]["over"] == "leo"
hf = next(d for d in plan["beats"][5]["do"] if d["do"] == "high_five")
assert hf["to"] == "mia"
for b in plan["beats"]:                                    # first shot opens the line, gaps <= 2.2 s
    if b.get("shots"):
        assert b["shots"][0]["at"] == "w0", b["shots"]
# walk paths keep clear of people, falls go away from them
b4 = plan["beats"][4]
walk = next(d for d in b4["do"] if d["do"] == "walk")
mia = b4["place"]["mia"]
assert SP._seg_dist(mia, b4["place"]["leo"], walk["to"]) >= 4.2, (walk, mia)

# 4. every compiled beat builds and the camera fit leaves no camera problem
tmp = tempfile.mkdtemp()
clip = os.path.join(tmp, "sp")
os.makedirs(clip)
json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
pl = plan_story.Plan(clip)
for i in range(len(pl.p["beats"])):
    plan_story.build_beat(pl, i)
rep = SP.fit_camera(clip)
assert not rep["left"], rep
pl = plan_story.Plan(clip)
for i in range(len(pl.p["beats"])):
    S = plan_story.build_beat(pl, i)
    assert not [m for m in shot_check.check(S) if SP.CAM_RE.search(m)], (i, shot_check.check(S))
    assert not S.collisions(), (i, S.collisions())
# picture check: a dropped prop counts as "fell", a waived negation is not a problem
pb = json.load(open(os.path.join(clip, "plan.json")))
pb["beats"][2].setdefault("props", []).append({"model": 1, "name": "trophy", "pos": [4, -2, 0], "anims": ["drop"]})
assert pb["beats"][5]["not_shown"] == {"falls": "negated: nobody falls"}
assert all(not m for _i, m, _w, _x in picture_check.check_plan(pb)), picture_check.check_plan(pb)

# 5. verify: a prop the sets agent skipped goes back as a problem for that line
json.dump({"skipped": [{"name": "trophy", "reason": "no free usable result"}], "fetched": []},
          open(os.path.join(clip, "sets_report.json"), "w"))
V = SP.verify(shot, clip)
assert len(V) == 1 and V[0]["line"] == 2 and V[0]["owner"] == "sets", V
shutil.rmtree(tmp)
print("ALL PASSED")
