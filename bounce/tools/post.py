"""After the Blender render: burn flashes + captions, contact sheets, MP4.

Caption look measured on the references (groceries f150, shower f60, at 540x960):
  title  white semibold (Builder Sans-like; we use Segoe UI Variable Semibold Display, tracked -3.5 %), black
         stroke 3 px, faint soft shadow; cap height 22.5 px (4.17 % of width), first baseline at 20 % of height,
         line pitch 39 px, wrapped at 72 % of width. Never animates.
  sub    speaker line "Name: two words": same style at 0.7x cap height, baseline 33.5 px under the title's last
         baseline (or at the single-line position when there is no title). Hard cuts.
  voice  spoken-word caption (slap video): bold grotesk (Arial Bold), white, pop-in 0.78 -> 1.0 in 3 frames
  scream same, red #e8303a
  big    large centre-low text (legacy)
Flash effects (S.effect(t, "flash", color="#ffffff", half=3, peak=1.0)): one full frame at t, then an exponential
fade with a half-life of `half` 30-fps frames (slap f278: 170 -> 157 -> 147 -> 131 ...).
"""
import glob
import math
import os
import subprocess
import threading

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WINF = os.environ.get("WINDIR", r"C:\Windows") + r"\Fonts"
TITLE_FONTS = [(os.path.join(WINF, "SegUIVar.ttf"), "Semibold Display"), (os.path.join(WINF, "seguisb.ttf"), None),
               (os.path.join(ROOT, "assets", "fonts", "Montserrat-800.ttf"), None)]
VOICE_FONTS = [(os.path.join(WINF, "arialbd.ttf"), None)] + TITLE_FONTS
# sizes relative to frame width (W) / height (H), from the 540x960 measurements
STYLES = {
    "title": dict(fonts=TITLE_FONTS, cap=24.0 / 540, base=192.5 / 960, pitch=39 / 960, stroke=3 / 540,
                  track=-0.035, wrap=0.72, color=(255, 255, 255)),
    "sub": dict(fonts=TITLE_FONTS, cap=16.0 / 540, base=226.0 / 960, below=33.5 / 960, pitch=30 / 960,
                stroke=2.6 / 540, track=-0.03, wrap=0.8, color=(255, 255, 255)),
    "voice": dict(fonts=VOICE_FONTS, cap=30.0 / 540, base=228 / 960, pitch=50 / 960, stroke=2.5 / 540, track=0.0,
                  wrap=0.8, color=(255, 255, 255), pop=True),
    "scream": dict(fonts=VOICE_FONTS, cap=34.0 / 540, base=230 / 960, pitch=54 / 960, stroke=2.5 / 540,
                   track=0.0, wrap=0.8, color=(232, 48, 58), pop=True),
    "big": dict(fonts=TITLE_FONTS, cap=30.0 / 540, base=0.64, pitch=56 / 960, stroke=4 / 540, track=-0.02,
                wrap=0.85, color=(255, 255, 255)),
}
# "word": one spoken word at a time, lowercase, rounded heavy (user reference "nobody", 2026-11-18):
# Fredoka Bold, white, thick black stroke, soft drop shadow, pops in.
WORD_FONTS = [(os.path.join(ROOT, "assets", "fonts", "Fredoka-var.ttf"), (700, 100))] + TITLE_FONTS
STYLES["word"] = dict(fonts=WORD_FONTS, cap=36.0 / 540, base=0.61, pitch=56 / 960, stroke=5.5 / 540, track=0.0,
                      wrap=0.9, color=(255, 255, 255), pop=True)
_font_cache = {}


def _setvar(f, var):
    if isinstance(var, (list, tuple)):
        f.set_variation_by_axes(list(var))
    elif var:
        f.set_variation_by_name(var)


def _font(style, cap_px):
    """Font whose capital H is cap_px tall. One font object per thread (FreeType faces are not thread-safe)."""
    key = (style, cap_px, threading.get_ident())
    if key in _font_cache:
        return _font_cache[key]
    for path, var in STYLES[style]["fonts"]:
        if not os.path.exists(path):
            continue
        try:
            f = ImageFont.truetype(path, 100)
            _setvar(f, var)
            b = f.getbbox("H")
            size = max(6, int(round(100 * cap_px / (b[3] - b[1]))))
            f = ImageFont.truetype(path, size)
            _setvar(f, var)
            _font_cache[key] = f
            return f
        except Exception:
            continue
    raise RuntimeError("no caption font found")


def _advances(font, text, track_px):
    """x offset of every character (kerning from prefix lengths) plus tracking."""
    xs = []
    for i in range(len(text)):
        xs.append(font.getlength(text[:i]) + i * track_px)
    width = font.getlength(text) + max(0, len(text) - 1) * track_px
    return xs, width


def _wrap(font, text, track_px, max_w):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            t = (cur + " " + w).strip()
            if cur and _advances(font, t, track_px)[1] > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
    return lines


