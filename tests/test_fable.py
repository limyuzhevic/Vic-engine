"""Storybook fable format (2026-12-29): default format, its own arc checks, no horror, new sets/props/avatars exist."""
import copy, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "bounce", "core")]
import story_format as SF
import propinfo

spec = json.load(open(os.path.join(ROOT, "tests", "fixtures", "fable_spec.json")))
assert SF.DEFAULT_FORMAT == "fable"
P = SF.check(spec)
codes = lambda P: {p[1] for p in P}
print("fable fixture problems:", [SF.problem_text(p) for p in P])
assert not P, P

def without(fn):
    s = copy.deepcopy(spec); fn(s); return codes(SF.check(s))
assert "GUARDIAN" in without(lambda s: s.pop("guardian"))
assert "CONDITION" in without(lambda s: s.pop("condition"))
def nohonor(s):
    s["beats"][5]["line"] = 'Mia shouted, "Stop, it only grows if we share!"'
    s["beats"][5]["events"].pop(1)
assert "HONOR" in without(nohonor)
def nocrowd(s):
    s["beats"][4]["line"] = "But then Mia gasped, worried."
    s["beats"][4]["events"] = s["beats"][4]["events"][4:]
assert "CROWD" in without(nocrowd)
def nospeak(s):
    s["beats"][5]["line"] = "Mia gave Leo a coin."
    s["beats"][5]["events"].pop(0)
assert "SPEAK_UP" in without(nospeak)
def noall(s):
    s["beats"][7]["line"] = "Mia cheered, and they lived happily ever after."
    s["beats"][7]["events"] = s["beats"][7]["events"][:1]
assert "EVERYONE" in without(noall)
assert "DISCOVERY" in without(lambda s: [b.update(set="town_square") for b in s["beats"] if b["arc"] == "discovery"])
assert "ARC_ORDER" in without(lambda s: s["beats"].insert(0, s["beats"].pop(5))) or "ARC" in without(lambda s: s["beats"].insert(0, s["beats"].pop(5)))
def scare(s):
    s["beats"][2]["line"] += " A monster lived there."
    s["beats"][2]["events"].append({"event": "monster", "who": "mia", "word": "monster"})
assert "NO_SCARE" in without(scare)
# disney4 normal stories also refuse horror; spooky4 still allows it
d = {"format": "disney4", "beats": [{"arc": "opening", "set": "park", "line": "In this town, a monster appears.", "events": [{"event": "monster", "who": "leo", "word": "monster"}]}]}
assert "NO_SCARE" in codes(SF.check(d))
d["format"] = "spooky4"
assert "NO_SCARE" not in codes(SF.check(d))
# the fallback (bare script) still compiles with the 4-part arc
fb = SF.spec_from_script("In this town, laughing makes you float. Leo laughed and floated away. He was sad. Then he noticed the rule only says laughing. So he giggled softly and landed. Everyone cheered.")
assert fb["format"] == "disney4"
# new sets / props / guardians
for s_ in ("town_square", "cave"):
    assert s_ in SF.STORY_SETS and os.path.exists(os.path.join(ROOT, "bounce", "render", "setlib", s_ + ".py"))
src = open(os.path.join(ROOT, "bounce", "render", "proplib.py")).read()
names = set(re.search(r'BUILDERS = .*?\((.*?)\)\.split', src, re.S).group(1).replace('"', " ").split())
for p in ("coin", "money_bag", "seed", "key", "gem", "scroll", "lantern", "wand", "crown", "coin_pile", "treasure_chest",
          "flower_pot", "flower_bed", "sunflower", "crystal_cluster", "market_stall", "fountain", "lantern_post", "magic_seed", "throne"):
    assert p in propinfo.PROPS and p in names and ("def %s(" % p) in src, p
assert propinfo.canon("gold coins", hand=True) == "coin" and propinfo.canon("treasure", hand=False) == "treasure_chest"
for a in ("witch", "wizard"):
    assert os.path.exists(os.path.join(ROOT, "assets", "avatars_classic", a, "avatar.json"))
    assert os.path.exists(os.path.join(ROOT, "assets", "avatars_classic", a, "body.png"))
# compile: the fixture becomes a plan with the new sets, dressed with 4+ props and 2+ animations per beat
plan = SF.compile_spec(copy.deepcopy(spec))
assert {b["set"] for b in plan["beats"]} == {"town_square", "cave"}, {b["set"] for b in plan["beats"]}
import set_dresser
gate = set_dresser.dress_problems(plan)
print("set gate:", gate)
assert not gate, gate
for b in plan["beats"]:
    assert b.get("look") in (None, "day", "room") or not isinstance(b.get("look"), dict) or "night" not in json.dumps(b["look"]), b.get("look")
print("ALL PASSED")
