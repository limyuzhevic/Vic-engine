"""One command for a whole "In this world" Short (bounce engine). Run from the project folder.

    python make_video.py new <name> --script my_script.txt      start a video from YOUR script (or --text "...")
    python make_video.py new <name>                             empty folder; write script.txt yourself / with the skill
    python make_video.py voice <name> [--target 89]             makes the narration from script.txt (free voice by
                                                                default, see settings.json) -> vo.wav + word timings.
                                                                Your own recording at audio/vo_raw.mp3 always wins.
                                                                --redo makes a new voice even if one exists.
    python make_video.py check <name>                           every beat: picture matches the line, collisions
                                                                (incl. extras/creatures), hook motion, cut rate,
                                                                camera (back of head, blocked, tiny, edge, inside)
    python make_video.py preview <name>                         540x960 render + contact sheets (fast)
    python make_video.py final <name> [--grade-backend auto]    1080x1920 final -> bounce/clips/<name>/out.mp4
    python make_video.py cast                                   list the characters you can use
    python make_video.py demo [--final]                         make the built-in test video (checks everything works)
    python make_video.py post <name>                            redo grade / captions / sound mix only
    python make_video.py dub <name>_es                          translated copy of a finished clip: needs
                                                                beats_es.json (one line per source beat); voice from
                                                                audio/vo_raw.* or the voice in settings.json; reuses the
                                                                source staging + music; then check + final as usual

Files in bounce/clips/<name>/: script.txt, plan.json (staging, see bounce/tools/plan_story.py), story.py (generated
stub; a hand-written story.py also works), audio/vo_raw.*, audio/music.wav (instrumental), timings.json, out.mp4.
Full rules: bounce/STORY_PIPELINE.md.
"""
import argparse
import hashlib
import shutil
import glob
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(ROOT, "bounce")
CLIPS = os.path.join(B, "clips")
STUB = '''import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import plan_story  # noqa: E402
FPS, SEGMENTS, frames_of, build = plan_story.load(os.path.dirname(os.path.abspath(__file__)))
'''


def clip_dir(name):
    return os.path.join(CLIPS, name)


# ---------- auto-director: script -> staged plan (never empty baseplate) ----------
AVATARS = ["ben","dad","dad_rain","dex","doctor","doctor_suit","fogg","gary","grandma","holly","ivy","jax","kai","lily","lunchlady","mayor","mia","milo","mom","mrsclaus","nora","pip","pizza_guy","principal","red","remy","rosa","santa","skye","teacher","tess","theo","zoe"]
ALIASES = {"mrs claus":"mrsclaus","mrs. claus":"mrsclaus","pizza guy":"pizza_guy","lunch lady":"lunchlady","big red":"red"}
SET_KEYWORDS = [
 (("christmas","santa","snow","north pole","elf"),"north_pole"),
 (("school","class","teacher","principal","homework","student"),"school_front"),
 (("hallway","locker"),"school_hall"),
 (("cafeteria","lunch","pizza","restaurant","cafe","oven"),"cafeteria"),
 (("doctor","hospital","sick","nurse"),"doctor_office"),
 (("bedroom","sleep","bed","wake"),"bedroom"),
 (("dining","dinner","kitchen","table"),"dining_room"),
 (("park","playground","swing","slide"),"playground"),
 (("maze","lost"),"maze_hall"),
 (("night","midnight","dark","moon"),"baseplate_night"),
 (("driveway","car","bus","street","crosswalk","road"),"driveway"),
]
ACTION_KEYWORDS = [
 (("jump","hop","bounce","leap"),"jump"),(("fall","trip","slip","fell"),"fall"),
 (("run","ran","chase","race","dash"),"run"),(("walk","stroll","march"),"walk"),
 (("wave","hello","greet"),"wave"),(("point","look at"),"point"),
 (("dance","spin","twirl"),"hop"),(("sleep","asleep","yawn"),"sleep"),
 (("sit","sat"),"sit"),(("eat","bite","taste","chew"),"eat"),
 (("hide","hidden","disappear","gone"),"hide"),(("appear","pop","pops","arrive"),"pop"),
 (("shock","surprise","gasp","scream"),"shock"),(("laugh","giggle","smile"),"wave"),
]
def _pick_set(text, hint=None):
    if hint:
        h=hint.lower().replace(" ","_").replace("-","_")
        known={"baseplate","baseplate_night","bedroom","cafeteria","dining_room","doctor_office","driveway","map_room","maze_hall","north_pole","park","playground","school_front","school_hall","school_hall_night"}
        if h in known: return h
        for keys,st in SET_KEYWORDS:
            if any(k in hint.lower() for k in keys): return st
    t=text.lower()
    for keys,st in SET_KEYWORDS:
        if any(k in t for k in keys): return st
    return "park"
