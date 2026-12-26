"""Offline tests for the speed/robustness changes in the engine core (no Blender, no network, no keys):
 - anim.Actor.prepare() is memoized but never stale: bakes are identical to a fresh simulation, and any change to
   keys / springs / lags / no-spring windows after a prepare is picked up;
 - make_video.py check reports a beat that crashes (CRASH line, other beats still checked) and still signals the
   crash to callers (no "N problem(s)" line, exit code 1);
 - vo_prep.py aligns the voice once (it used to align twice), and falls back to even timings without an aligner."""
import json, os, shutil, subprocess, sys, tempfile, wave
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ("bounce/core", "bounce/moves", "bounce/camera", "bounce/tools"):
    sys.path.insert(0, os.path.join(ROOT, p))
import numpy as np
import anim

# ---------------------------------------------------------------- 1. prepare() memo
calls = {"n": 0}
_orig = anim.Actor.prepare


def counting(self, duration, rate=480):
    calls["n"] += 1
    return _orig(self, duration, rate)


def fresh(self, duration, rate=480):                 # no memo: always simulate
    self._sim = {}
    self._prepare_key = None
    return _orig(self, duration, rate)


def bake_clip(clip, prepare):
    anim.Actor.prepare = prepare
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("st_" + os.path.basename(clip), os.path.join(clip, "story.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        out = []
        for i in range(len(m.SEGMENTS)):
            os.environ["SEG"] = str(i)
            S = m.build(i)
            S.collisions()                           # extra prepares in between, like make_video.py check
            out.append(json.dumps(S.bake(24), sort_keys=True, default=str))
            out.append(json.dumps(S.bake(24), sort_keys=True, default=str))
        return out
    finally:
        anim.Actor.prepare = _orig


tmp = tempfile.mkdtemp(prefix="vic_core_")
try:
    clip = os.path.join(ROOT, "bounce", "clips", "_test_core")
    shutil.rmtree(clip, ignore_errors=True)
    r = subprocess.run([sys.executable, "make_video.py", "new", "_test_core", "--text",
                        "In this town, if you jump, you fly. Milo jumped at school and flew. The teacher ran after "
                        "him. Mia waved goodbye."], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    memo = bake_clip(clip, anim.Actor.prepare)
    ref = bake_clip(clip, fresh)
    assert memo == ref, "memoized bake differs from a fresh simulation"

    # changing anything prepare() reads after a prepare must re-simulate
    a = anim.Actor("t")
    a.key(0.0, {"torso.pitch": 0}); a.key(0.5, {"torso.pitch": 40})
    a.prepare(2.0); s1 = a.sample(0.6)["torso.pitch"]
    sim_id = id(a._sim)
    a.prepare(2.0); assert id(a._sim) == sim_id                              # unchanged: kept
    a.key(0.5, {"torso.pitch": -40}); a.prepare(2.0)                         # new key value
    s2 = a.sample(0.6)["torso.pitch"]; assert s2 < 0 < s1, (s1, s2)
    b = anim.Actor("t2"); b.key(0, {"torso.pitch": 0}); b.key(0.5, {"torso.pitch": 40})
    b.prepare(2.0); b.spring["torso"] = None; b.prepare(2.0)                  # spring off: follows keys exactly
    assert abs(b.sample(0.25)["torso.pitch"] - b.ch["torso.pitch"].sample(0.25)) < 1e-9
    c = anim.Actor("t3"); c.key(0, {"torso.pitch": 0}); c.key(0.5, {"torso.pitch": 40})
    c.prepare(2.0); v1 = c.sample(0.55)["torso.pitch"]
    c.nospring("torso", 0.4, 0.7); c.prepare(2.0)                             # in-place window list edit
    assert abs(c.sample(0.55)["torso.pitch"] - c.ch["torso.pitch"].sample(0.55)) < 1e-6 and v1 != 40
    d = anim.Actor("t4"); d.key(0, {"head.turn": 0}); d.key(0.3, {"head.turn": 30})
    d.prepare(2.0); h1 = d.sample(0.32)["head.turn"]
    d.lag["head"] = 0.2; d.prepare(2.0)
    assert d.sample(0.32)["head.turn"] != h1
    d.prepare(3.0); assert len(d._sim["head.turn"][1]) == int(3.0 * 480) + 2    # new duration re-simulates

    # ------------------------------------------------------------ 2. check reports a crashing beat
    plan = json.load(open(os.path.join(clip, "plan.json")))
    plan["beats"][1]["do"] = [{"who": list(plan["cast"])[0], "do": "teleportate", "at": "w0"}]
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    r = subprocess.run([sys.executable, "make_video.py", "check", "_test_core"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 1, r.returncode
    assert "CRASH" in r.stdout and "beat  1" in r.stdout and "teleportate" in r.stdout, r.stdout[-1500:]
    assert "problem(s)" not in r.stdout                                    # callers still see "crashed"
    assert "beat  2" in r.stdout                                            # later beats were still checked
    shutil.rmtree(clip, ignore_errors=True)

    # ------------------------------------------------------------ 3. vo_prep aligns once / no aligner fallback
    c2 = os.path.join(tmp, "clip"); os.makedirs(os.path.join(c2, "audio"))
    text = "In this town nobody sleeps ever again."
    open(os.path.join(c2, "script.txt"), "w").write(text)
    sr = 24000
    t = np.arange(int(2.5 * sr)) / sr
    a_ = (0.3 * np.sin(2 * np.pi * 200 * t) * (np.sin(2 * np.pi * 2 * t) > -0.3)).astype(np.float32)
    w = wave.open(os.path.join(c2, "audio", "vo_raw.wav"), "w")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((a_ * 32767).astype(np.int16).tobytes()); w.close()
    shim = os.path.join(tmp, "shim"); os.makedirs(shim)
    # a stand-in narrate.aligner() that counts calls (pocketsphinx is not needed for the test)
    open(os.path.join(shim, "sitecustomize.py"), "w").write(
        "import os, sys\n"
        "sys.path.insert(0, %r)\n"
        "import narrate\n"
        "def aligner():\n"
        "    if os.environ.get('NO_ALIGNER'): raise ImportError('no pocketsphinx here')\n"
        "    def align(a, toks):\n"
        "        open(os.environ['ALIGN_LOG'], 'a').write('x')\n"
        "        n = len(toks); d = len(a) / narrate.SR\n"
        "        return [[i * d / n, (i + 0.8) * d / n] if i != 2 else None for i in range(n)]\n"
        "    return align\n"
        "narrate.aligner = aligner\n" % os.path.join(ROOT, "audio_tools"))
    log = os.path.join(tmp, "align.log")
    for no in ("", "1"):
        e = dict(os.environ, PYTHONPATH=shim, ALIGN_LOG=log, NO_ALIGNER=no)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "bounce", "tools", "vo_prep.py"), c2,
                            os.path.join(c2, "script.txt"), "34"], capture_output=True, text=True, env=e)
        assert r.returncode == 0, r.stderr[-2000:]
        tm = json.load(open(os.path.join(c2, "timings.json")))
        assert tm["words"] == text.split() and len(tm["times"]) == len(tm["words"])
        assert all(b0 <= b1 for b0, b1 in tm["times"]) and tm["times"][-1][1] <= tm["duration"] + 1e-6
        if not no:
            assert open(log).read() == "x", "aligned %d times" % len(open(log).read())
            assert "unaligned 1" in r.stdout, r.stdout
        else:
            assert "word aligner unavailable" in r.stdout and "unaligned %d" % len(tm["words"]) in r.stdout, r.stdout
finally:
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(os.path.join(ROOT, "bounce", "clips", "_test_core"), ignore_errors=True)
print("ALL PASSED")
