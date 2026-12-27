"""Offline tests for the Director/Planner hard gate (no network, no keys, no Blender):
strict check/verify/compile exit codes, compile refusal quarantining a stale plan, opposite
staging, missing sets-agent props, hash-bound gate.json, and render entry points refusing a
blocked clip while legacy non-shot-plan clips still pass."""
import copy, json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import shot_plan as SP
import make_video

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "shot_sneeze.json")
shot = json.load(open(FIXTURE))
tmp = tempfile.mkdtemp()


def run_cli(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, os.path.join(ROOT, "shot_plan.py")] + list(args),
                          capture_output=True, text=True, env=env)


def write_shot(name, s):
    p = os.path.join(tmp, name)
    json.dump(s, open(p, "w"))
    return p


try:
    # 1. strict check: clean fixture passes, advisory mode still exits 0 on problems
    r = run_cli("check", "--strict", FIXTURE)
    assert r.returncode == 0, (r.stdout, r.stderr)
    bad = copy.deepcopy(shot)
    bad["lines"][1]["events"].append("the whole class laughs")          # narrated, never shown
    bad_p = write_shot("bad_unshown.json", bad)
    r = run_cli("check", "--strict", bad_p)
    assert r.returncode == 2 and "UNSHOWN_EVENT" in r.stdout, (r.returncode, r.stdout, r.stderr)
    r = run_cli("check", bad_p)
    assert r.returncode == 0 and "ADVISORY ONLY" in r.stderr, (r.returncode, r.stderr)
    # invalid input is its own exit code, not a pass and not "problems"
    inv_p = os.path.join(tmp, "invalid.json")
    open(inv_p, "w").write("{not json")
    assert run_cli("check", "--strict", inv_p).returncode == 3

    # 2. opposite staging + missing prop are blocking, owner-routed problems
    opp = copy.deepcopy(shot)
    opp["lines"][0]["beats"][1]["do"] = "get_up"                        # line says he falls over
    P = SP.check(opp)
    assert any(p["kind"] == "opposite" and p["code"] == "OPPOSITE_ACTION" and p["owner"] == "director"
               for p in P), P
    miss = copy.deepcopy(shot)
    miss["lines"][2]["beats"][0]["prop"] = "spaceship"                  # not placed, not in needs
    assert any(p["kind"] == "prop" for p in SP.check(miss))
    P = SP.check(shot, unavailable=["trophy"])                          # sets agent couldn't supply it
    assert any(p["kind"] == "prop_unavailable" and p["owner"] == "sets" for p in P), P

    # 3. compile --strict refuses on problems and leaves no renderable stale plan/gate behind
    clip = os.path.join(tmp, "clip_blocked"); os.makedirs(clip)
    json.dump({"cast": {}, "beats": [], "shot_plan": True}, open(os.path.join(clip, "plan.json"), "w"))
    json.dump({"schema": "vic.gate/1", "passed": True, "problems_blocking": 0, "hashes": {}},
              open(os.path.join(clip, "gate.json"), "w"))
    r = run_cli("compile", "--strict", bad_p, clip)
    assert r.returncode == 2, (r.stdout, r.stderr)
    assert not os.path.exists(os.path.join(clip, "plan.json")), "stale plan must be quarantined"
    assert not os.path.exists(os.path.join(clip, "gate.json")), "stale gate must be quarantined"
    assert os.path.exists(os.path.join(clip, "plan.json.blocked"))
    assert json.load(open(os.path.join(clip, "shot_problems.json"))), "problems are reported"
    assert SP.render_gate_problems(clip), "a quarantined/blocked clip must not render"

    # 4. clean compile --strict writes plan + shot + gate; the trophy need keeps the gate
    #    pending (passed=false) until the sets agent supplies it and verify re-issues the gate
    clip = os.path.join(tmp, "clip_ok"); os.makedirs(clip)
    r = run_cli("compile", "--strict", FIXTURE, clip)
    assert r.returncode == 0, (r.stdout, r.stderr)
    for name in ("plan.json", "sets_need.json", "shot.json", "gate.json"):
        assert os.path.exists(os.path.join(clip, name)), name
    gate = json.load(open(os.path.join(clip, "gate.json")))
    assert gate["schema"] == "vic.gate/1" and gate["passed"] is False and gate["problems_blocking"] >= 1, gate
    assert SP.render_gate_problems(clip), "pending sets-agent prop must block the render"
    # verify --strict agrees while the prop is skipped/missing
    json.dump({"skipped": [{"name": "trophy"}], "fetched": []},
              open(os.path.join(clip, "sets_report.json"), "w"))
    r = run_cli("verify", "--strict", FIXTURE, clip)
    assert r.returncode == 2 and "SETS_SKIPPED_PROP" in r.stdout, (r.returncode, r.stdout)
    # sets agent supplies + places the trophy: verify --write-gate now issues a passing gate
    plan = json.load(open(os.path.join(clip, "plan.json")))
    plan["beats"][2].setdefault("props", []).append(
        {"model": 123, "name": "trophy", "sets_agent": True, "pos": [4, -2, 0], "anims": ["drop"]})
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"), indent=1)
    json.dump({"skipped": [], "fetched": [{"name": "trophy", "asset_id": 123}]},
              open(os.path.join(clip, "sets_report.json"), "w"))
    r = run_cli("verify", "--strict", "--write-gate", FIXTURE, clip)
    assert r.returncode == 0, (r.stdout, r.stderr)
    gate = json.load(open(os.path.join(clip, "gate.json")))
    assert gate["passed"] is True and gate["problems_blocking"] == 0, gate
    assert gate["hashes"]["plan_json_sha256"] == SP._sha256_file(os.path.join(clip, "plan.json"))
    assert gate["hashes"]["shot_json_sha256"] == SP._sha256_file(os.path.join(clip, "shot.json"))
    assert SP.render_gate_problems(clip) == [], SP.render_gate_problems(clip)
    assert run_cli("gate", "--require", clip).returncode == 0

    # 5. editing the plan (or narration) after approval breaks the hash-bound gate
    plan["beats"][0]["text"] = "In this town, something completely different happens."
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"), indent=1)
    P = SP.render_gate_problems(clip)
    assert any(p["code"] == "GATE_HASH_MISMATCH" for p in P), P
    assert run_cli("gate", "--require", clip).returncode == 4
    try:
        SP.assert_render_gate(clip, require=True)
        raise AssertionError("assert_render_gate must raise on a hash mismatch")
    except SP.GateError:
        pass

    # 6. render entry points block a shot-plan clip with no gate, before story.py runs;
    #    legacy non-shot-plan clips are untouched unless a gate is required
    legacy = os.path.join(tmp, "legacy"); os.makedirs(legacy)
    json.dump({"cast": {"milo": "milo"}, "beats": [{"text": "hi", "set": "park", "place": {}, "do": []}]},
              open(os.path.join(legacy, "plan.json"), "w"))
    assert SP.render_gate_problems(legacy) == []
    assert SP.render_gate_problems(legacy, require=True), "required gate missing must block"
    make_video.enforce_gate(legacy)                                     # must not exit
    try:
        make_video.enforce_gate(legacy, require=True)
        raise AssertionError("enforce_gate(require=True) must exit on a legacy clip with no gate")
    except SystemExit:
        pass

    blocked = os.path.join(tmp, "blocked_render"); os.makedirs(blocked)
    json.dump({"cast": {}, "beats": [], "shot_plan": True}, open(os.path.join(blocked, "plan.json"), "w"))
    marker = os.path.join(blocked, "story_ran.txt")
    open(os.path.join(blocked, "story.py"), "w").write(
        "open(%r, 'w').write('ran')\nFPS = 24\nSEGMENTS = []\n" % marker)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bounce", "tools", "story_render.py"), blocked],
                       capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert r.returncode != 0 and "GATE:" in r.stdout, (r.returncode, r.stdout, r.stderr)
    assert not os.path.exists(marker), "story.py must not run when the gate blocks the render"
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASSED")