def _pick_cast(text, hint=None):
    cast=[]
    if hint:
        for x in re.split(r"[, ]+",hint):
            x=x.strip().lower()
            if x in AVATARS and x not in cast: cast.append(x)
    t=" "+re.sub(r"[^a-z ]"," ",text.lower())+" "
    for alias,av in ALIASES.items():
        if alias in text.lower() and av not in cast: cast.append(av)
    for av in AVATARS:
        if re.search(r"\b"+av.replace("_"," ")+r"\b",t) or re.search(r"\b"+av+r"\b",t):
            if av not in cast: cast.append(av)
    for fallback in ("milo","mia","mayor"):
        if len(cast)>=3: break
        if fallback not in cast: cast.append(fallback)
    return cast[:4]
def auto_stage(text, set_hint=None, cast_hint=None):
    """Deterministic director: real cast, real set, placed actors, actions
    from the words of THIS script. Different script -> different plan."""
    sents=[x.strip() for x in re.findall(r"[^.!?]+[.!?\"]*",text) if x.strip()]
    cast=_pick_cast(text,cast_hint)
    base_set=_pick_set(text,set_hint)
    spots=[(-3.2,0.5,55),(3.2,0.5,-55),(0,2.2,0),(-1.6,3.4,25)]
    beats=[]
    for i,sent in enumerate(sents):
        low=sent.lower(); words=sent.split()
        present=[c for c in cast if c.replace("_"," ") in low or c in low] or cast[:3]
        place={c:list(spots[j%len(spots)]) for j,c in enumerate(present)}
        do=[]
        # hook: big motion in first second, every video
        if i==0:
            do.append({"who":present[0],"do":"run","to":[spots[0][0]+2.6,0.5],"at":0})
            if len(present)>1: do.append({"who":present[1],"do":"wave","at":"w2"})
        for keys,verb in ACTION_KEYWORDS:
            for k in keys:
                if k in low:
                    wi=max(0,min(len(words)-1,low.find(k)//6))
                    act={"who":present[0],"do":verb,"at":f"w{wi}"}
                    if verb=="run": act["to"]=[place[present[0]][0]+2.5,0.5]
                    if verb=="walk": act["to"]=[place[present[0]][0]+1.8,1.2]
                    if verb=="point" and len(present)>1: act["xy"]=place[present[1]][:2]
                    if verb=="eat": act["item"]="pizza"
                    if verb=="sleep": act["on"]="bed"
                    if verb=="sit": act["on"]="bench"
                    do.append(act)
                    if len(present)>1 and verb in ("fall","jump","pop"):
                        do.append({"who":present[1],"do":"shock","at":f"w{wi}"})
                    break
        if not do:
            do.append({"who":present[0],"do":"wave" if i%2 else "hop","at":"w1"})
            if len(present)>1: do.append({"who":present[1],"do":"face","face":"happy" if i%2 else "shock","at":"w2"})
        beats.append({"text":sent,"set":_pick_set(sent,set_hint) if i else base_set,
                      "place":place,"do":do,"life":[2,1]})
    return {"cast":{c:c for c in cast},"beats":beats,
            "auto_staged":True,"script_sha":hashlib.sha256(text.encode()).hexdigest()[:16]}


def cmd_new(a):
    d = clip_dir(a.name)
    text = a.text or (open(a.script, encoding="utf8").read() if a.script else "")
    text = re.sub(r"\s+", " ", text).strip()
    if text and os.path.isdir(d):
        # FRESH clip every time: never reuse an old plan/voice/video for a
        # new script (that was the "same video every time" bug).
        shutil.rmtree(d)
    os.makedirs(os.path.join(d, "audio"), exist_ok=True)
    if text:
        open(os.path.join(d, "script.txt"), "w", encoding="utf8").write(text)
        open(os.path.join(d, ".script_sha"), "w").write(hashlib.sha256(text.encode()).hexdigest())
    open(os.path.join(d, "story.py"), "w").write(STUB)
    pp = os.path.join(d, "plan.json")
    if text:
        plan = auto_stage(text, getattr(a, "set", None), getattr(a, "cast", None))
        json.dump(plan, open(pp, "w", encoding="utf8"), indent=2)
        print("auto-staged plan: cast", list(plan["cast"]), "sets",
              sorted({b["set"] for b in plan["beats"]}), "beats", len(plan["beats"]),
              "script_sha", plan["script_sha"])
    print("ready:", d)
    print("next: python make_video.py voice", a.name)


def make_voice(d):
    sys.path.insert(0, os.path.join(ROOT, "audio_tools"))
    import make_voice as MV
    MV.make(d)
    return True


def cmd_voice(a):
    d = clip_dir(a.name)
    if not os.path.exists(os.path.join(d, "script.txt")):
        sys.exit("no script.txt in %s yet: run  python make_video.py new %s --script your_script.txt" % (d, a.name))
    have = glob.glob(os.path.join(d, "audio", "vo_raw.*"))
    sha_file = os.path.join(d, ".script_sha")
    cur = hashlib.sha256(open(os.path.join(d,"script.txt"),encoding="utf8").read().encode()).hexdigest()
    stale = not os.path.exists(sha_file) or open(sha_file).read().strip() != cur
    if not have or a.redo or stale:
        make_voice(d)
    subprocess.run([sys.executable, os.path.join(B, "tools", "vo_prep.py"), d, os.path.join(d, "script.txt"),
                    str(a.target)], check=True)


def cmd_dub(a):
    d = clip_dir(a.name)
    cfg = glob.glob(os.path.join(d, "beats_*.json"))
    if not cfg:
        sys.exit("write " + os.path.join(d, "beats_es.json") + " first (see bounce/tools/dub.py)")
    c = json.load(open(cfg[0], encoding="utf8"))
    open(os.path.join(d, "script.txt"), "w", encoding="utf8").write(" ".join(c["beats"]))
    os.makedirs(os.path.join(d, "audio"), exist_ok=True)
    if not glob.glob(os.path.join(d, "audio", "vo_raw.*")):
        make_voice(d)   # tip: pick a voice that speaks the language in settings.json first
    subprocess.run([sys.executable, os.path.join(B, "tools", "dub.py"), d], check=True)


def _story(d):
    import importlib.util
    spec = importlib.util.spec_from_file_location("story_" + os.path.basename(d), os.path.join(d, "story.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _prop_xyz(path, t):
    """Position of a moving prop at time t from its path [(t, x, y, yaw[, z]), ...] (clamped at the ends)."""
    keys = sorted(path, key=lambda k: k[0])
    pt = lambda k: (k[1], k[2], k[4] if len(k) > 4 else 0.0)
    if t <= keys[0][0]:
        return pt(keys[0])
    for k0, k1 in zip(keys, keys[1:]):
        if t <= k1[0]:
            u = (t - k0[0]) / max(1e-6, k1[0] - k0[0])
            return tuple(a + (b - a) * u for a, b in zip(pt(k0), pt(k1)))
    return pt(keys[-1])


def _hook_action(S, secs=1.0, fps=24):
    """Does something big happen in the hook's first second? Any of: a person moves 2.5+ studs (run, fall, launch,
    crowd surge; measured as the farthest point from where they started, so a fall-and-bounce counts), a moving
    prop travels 2.5+ studs (crash, thrown object, vehicle), or a body visibly changes size (girth 0.3+)."""
    fr = S.bake(fps)["frames"][:int(secs * fps)]
    people = size = 0.0
    for n in fr[0]["actors"]:
        p0, g0 = fr[0]["actors"][n]["loc"], fr[0]["actors"][n].get("girth", 0.0)
        for f in fr:
            people = max(people, math.dist(p0, f["actors"][n]["loc"]))
            size = max(size, abs(f["actors"][n].get("girth", 0.0) - g0))
    props = 0.0
    for p in S.props:
        if p.get("path") and len(p["path"]) > 1:
            q0 = _prop_xyz(p["path"], 0.0)
            props = max(props, max(math.dist(q0, _prop_xyz(p["path"], j / fps)) for j in range(len(fr))))
    ok = people >= 2.5 or props >= 2.5 or size >= 0.3
    return ok, "people move max %.1f studs, props %.1f, size change %.2f" % (people, props, size)


def cmd_check(a):
    """Build every beat without rendering. Problems: collisions, a hook with no motion in its first second,
    shots longer than 3 s, unknown sets."""
    d = clip_dir(a.name)
    sys.path[:0] = [os.path.join(B, "core"), os.path.join(B, "moves"), os.path.join(B, "camera")]
    import setinfo
    st = _story(d)
    bad = 0
    sys.path.insert(0, os.path.join(B, "tools"))
    pp = os.path.join(d, "plan.json")
    if os.path.exists(pp):                  # the picture shows what the line says (user rule 2026-11-19)
        sys.path.insert(0, os.path.join(B, "tools"))
        import picture_check
        for i, missing, waived, warn in picture_check.check_plan(json.load(open(pp, encoding="utf8"))):
            for word, need in missing:
                bad += 1
                print("beat %2d PICTURE: the line says %r but the beat stages none of: %s" % (i, word, need))
            for word, why in waived:
                print("beat %2d picture waiver %r: %s   <- show the user" % (i, word, why))
            for x in warn:
                print("beat %2d picture warning: %s" % (i, x))
        for i, b in enumerate(json.load(open(pp, encoding="utf8")).get("beats", [])):
            for x in picture_check.unknown_props(b):     # unknown held/placed prop: a problem, never a crash
                bad += 1
                print("beat %2d PROP: %s" % (i, x))
    crashed = []
    for i, seg in enumerate(st.SEGMENTS):
        name, t0, t1, set_name = seg[:4]
        os.environ["SEG"] = str(i)
        try:
            msgs = _check_beat(st, i, name, t0, t1, set_name, setinfo)
        except Exception as e:  # noqa: BLE001 - keep checking the other beats, then report the crash
            import traceback
            crashed.append(i)
            print("beat %2d %-14s %5.2f-%5.2f %-16s CRASH: %s: %s" % (i, name, t0, t1, set_name, type(e).__name__,
                                                                    str(e)[:300]))
            if len(crashed) == 1:
                traceback.print_exc()             # the first traceback is enough (stderr stays short)
            continue
        print("beat %2d %-14s %5.2f-%5.2f %-16s %s" % (i, name, t0, t1, set_name, "ok" if not msgs else ""))
        for m in msgs:
            print("    - " + m)
        bad += len(msgs)
    if crashed:
        # no "N problem(s)" line on purpose: callers treat a missing count as a crash (the plan can't render)
        print("\nCRASHED on beat(s) %s (plus %d other issue(s)): fix those beats first" %
              (", ".join(map(str, crashed)), bad))
        sys.exit(1)
    print("\n%d problem(s)" % bad)


def _check_beat(st, i, name, t0, t1, set_name, setinfo):
    """Problems of one beat (list of messages)."""
    S = st.build(i)
    msgs = []
    if set_name.replace("_night", "") not in setinfo.SETS and set_name not in setinfo.SETS:
        msgs.append("unknown set %r: build it (render/setlib) first" % set_name)
    for t, x, y, ov in S.collisions():
        msgs.append("bodies overlap: %s + %s at %.2fs (%.2f studs)" % (x, y, t, ov))
    import shot_check                     # camera + extras/creature checks (OLD_VIDEO_ISSUES.md 10-18)
    msgs += shot_check.check(S)
    cuts = sorted([c[0] for c in S.cuts] + [S.duration])
    for c0, c1 in zip(cuts, cuts[1:]):
        if c1 - c0 > 3.05:
            msgs.append("shot %.1f-%.1fs is %.1fs long (max 3 s)" % (c0, c1, c1 - c0))
    if i == 0:
        ok, what = _hook_action(S)
        if not ok:
            msgs.append("HOOK: nothing big happens in the first second (%s): stage this premise's own action "
                        "at w0 (a fall, crowd surge, crash, prop flying in, growing...)" % what)
    return msgs


def enforce_gate(d, require=False, gate=None):
    """Hard shot-plan gate: a shot-plan clip renders only with a passing hash-bound gate.json
    (see shot_plan.py). Legacy clips with no shot.json/gate.json/shot-plan plan are unchanged
    unless a gate is required (--require-gate or VIC_REQUIRE_SHOT_GATE=1)."""
    sys.path.insert(0, ROOT)
    import shot_plan
    problems = shot_plan.render_gate_problems(d, require=require, gate_path=gate)
    if problems:
        for p in problems:
            print("GATE: %s" % p["msg"])
        sys.exit("shot-plan gate blocked the render: nothing renders until every narration line "
                 "maps to a showable shot (fix the problems above, then re-run "
                 "python shot_plan.py compile --strict / verify --strict --write-gate)")


def _render(a, extra):
    d = clip_dir(a.name)
    require = getattr(a, "require_gate", None)
    enforce_gate(d, require=require is not None, gate=require if isinstance(require, str) else None)
    if require is not None:
        extra = extra + ["--require-gate"] + ([require] if isinstance(require, str) else [])
    if getattr(a, "renderer", None):
        extra = extra + ["--renderer", a.renderer]
    subprocess.run([sys.executable, os.path.join(B, "tools", "story_render.py"), d,
                    "--grade-backend", getattr(a, "grade_backend", "cpu")] + extra, check=True)


def cmd_demo(a):
    """The test video: copies examples/demo into bounce/clips/demo, then voice, check and a quick render."""
    import shutil
    d = clip_dir("demo")
    os.makedirs(os.path.join(d, "audio"), exist_ok=True)
    for f in ("script.txt", "plan.json"):
        shutil.copy(os.path.join(ROOT, "examples", "demo", f), os.path.join(d, f))
    if not os.path.exists(os.path.join(d, "story.py")):
        open(os.path.join(d, "story.py"), "w").write(STUB)
    a.name, a.target, a.redo = "demo", 15.0, False
    print("1/3 making the voice...")
    cmd_voice(a)
    print("2/3 checking the staging...")
    cmd_check(a)
    print("3/3 drawing the video (about 1-5 minutes)...")
    if a.final:
        _render(a, ["--res", "1080x1920", "--samples", "24", "--quality", "final", "--jobs", a.jobs])
    else:
        _render(a, ["--res", "540x960", "--samples", "12", "--jobs", "1"])
    print()
    print("YOUR TEST VIDEO IS READY: " + os.path.join(d, "out.mp4"))


def cmd_cast():
    """Every character you can put in a video (assets/avatars_classic/<name>)."""
    base = os.path.join(ROOT, "assets", "avatars_classic")
    names = sorted(n for n in os.listdir(base) if os.path.exists(os.path.join(base, n, "avatar.json")))
    roles = {}
    for n in names:
        spec = os.path.join(ROOT, "avatars_classic", n + ".json")
        if os.path.exists(spec):
            roles[n] = json.load(open(spec, encoding="utf8")).get("role", "")
    print("%d characters (picture of all of them: assets/cast_lineup.jpg; after adding characters: python tools/cast_picture.py):" % len(names))
    for n in names:
        print("  %-12s %s" % (n, roles.get(n, "")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["new", "voice", "check", "preview", "final", "post", "dub", "cast", "demo"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--script")
    ap.add_argument("--set", default=None, help="set hint for auto-staging")
    ap.add_argument("--cast", default=None, help="comma cast hint for auto-staging")
    ap.add_argument("--text")
    ap.add_argument("--target", type=float, default=89.0)
    ap.add_argument("--jobs", default=None)
    ap.add_argument("--grade-backend", choices=["cpu", "auto", "opencl"], default="cpu",
                    help="colour grading: cpu (default), auto (OpenCL with CPU fallback), or opencl")
    ap.add_argument("--renderer", default=None,
                    help="auto (default: Cycles on a GPU if one is found, else Eevee) | eevee | cycles | cycles-gpu")
    ap.add_argument("--redo", action="store_true", help="voice: make a new voice even if one exists")
    ap.add_argument("--require-gate", nargs="?", const="gate.json", default=None, metavar="GATE_JSON",
                    help="preview/final/post: refuse to render without a passing hash-bound shot-plan "
                         "gate (default <clip>/gate.json). Shot-plan clips are gated even without this; "
                         "VIC_REQUIRE_SHOT_GATE=1 requires it for every clip")
    ap.add_argument("--final", action="store_true", help="demo: full quality 1080x1920")
    a = ap.parse_args()
    if a.cmd == "cast":
        return cmd_cast()
    if a.jobs is None:
        sys.path.insert(0, ROOT)
        import settings
        a.jobs = str(settings.load().get("render_jobs", 3))
    if a.cmd == "demo":
        return cmd_demo(a)
    if not a.name:
        ap.error("give the video's name, e.g.  python make_video.py %s my_video" % a.cmd)
    if a.cmd == "new":
        cmd_new(a)
    elif a.cmd == "voice":
        cmd_voice(a)
    elif a.cmd == "check":
        cmd_check(a)
    elif a.cmd == "preview":
        _render(a, ["--res", "540x960", "--samples", "12", "--jobs", "1"])
        subprocess.run([sys.executable, os.path.join(B, "tools", "frame_qc.py"), clip_dir(a.name)])
    elif a.cmd == "final":
        _render(a, ["--res", "1080x1920", "--samples", "24", "--quality", "final", "--jobs", a.jobs])
    elif a.cmd == "dub":
        cmd_dub(a)
    elif a.cmd == "post":
        _render(a, ["--only-post"])


if __name__ == "__main__":
    main()
