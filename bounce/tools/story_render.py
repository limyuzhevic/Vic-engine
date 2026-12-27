"""Render a segmented story clip end to end.

    python bounce/tools/story_render.py <clip_dir> [--res 540x960] [--samples 12] [--quality preview|final]
                                        [--segs 0,3,5] [--only-post]

<clip_dir>/story.py defines SEGMENTS and build(index); timings.json holds word times; audio/vo.wav the voice.
Steps: each segment -> run.py (frames in <clip>/segs/<i>/frames) -> joined into <clip>/frames (absolute numbering)
-> word captions (1-2 words, just below the middle) -> sfx.json from the segments' "sfx" effects + impacts
-> audio mix (audio_tools/mix.py) -> <clip>/out.mp4.
"""
import argparse
import glob
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
ROOT = os.path.dirname(B)
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser()
ap.add_argument("clip")
ap.add_argument("--res", default="540x960")
ap.add_argument("--samples", type=int, default=16)
ap.add_argument("--quality", default=None)
ap.add_argument("--renderer", default=None,
                help="auto (default: Cycles on a GPU if one is found, else Eevee) | eevee | cycles | cycles-gpu")
ap.add_argument("--segs", default=None)
ap.add_argument("--only-post", action="store_true")
ap.add_argument("--ambience", action="store_true", help="add per-set ambience beds (off by default: user 2026-11-18)")
ap.add_argument("--jobs", type=int, default=1, help="segments rendered at the same time (Vic: 1 — parallel Blender jobs OOM on 6 GB machines)")
ap.add_argument("--grade", default="vic", help="colour grade preset from grade.py, or none")
ap.add_argument("--grade-backend", choices=["cpu", "auto", "opencl"], default="cpu",
                help="colour grade on cpu (default), auto (OpenCL with CPU fallback), or opencl")
ap.add_argument("--music-db", default="21", help="music bed level under the voice, dB")
ap.add_argument("--require-gate", nargs="?", const="gate.json", default=None, metavar="GATE_JSON",
                help="refuse to render without a passing hash-bound shot-plan gate "
                     "(default <clip>/gate.json). Shot-plan clips are gated even without this; "
                     "VIC_REQUIRE_SHOT_GATE=1 requires it for every clip")
args = ap.parse_args()
clip = os.path.abspath(args.clip)

# Hard shot-plan gate, before story.py is even loaded: nothing renders until every narration
# line maps to a showable shot and gate.json hashes match the exact plan/shot being rendered.
# Legacy clips with no shot.json/gate.json/shot-plan plan pass unchanged unless a gate is required.
sys.path.insert(0, ROOT)
import shot_plan  # noqa: E402
_gate_problems = shot_plan.render_gate_problems(
    clip, require=args.require_gate is not None,
    gate_path=args.require_gate if isinstance(args.require_gate, str) else None)
if _gate_problems:
    for _p in _gate_problems:
        print("GATE: %s" % _p["msg"])
    sys.exit("shot-plan gate blocked the render: fix the problems above, then re-run "
             "python shot_plan.py compile --strict / verify --strict --write-gate")

import post  # noqa: E402  (after the gate: a blocked render needs no render dependencies)

spec = importlib.util.spec_from_file_location("story", os.path.join(clip, "story.py"))
story = importlib.util.module_from_spec(spec)
spec.loader.exec_module(story)
FPS = story.FPS
segs = list(range(len(story.SEGMENTS))) if not args.segs else [int(s) for s in args.segs.split(",")]

# ------------------------------------------------------------------ 1. render segments
if not args.only_post:
    from concurrent.futures import ThreadPoolExecutor

    def render_seg(i):
        out = os.path.join(clip, "segs", str(i))
        cmd = [sys.executable, os.path.join(B, "run.py"), os.path.join(clip, "story.py"), "--fps", str(FPS),
               "--res", args.res, "--samples", str(args.samples), "--sheet-only", "--out", out]
        if args.quality:
            cmd += ["--quality", args.quality]
        if args.renderer:
            cmd += ["--renderer", args.renderer]
        env = dict(os.environ, SEG=str(i))
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        ok = "done ->" in r.stdout
        print("segment %d %s %s" % (i, story.SEGMENTS[i][0], "ok" if ok else "FAILED"), flush=True)
        if not ok:
            print(r.stdout[-2000:], r.stderr[-2000:], flush=True)
        return ok

    with ThreadPoolExecutor(max(1, args.jobs)) as ex:
        results = list(ex.map(render_seg, segs))
    if not all(results):
        sys.exit(1)

