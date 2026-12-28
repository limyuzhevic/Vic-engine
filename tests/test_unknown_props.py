"""Offline test (no Blender, no network): held / placed props in make_video.py check.
 - trophy is a built-in prop: held ("hold") or placed ({"prop": "trophy"}) it checks without a crash;
 - an unknown held item or placed prop is reported as a PROP problem (counted in "N problem(s)"), never a CRASH
   (it used to raise KeyError: 'trophy' and drop the whole plan to the auto-plan fallback). Since 2026-12-28 a name
   with no built-in match renders as a placeholder crate and is reported as PLACEHOLDER (still counted)."""
import json, os, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bounce", "core"))
sys.path.insert(0, os.path.join(ROOT, "bounce", "tools"))
import propinfo  # noqa: E402
import picture_check  # noqa: E402

assert "trophy" in propinfo.HAND and propinfo.known("trophy")
src = open(os.path.join(ROOT, "bounce", "render", "proplib.py"), encoding="utf8").read()
assert "def trophy(k):" in src and " trophy " in src, "trophy builder missing from proplib"

clip = os.path.join(ROOT, "bounce", "clips", "_test_props")
shutil.rmtree(clip, ignore_errors=True)
try:
    r = subprocess.run([sys.executable, "make_video.py", "new", "_test_props", "--text",
                        "In this town, if you win, you glow. Milo won the race. The teacher clapped. Mia lifted the "
                        "trophy."], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    pp = os.path.join(clip, "plan.json")
    base = json.load(open(pp))

    def run(edit):
        plan = json.loads(json.dumps(base))
        edit(plan)
        json.dump(plan, open(pp, "w"))
        return subprocess.run([sys.executable, "make_video.py", "check", "_test_props"], cwd=ROOT,
                              capture_output=True, text=True)

    def trophy(plan):
        who = list(plan["beats"][3].get("place") or plan["cast"])[0]
        plan["beats"][3]["do"] = [{"who": who, "do": "hold", "item": "trophy", "at": "w0"}]
        plan["beats"][2].setdefault("props", []).append({"prop": "trophy", "pos": [2, 0, 0]})
    r = run(trophy)
    assert "CRASH" not in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
    assert "PROP:" not in r.stdout and "problem(s)" in r.stdout, r.stdout[-1500:]

    def unknown(plan):
        who = list(plan["beats"][3].get("place") or plan["cast"])[0]
        plan["beats"][3]["do"] = [{"who": who, "do": "hold", "item": "rocket_ship", "at": "w0"}]
        plan["beats"][2].setdefault("props", []).append({"prop": "space_cow", "pos": [2, 0, 0]})
    r = run(unknown)
    assert "CRASH" not in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
    # 2026-12-28: an unknown name no longer drops the plan: a placeholder crate stands in (a soft, counted problem)
    assert "beat  3 PLACEHOLDER: held item 'rocket_ship'" in r.stdout, r.stdout[-1500:]
    assert "beat  2 PLACEHOLDER: prop 'space_cow'" in r.stdout, r.stdout[-1500:]
    assert "problem(s)" in r.stdout and r.returncode == 0, r.stdout[-800:]
    n = int(r.stdout.strip().splitlines()[-1].split()[0])
    assert n >= 2, n
    b = {"text": "x", "do": [{"who": "a", "do": "give", "to": "b", "item": "rocket_ship"}],
         "props": [{"prop": "space_cow"}, {"name": "ufo", "model": 1}]}
    assert len(picture_check.unknown_props(b)) == 2
finally:
    shutil.rmtree(clip, ignore_errors=True)
print("ALL PASSED")