def _layout(img, text, style, baseline_px=None, scale=1.0):
    """-> list of (line, x, baseline_y, font, track_px, stroke) and the last baseline."""
    W, H = img.size
    st = STYLES[style]
    cap = st["cap"] * W * scale
    font = _font(style, round(cap * 4) / 4)
    track = st["track"] * font.size
    sw = max(1, int(round(st["stroke"] * W * scale)))
    lines = _wrap(font, text, track, st["wrap"] * W)
    y = baseline_px if baseline_px is not None else st["base"] * H
    out = []
    for i, ln in enumerate(lines):
        w = _advances(font, ln, track)[1]
        out.append((ln, (W - w) / 2, y + i * st["pitch"] * H, font, track, sw))
    return out, out[-1][2] if out else y


_shadow_cache = {}


def _shadow(size, items):
    """Blurred drop shadow of the caption text: (RGBA crop, (left, top)) in frame coordinates.
    Drawn and blurred only inside a box around the text (with a wide margin, so the blur never reaches the box's
    edge) instead of over the whole frame: same pixels, many times faster. Cached: a word stays on screen for
    several frames with exactly the same layout."""
    W, H = size
    key = (size, tuple((ln, x, y, id(font), track, sw) for ln, x, y, font, track, sw in items))
    hit = _shadow_cache.get(key)
    if hit is not None:
        return hit
    rad = max(1.0, max(sw for *_, sw in items) * 1.1)
    margin = int(math.ceil(6 * rad)) + 8
    x0 = y0 = 10 ** 9
    x1 = y1 = -10 ** 9
    for ln, x, y, font, track, sw in items:
        asc, desc = font.getmetrics()
        _, width = _advances(font, ln, track)
        x0, x1 = min(x0, x - 2 * sw - font.size), max(x1, x + width + 2 * sw + font.size)
        y0, y1 = min(y0, y - asc - 2 * sw), max(y1, y + desc + 3 * sw)
    left, top = max(0, int(math.floor(x0)) - margin), max(0, int(math.floor(y0)) - margin)
    right, bottom = min(W, int(math.ceil(x1)) + margin), min(H, int(math.ceil(y1)) + margin)
    if right <= left or bottom <= top:
        left, top, right, bottom = 0, 0, W, H
    sh = Image.new("RGBA", (right - left, bottom - top), (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    for ln, x, y, font, track, sw in items:
        xs, _ = _advances(font, ln, track)
        for ch, cx in zip(ln, xs):
            d.text((x + cx + sw * 0.5 - left, y + sw * 1.2 - top), ch, font=font, anchor="ls", fill=(0, 0, 0, 110),
                   stroke_width=sw, stroke_fill=(0, 0, 0, 110))
    hit = (sh.filter(ImageFilter.GaussianBlur(rad)), (left, top))
    if len(_shadow_cache) > 256:
        _shadow_cache.clear()
    _shadow_cache[key] = hit
    return hit


def _render(img, items, color, shadow=True):
    if shadow and items:
        crop, dest = _shadow(img.size, items)
        img.alpha_composite(crop, dest=dest)
    d = ImageDraw.Draw(img)
    for pass_ in ("stroke", "fill"):           # all strokes first so neighbouring letters' strokes never cover fills
        for ln, x, y, font, track, sw in items:
            xs, _ = _advances(font, ln, track)
            for ch, cx in zip(ln, xs):
                if pass_ == "stroke":
                    d.text((x + cx, y), ch, font=font, anchor="ls", fill=(0, 0, 0, 255), stroke_width=sw,
                           stroke_fill=(0, 0, 0, 255))
                else:
                    d.text((x + cx, y), ch, font=font, anchor="ls", fill=color + (255,))


def _draw_caps(img, live, t, fps):
    """live: [(t0, t1, text, style)] -> draws title(s) first, then subs under the last title line."""
    last_title_base = None
    order = {"title": 0, "big": 1, "voice": 2, "scream": 2, "sub": 3}
    for t0, t1, text, style in sorted(live, key=lambda c: order.get(c[3], 9)):
        style = style if style in STYLES else "title"
        st = STYLES[style]
        scale = 1.0
        if st.get("pop"):
            k = (t - t0) * 30.0                    # 30-fps frames since the caption appeared
            if k < 3:
                u = min(1.0, max(0.0, k / 3.0))
                scale = 0.78 + 0.22 * (1 - (1 - u) ** 2)
        base = None
        if style == "sub" and last_title_base is not None:
            base = last_title_base + st["below"] * img.size[1]
        items, lb = _layout(img, text, style, base, scale)
        if style == "title":
            last_title_base = lb
        _render(img, items, st["color"])


def _flash_alpha(effects, t):
    a, col = 0.0, (255, 255, 255)
    for e in effects:
        if e.get("kind") != "flash":
            continue
        dt = (t - e["t"]) * 30.0
        if dt < -1e-6:
            continue
        v = e.get("peak", 1.0) * 0.5 ** (dt / max(0.1, e.get("half", 3.0)))
        if dt > e.get("frames", 30):
            v = 0.0
        if v > a:
            a, c = v, e.get("color", "#ffffff").lstrip("#")
            col = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return (a if a >= 0.02 else 0.0), col


def burn(img, t, caps, flashes, fps):
    """Flash + captions for the frame at time t, drawn on a PIL image. Returns the (RGBA) image, or None when the
    frame needs nothing (no caption on screen and no flash)."""
    live = [c for c in caps if c[0] <= t + 1e-6 < c[1]]
    fa, fcol = _flash_alpha(flashes, t)
    if not live and fa <= 0:
        return None
    img = img.convert("RGBA")
    if fa > 0:
        img = Image.blend(img, Image.new("RGBA", img.size, fcol + (255,)), min(1.0, fa))
    if live:
        _draw_caps(img, live, t, fps)
    return img


def captions(fdir, data):
    """Burn flash effects and captions into the rendered frames (in place)."""
    caps = data.get("captions") or []
    flashes = [e for e in (data.get("effects") or []) if e.get("kind") == "flash"]
    if not caps and not flashes:
        return
    fps = data["fps"]
    for f in sorted(glob.glob(os.path.join(fdir, "*.png"))):
        t = (int(os.path.basename(f)[:-4]) - 1) / fps
        if not any(c[0] <= t + 1e-6 < c[1] for c in caps) and _flash_alpha(flashes, t)[0] <= 0:
            continue
        img = burn(Image.open(f), t, caps, flashes, fps)
        if img is not None:
            img.convert("RGB").save(f)


def finish_frames(pairs, fps, caps=(), flashes=(), grade_preset=None, tile_w=None, jobs=None, png_level=1,
                  grade_backend="cpu"):
    """One pass per frame, for the whole story (story_render): read the rendered frame, colour grade it, burn its
    caption/flash, write it, and (tile_w) make its contact-sheet tile. Same pixels as grade.grade_files ->
    captions -> sheet one after the other, but each frame is read and written once instead of three times, and
    frames are done in parallel. pairs: [(src_png, dst_png, frame_number)]. Returns {frame_number: tile}.
    grade_backend: "cpu" (default/reference), "auto" (OpenCL grade with CPU fallback), or "opencl" (require the
    GPU grade; fails before any frame is written when no usable OpenCL device exists)."""
    from concurrent.futures import ThreadPoolExecutor
    caps, flashes = list(caps or []), [e for e in (flashes or []) if e.get("kind") == "flash"]
    G = None
    backend = "cpu"
    if grade_preset and grade_preset != "none":
        import grade as G
        backend = G.resolve_backend(grade_backend, grade_preset)
    elif grade_backend not in ("cpu", "auto", "opencl"):
        raise ValueError("backend must be cpu, auto or opencl")

    def one(job):
        src, dst, n = job
        bgr = cv2.imread(src, cv2.IMREAD_COLOR)
        if bgr is None:
            raise RuntimeError("could not read frame %s" % src)
        if G is not None:
            bgr = G.grade_bgr(bgr, grade_preset, backend)
        img = burn(Image.fromarray(np.ascontiguousarray(bgr[..., ::-1])), (n - 1) / fps, caps, flashes, fps)
        if img is not None:
            bgr = np.ascontiguousarray(np.asarray(img.convert("RGB"))[..., ::-1])
        if not cv2.imwrite(dst, bgr, [cv2.IMWRITE_PNG_COMPRESSION, png_level]):
            raise RuntimeError("could not write frame %s" % dst)
        return n, (_tile(bgr, n, fps, tile_w) if tile_w else None)

    # 8 caps memory on big machines; the GPU grade holds many float intermediates
    # per frame, so cap its feeding threads at 6 (best throughput upstream too)
    workers = jobs or max(1, min(6 if backend != "cpu" else 8, os.cpu_count() or 1))
    with ThreadPoolExecutor(workers) as ex:
        return dict(ex.map(one, pairs))


def _tile(im, n, fps, w):
    """Contact-sheet tile of frame n (BGR image): frame number + time bar over the frame shrunk to w px wide."""
    h = int(im.shape[0] * w / im.shape[1])
    im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
    bar = np.zeros((14, w, 3), np.uint8)
    cv2.putText(bar, "%d %.2fs" % (n, (n - 1) / fps), (2, 11), cv2.FONT_HERSHEY_PLAIN, 0.8, (80, 255, 255), 1)
    return np.vstack([bar, im])


def write_sheets(tiles, out, per, cols=6):
    """tiles: list of tiles in frame order -> sheet_01.jpg, sheet_02.jpg ... (per tiles each) in out."""
    for s in range(0, len(tiles), per):
        chunk = list(tiles[s:s + per])
        while len(chunk) % cols:
            chunk.append(np.zeros_like(chunk[0]))
        rows = [np.hstack(chunk[i:i + cols]) for i in range(0, len(chunk), cols)]
        cv2.imwrite(os.path.join(out, "sheet_%02d.jpg" % (s // per + 1)), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


def sheet(fdir, out, fps, per=None, cols=6, w=180):
    files = sorted(glob.glob(os.path.join(fdir, "*.png")))
    per = per or fps
    write_sheets([_tile(cv2.imread(f), int(os.path.basename(f)[:-4]), fps, w) for f in files], out, per, cols)


def encode(fdir, mp4, fps):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", os.path.join(fdir, "%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16.5", "-preset", "faster", mp4], check=True)