# ------------------------------------------------------------------ 2. join frames (+ grade, captions, sheet)
fdir = os.path.join(clip, "frames")
os.makedirs(fdir, exist_ok=True)
for f in ("out.mp4", "silent.mp4"):            # never leave an old video behind if this run stops early
    if os.path.exists(os.path.join(clip, f)):
        os.remove(os.path.join(clip, f))
for f in glob.glob(os.path.join(fdir, "*.png")):
    os.remove(f)
import foley  # noqa: E402
sfx, amb, src_of = [], [], {}
prev_set = None
total = 0
for i, (name, t0, t1, set_name, fn) in enumerate(story.SEGMENTS):
    f0, f1 = story.frames_of(t0, t1)
    total = max(total, f1)
    src = sorted(glob.glob(os.path.join(clip, "segs", str(i), "frames", "*.png")))
    if len(src) != f1 - f0:
        print("segment %d has %d frames, expected %d" % (i, len(src), f1 - f0))
    for k, s_ in enumerate(src[: f1 - f0]):
        src_of[f0 + k + 1] = s_
    bp = os.path.join(clip, "segs", str(i), "bake.json")
    if not os.path.exists(bp):
        print("segment %d has no bake.json (its render failed?): no sound effects from it" % i)
        prev_set = set_name
        continue
    bake = json.load(open(bp))
    base = f0 / FPS
    fx, bed = foley.segment(bake, base, set_name, prev_set)
    sfx += fx
    if bed and args.ambience:          # ambience beds read as hiss/noise to the user: off unless asked for
        amb.append(bed)
    prev_set = set_name
    for e in bake.get("effects", []):
        if e["kind"] == "sfx":
            sfx.append([round(base + e["t"], 3), e["name"], e.get("gain", 1.0), e.get("dur")])
if not src_of:
    sys.exit("no rendered frames in %s/segs: render the segments first" % clip)
# A frame a segment did not deliver would end the video right there (ffmpeg stops at the first missing number):
# hold the nearest earlier frame instead (or the next one at the very start) and say so.
missing = [n for n in range(1, total + 1) if n not in src_of]
if len(missing) > 0.2 * total:
    # most of a story missing is a broken render, not a hiccup: stop rather than make a video of frozen frames
    sys.exit("%d of %d frames were never rendered (failed segments?): not making out.mp4" % (len(missing), total))
if missing:
    have = sorted(src_of)
    import bisect
    for n in missing:
        j = bisect.bisect_left(have, n)
        src_of[n] = src_of[have[j - 1]] if j > 0 else src_of[have[j]]
    print("WARNING: %d frame(s) missing (%s...): held the nearest frame so the video keeps its full length"
          % (len(missing), ", ".join(map(str, missing[:8]))))
pairs = [(src_of[n], os.path.join(fdir, "%04d.png" % n), n) for n in range(1, total + 1)]
sfx.sort(key=lambda e: e[0])
json.dump(sfx, open(os.path.join(clip, "sfx.json"), "w"))
json.dump(amb, open(os.path.join(clip, "amb.json"), "w"))

# word captions (one word at a time, lowercase)
tm = json.load(open(os.path.join(clip, "timings.json")))
words, times = tm["words"], tm["times"]
cp = os.path.join(clip, "captions.json")       # a dub (tools/dub.py): staging keeps the source words, captions
if os.path.exists(cp):                         # show the spoken language
    c = json.load(open(cp, encoding="utf8"))
    words, times = c["words"], c["times"]
caps = []
for k, w in enumerate(words):
    t0 = times[k][0]
    t1 = times[k + 1][0] if k + 1 < len(words) else tm["duration"]
    text = w.strip('".,!?;:¿¡').lower()
    if text:
        caps.append([t0, t1, text, "word"])

# the sound mix needs only sfx.json + the voice: it runs while the frames are being finished
mixer = subprocess.Popen([sys.executable, os.path.join(ROOT, "audio_tools", "mix.py"), "%.3f" % tm["duration"]],
                         cwd=clip, env=dict(os.environ, MUSIC_DB=args.music_db))

# 3. one pass per frame: grade -> caption -> frames/NNNN.png + contact-sheet tile
tiles = post.finish_frames(pairs, FPS, caps=caps, grade_preset=args.grade, tile_w=120,
                           grade_backend=args.grade_backend)
for f in glob.glob(os.path.join(clip, "sheet_*.jpg")):
    os.remove(f)
post.write_sheets([tiles[n] for n in sorted(tiles)], clip, FPS * 3, cols=8)

# ------------------------------------------------------------------ 4. audio + encode
if mixer.wait() != 0:
    sys.exit("the sound mix failed (audio_tools/mix.py)")
silent = os.path.join(clip, "silent.mp4")
post.encode(fdir, silent, FPS)
out = os.path.join(clip, "out.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", os.path.join(clip, "audio", "final_audio.wav"),
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
print("done ->", out)
