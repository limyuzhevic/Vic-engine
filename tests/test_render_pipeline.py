"""Offline end-to-end test of the render path the auto-Short kernels use, with a stand-in for Blender
(tests/fake_blender.py): make_video.py new -> per-segment bounce/run.py --sheet-only (as the kernel calls it) ->
bounce/tools/story_render.py --only-post -> out.mp4 + sheets. Also: run.py retries a crashed render once, and a
segment that comes back short no longer cuts the video off (the gap is held). Needs the assets (fonts, sounds):
python setup_check.py --fetch-assets. No Blender, no network, no keys."""
import glob, json, math, os, shutil, subprocess, sys, tempfile, wave
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
import settings

if not os.path.exists(os.path.join(ROOT, "assets", "fonts", "Fredoka-var.ttf")):
    print("SKIPPED (assets missing: python setup_check.py --fetch-assets)")
    sys.exit(0)
if settings.load().get("blender") and os.path.isfile(settings.load()["blender"]):
    print("SKIPPED (settings.json names a real Blender; this test swaps in a fake one through BLENDER)")
    sys.exit(0)

FAKE = os.path.join(ROOT, "tests", "fake_blender.py")
NAME = "_test_pipeline"
CLIP = os.path.join(ROOT, "bounce", "clips", NAME)
tmp = tempfile.mkdtemp(prefix="vic_pipe_")
env = dict(os.environ, BLENDER=FAKE, VIC_RENDERER="eevee", PYTHONUNBUFFERED="1")
env.pop("FAKE_BLENDER_FAIL_ONCE", None)


def run(args, **kw):
    r = subprocess.run([sys.executable] + args, cwd=ROOT, env=kw.pop("env", env), capture_output=True, text=True, **kw)
    assert r.returncode == 0, (args, r.stdout[-3000:], r.stderr[-3000:])
    return r.stdout


try:
    script = ("In this town, every time you sneeze, you float away. Milo sneezed at lunch and drifted up. "
              "Mia grabbed his shoe. Now everyone carries pepper.")
    run(["make_video.py", "new", NAME, "--text", script])
    # a stand-in voice + word timings (what make_video.py voice writes), 2.6 words a second
    words = script.split()
    dur = round(len(words) / 2.6 + 0.4, 3)
    json.dump(dict(words=words, times=[[round(i / 2.6, 3), round((i + 0.9) / 2.6, 3)] for i in range(len(words))],
                   duration=dur), open(os.path.join(CLIP, "timings.json"), "w"))
    sr = 48000
    t = np.arange(int(dur * sr)) / sr
    voice = (0.3 * np.sin(2 * math.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * math.pi * 3 * t))).astype(np.float32)
    w = wave.open(os.path.join(CLIP, "audio", "vo.wav"), "w")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((voice * 32767).astype(np.int16).tobytes()); w.close()

    check = run(["make_video.py", "check", NAME])
    assert "problem(s)" in check, check[-2000:]
    n = len(json.load(open(os.path.join(CLIP, "plan.json")))["beats"])
    assert n >= 3

    # segments exactly as the kernel renders them (one run.py per segment, --sheet-only); segment 1 crashes once
    flag = os.path.join(tmp, "failed_once")
    for s in range(n):
        e = dict(env, SEG=str(s))
        if s == 1:
            e["FAKE_BLENDER_FAIL_ONCE"] = flag
        out = run(["bounce/run.py", os.path.join(CLIP, "story.py"), "--fps", "24", "--res", "180x320", "--samples",
                   "8", "--quality", "final", "--renderer", "eevee", "--sheet-only", "--out",
                   os.path.join(CLIP, "segs", str(s))], env=e)
        if s == 1:
            assert os.path.exists(flag) and "trying once more" in out, out[-1500:]
        assert not os.path.exists(os.path.join(CLIP, "segs", str(s), "curves.png"))    # skipped for segments
    frames_expected = sum(len(glob.glob(os.path.join(CLIP, "segs", str(s), "frames", "*.png"))) for s in range(n))

    def post():
        out = run(["bounce/tools/story_render.py", CLIP, "--only-post", "--res", "180x320"])
        mp4 = os.path.join(CLIP, "out.mp4")
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                                        "format=duration:stream=codec_type,nb_read_frames,width,height", "-of",
                                        "json", mp4], capture_output=True, text=True).stdout)
        v = [x for x in pr["streams"] if x["codec_type"] == "video"][0]
        assert any(x["codec_type"] == "audio" for x in pr["streams"])
        assert (v["width"], v["height"]) == (180, 320)
        return out, int(v["nb_read_frames"]), float(pr["format"]["duration"])

    out, nf, secs = post()
    total = len(glob.glob(os.path.join(CLIP, "frames", "*.png")))
    assert total == frames_expected and nf == total, (total, frames_expected, nf)
    assert abs(secs - total / 24) < 0.2, (secs, total)
    assert glob.glob(os.path.join(CLIP, "sheet_*.jpg"))
    assert "WARNING" not in out

    # a segment that came back 5 frames short: the video keeps its full length (held frames), with a warning
    seg_frames = sorted(glob.glob(os.path.join(CLIP, "segs", "1", "frames", "*.png")))
    for f in seg_frames[-5:]:
        os.remove(f)
    out, nf2, _ = post()
    assert "WARNING: 5 frame(s) missing" in out, out[-1500:]
    assert nf2 == nf, (nf2, nf)

    # most of the story missing: no video at all (rather than one made of frozen frames), and no stale out.mp4
    for s in range(n - 1):
        shutil.rmtree(os.path.join(CLIP, "segs", str(s), "frames"))
    r = subprocess.run([sys.executable, "bounce/tools/story_render.py", CLIP, "--only-post", "--res", "180x320"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "never rendered" in r.stderr, (r.returncode, r.stderr[-800:])
    assert not os.path.exists(os.path.join(CLIP, "out.mp4"))
finally:
    shutil.rmtree(CLIP, ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASSED")
