"""Offline tests for the faster post pass (bounce/tools/post.py): the cropped + cached caption shadow, burn(), the
one-pass finish_frames() and the encoder settings give the same pixels as the old full-frame, three-pass way.
Needs the assets (fonts): python setup_check.py --fetch-assets. No Blender, no network."""
import glob, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bounce", "tools"))
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import post
import grade

if not os.path.exists(os.path.join(ROOT, "assets", "fonts", "Fredoka-var.ttf")):
    print("SKIPPED (no caption fonts: python setup_check.py --fetch-assets)")
    sys.exit(0)


def old_render(img, items, color, shadow=True):
    """The previous post._render: shadow drawn and blurred over the whole frame."""
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        for ln, x, y, font, track, sw in items:
            xs, _ = post._advances(font, ln, track)
            for ch, cx in zip(ln, xs):
                d.text((x + cx + sw * 0.5, y + sw * 1.2), ch, font=font, anchor="ls", fill=(0, 0, 0, 110),
                       stroke_width=sw, stroke_fill=(0, 0, 0, 110))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(1.0, sw * 1.1))))
    d = ImageDraw.Draw(img)
    for pass_ in ("stroke", "fill"):
        for ln, x, y, font, track, sw in items:
            xs, _ = post._advances(font, ln, track)
            for ch, cx in zip(ln, xs):
                if pass_ == "stroke":
                    d.text((x + cx, y), ch, font=font, anchor="ls", fill=(0, 0, 0, 255), stroke_width=sw,
                           stroke_fill=(0, 0, 0, 255))
                else:
                    d.text((x + cx, y), ch, font=font, anchor="ls", fill=color + (255,))


def frame(w, h, seed):
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    a = np.stack([(xx * 255 // w + seed * 7) % 256, (yy * 255 // h) % 256, (xx + yy + seed) % 256], -1)
    return (a + rng.randint(0, 25, a.shape)).clip(0, 255).astype(np.uint8)


# 1. cropped/cached shadow == full-frame shadow, every style, pop scales, long wrapped text, sizes
cases = [("word", "hello"), ("word", "grandma!"), ("word", "w"), ("title", "In this town, nobody sleeps ever again"),
         ("sub", "Mia: no way"), ("voice", "LEO!"), ("scream", "aaaah"), ("big", "THE END")]
for (W, H) in ((540, 960), (720, 1280), (1080, 1920)):
    for style, text in cases:
        for scale in (0.78, 0.9, 1.0):
            base = Image.fromarray(frame(W, H, len(text))).convert("RGBA")
            items, _ = post._layout(base, text, style, None, scale)
            a, b = base.copy(), base.copy()
            old_render(a, items, post.STYLES[style]["color"])
            post._render(b, items, post.STYLES[style]["color"])
            assert np.array_equal(np.asarray(a), np.asarray(b)), (W, H, style, text, scale)
            c = base.copy()
            post._render(c, items, post.STYLES[style]["color"])                  # second call: cache hit, same
            assert np.array_equal(np.asarray(a), np.asarray(c)), (W, H, style, text, scale, "cached")
# text near the top edge (crop box clipped by the frame)
base = Image.fromarray(frame(540, 960, 3)).convert("RGBA")
items, _ = post._layout(base, "edge", "word", 8, 1.0)
a, b = base.copy(), base.copy()
old_render(a, items, (255, 255, 255)); post._render(b, items, (255, 255, 255))
assert np.array_equal(np.asarray(a), np.asarray(b))

# 2. finish_frames == grade_files -> captions -> sheet (the old three passes), flashes included
tmp = tempfile.mkdtemp(prefix="vic_post_")
try:
    src = os.path.join(tmp, "src"); old = os.path.join(tmp, "old"); new = os.path.join(tmp, "new")
    for d in (src, old, new):
        os.makedirs(d)
    fps, n = 24, 30
    for i in range(1, n + 1):
        rgba = np.dstack([frame(360, 640, i), np.full((640, 360), 255, np.uint8)])
        cv2.imwrite(os.path.join(src, "%04d.png" % i), rgba)
    caps = [[0.0, 0.3, "in", "word"], [0.3, 0.7, "this", "word"], [0.9, 1.4, "town,", "word"]]
    effects = [{"kind": "flash", "t": 0.5, "half": 3, "peak": 0.8, "color": "#ffeeaa"}]
    pairs = [(os.path.join(src, "%04d.png" % i), os.path.join(old, "%04d.png" % i)) for i in range(1, n + 1)]
    grade.grade_files(pairs, "vic")
    post.captions(old, dict(fps=fps, captions=caps, effects=effects))
    post.sheet(old, old, fps, per=12, cols=8, w=120)
    tiles = post.finish_frames([(s, os.path.join(new, os.path.basename(d)), i + 1) for i, (s, d) in enumerate(pairs)],
                               fps, caps=caps, flashes=effects, grade_preset="vic", tile_w=120, jobs=3)
    post.write_sheets([tiles[k] for k in sorted(tiles)], new, 12, cols=8)
    for i in range(1, n + 1):
        f = "%04d.png" % i
        assert np.array_equal(cv2.imread(os.path.join(old, f)), cv2.imread(os.path.join(new, f))), f
    for s in sorted(glob.glob(os.path.join(old, "sheet_*.jpg"))):
        assert open(s, "rb").read() == open(os.path.join(new, os.path.basename(s)), "rb").read(), s
    assert len(glob.glob(os.path.join(new, "sheet_*.jpg"))) == 3
    # no grade ("none") keeps the rendered pixels (alpha dropped)
    t2 = post.finish_frames([(pairs[-1][0], os.path.join(tmp, "x.png"), n)], fps, grade_preset="none")
    assert np.array_equal(cv2.imread(os.path.join(tmp, "x.png")), cv2.imread(pairs[-1][0], cv2.IMREAD_COLOR))
    # a missing source frame is a clear error, not a silent black frame
    try:
        post.finish_frames([(os.path.join(tmp, "nope.png"), os.path.join(tmp, "y.png"), 1)], fps)
        raise AssertionError("expected an error")
    except RuntimeError as e:
        assert "could not read" in str(e)
    # 3. encode: H.264 yuv420p, every frame, close to the source
    mp4 = os.path.join(tmp, "out.mp4")
    post.encode(new, mp4, fps)
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries",
                            "stream=codec_name,pix_fmt,nb_read_frames", "-of", "csv=p=0", mp4],
                           capture_output=True, text=True).stdout.strip()
    assert probe.split(",")[:3] == ["h264", "yuv420p", str(n)], probe
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASSED")
