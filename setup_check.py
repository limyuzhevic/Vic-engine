"""Checks that everything this project needs is on your computer, and fixes what it can.

    python setup_check.py           look only, change nothing
    python setup_check.py --fix     also install what is missing (Python packages, FFmpeg, Blender)
    python setup_check.py --kokoro  also set up the free offline voice (Kokoro, ~340 MB download)
    python setup_check.py --kokoro-refresh  force a fresh Kokoro download (the models are also
                                              verified on every setup_check and every voice run)
    python setup_check.py --fetch-assets     download the binary assets (pictures, sounds, models,
                                              ~109 MB, once) from the GitHub release and unpack them

It also reports the renderer: "auto" (the default) uses Cycles on a GPU when
one is found and falls back to Eevee when there is none. Set "renderer" in
settings.json to "eevee", "cycles" or "cycles-gpu" to force one, or pass
--renderer to run.py / story_render.py / make_video.py for a single render.

Every line says OK, or what is wrong and exactly what to do about it.
"""
import argparse
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"

PACKAGES = [  # (import name, pip name, what it is for)
    ("numpy", "numpy", "maths"),
    ("scipy", "scipy", "sound"),
    ("PIL", "pillow", "pictures"),
    ("cv2", "opencv-python-headless", "video frames"),
    ("soundfile", "soundfile", "sound files"),
    ("pocketsphinx", "pocketsphinx", "lines the captions up with the voice"),
    ("edge_tts", "edge-tts", "the free voice"),
]

problems = []


def ok(msg):
    print("  [OK]        " + msg)


def bad(msg, fix):
    print("  [MISSING]   " + msg)
    print("              -> " + fix)
    problems.append(msg)


def note(msg):
    print("  [OPTIONAL]  " + msg)


def run(cmd, **kw):
    print("              running: " + " ".join(cmd))
    return subprocess.run(cmd, **kw).returncode == 0


def have_winget():
    return WIN and shutil.which("winget") is not None


def check_python():
    v = sys.version_info
    if v < (3, 10):
        bad("Python %d.%d is too old (need 3.10 or newer)" % v[:2],
            "Install Python 3.12 from https://www.python.org/downloads/ (tick 'Add python.exe to PATH').")
    else:
        ok("Python %d.%d" % v[:2])


def check_packages(fix):
    missing = []
    for mod, pip, why in PACKAGES:
        try:
            importlib.import_module(mod)
        except Exception:
            missing.append((mod, pip, why))
    if missing and fix:
        print("  installing Python packages: " + ", ".join(p for _, p, _ in missing))
        run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], capture_output=True)
        run([sys.executable, "-m", "pip", "install"] + [p for _, p, _ in missing])
        importlib.invalidate_caches()
        missing = [m for m in missing if not _importable(m[0])]
    for mod, pip, why in missing:
        bad("Python package '%s' (%s)" % (pip, why), "Run:  python setup_check.py --fix")
    if not missing:
        ok("Python packages (%d)" % len(PACKAGES))


def _importable(mod):
    try:
        importlib.import_module(mod)
        return True
    except Exception:
        return False


def check_ffmpeg(fix):
    if shutil.which("ffmpeg"):
        return ok("FFmpeg (puts the video and sound together)")
    if fix:
        if have_winget():
            run(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements",
                 "--accept-package-agreements"])
        elif MAC and shutil.which("brew"):
            run(["brew", "install", "ffmpeg"])
        elif shutil.which("apt-get"):
            run(["sudo", "apt-get", "install", "-y", "ffmpeg"])
        if shutil.which("ffmpeg"):
            return ok("FFmpeg installed")
        if WIN:
            return bad("FFmpeg was installed but this window can't see it yet",
                       "Close this terminal (and Claude), open it again, and run the check again.")
    how = ("Run:  winget install Gyan.FFmpeg   (then close and reopen the terminal)" if WIN else
           "Run:  brew install ffmpeg" if MAC else "Run:  sudo apt-get install ffmpeg")
    bad("FFmpeg (puts the video and sound together)", how)


def check_blender(fix):
    import settings
    exe = settings.blender_exe(required=False)
    if not exe and fix:
        if have_winget():
            run(["winget", "install", "-e", "--id", "BlenderFoundation.Blender", "--accept-source-agreements",
                 "--accept-package-agreements"])
        elif MAC and shutil.which("brew"):
            run(["brew", "install", "--cask", "blender"])
        exe = settings.blender_exe(required=False)
    if not exe:
        return bad("Blender (the free 3D program that draws the video)",
                   "Download it free from https://www.blender.org/download/ and install it with the normal "
                   "settings. Already installed somewhere unusual? Put its full path in settings.json under "
                   "\"blender\".")
    try:
        out = subprocess.run([exe, "-b", "--factory-startup", "--python-expr",
                              "import bpy;print('BLV', bpy.app.version_string)"],
                             capture_output=True, text=True, timeout=180).stdout
        ver = next((l.split("BLV", 1)[1].strip() for l in out.splitlines() if l.startswith("BLV")), "?")
    except Exception as e:  # noqa: BLE001
        return bad("Blender is installed but would not start (%s)" % e, "Reinstall Blender from blender.org.")
    major = int(ver.split(".")[0]) if ver[:1].isdigit() else 0
    if major and major < 4:
        return bad("Blender %s is too old (need 4.2 or newer)" % ver, "Install the newest Blender from blender.org.")
    ok("Blender %s" % ver)


def check_renderer():
    """Report the GPU / renderer: the detection runs inside Blender so it
    sees the real Cycles devices. Never a failure: no GPU just means Eevee
    (the fallback), which is the normal result on machines without a GPU."""
    import settings
    exe = settings.blender_exe(required=False)
    if not exe:
        return
    requested = settings.renderer()
    script = ("import sys, json\n"
              "sys.path.insert(0, %r)\n"
              "import renderer\n"
              "print('VIC_RENDERER_JSON ' + json.dumps(renderer.resolve(%r)))\n"
              % (os.path.join(ROOT, "bounce", "render"), requested))
    tmp = os.path.join(tempfile.gettempdir(), "vic-renderer-check.py")
    try:
        with open(tmp, "w", encoding="utf8") as f:
            f.write(script)
        out = subprocess.run([exe, "-b", "--python", tmp], capture_output=True,
                             text=True, timeout=300).stdout
    except Exception as e:  # noqa: BLE001 - Blender not starting is already reported above
        note("Renderer check could not run inside Blender (%s); rendering will fall back to Eevee." % e)
        return
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    info = None
    for line in out.splitlines():
        if line.startswith("VIC_RENDERER_JSON "):
            try:
                info = json.loads(line[len("VIC_RENDERER_JSON "):])
            except Exception:  # noqa: BLE001
                pass
    if not info:
        note("Renderer check got no answer from Blender; rendering will fall back to Eevee.")
        return
    if requested == "eevee":
        ok("Renderer: eevee (forced in settings.json; a GPU would be ignored)")
    elif info["effective"] == "cycles-gpu":
        ok("Renderer: %s -> Cycles on GPU (%s: %s)"
           % (requested, info["gpu_type"], ", ".join(info["gpu_names"])))
    elif info["effective"] == "cycles-cpu":
        ok("Renderer: %s -> Cycles on CPU (no GPU found; Eevee is faster for previews)" % requested)
    else:
        ok("Renderer: %s -> Eevee (no GPU found — will use Eevee)" % requested)


# Binary assets (pictures, sounds, models) are too big for the code repo, so
# they ship as one zip in a GitHub Release. The zip holds 597 files under
# assets/ (about 109 MB to download, 126 MB unpacked), including the large
# animation file assets/anims/r15.json (6.7 MB), which is too big to push to
# GitHub as a single file through the connector. Its SHA-256 is recorded in
# assets.sha256 and below, so a damaged or tampered download is caught.
ASSETS_TAG = "v0.1.0-assets"
ASSETS_ZIP_URL = ("https://github.com/limyuzhevic/Vic-engine/releases/download/"
                  + ASSETS_TAG + "/assets.zip")
ASSETS_SHA256 = "2cf50e4b23ff0d55720a3dea04e903a744b2763629d2ba2246a0cb48664c5193"
ASSETS_SENTINELS = ("assets/cast_lineup.jpg",
                    "assets/fonts/Fredoka-var.ttf",
                    "assets/generated/faces/neutral.png",
                    "assets/anims/r15.json")


def assets_present():
    return all(os.path.isfile(os.path.join(ROOT, s)) for s in ASSETS_SENTINELS)


def fetch_assets():
    """Download assets.zip from the GitHub release, check its SHA-256, unpack it."""
    print("  downloading the assets from the release (%s) ..." % ASSETS_ZIP_URL)
    tmp = os.path.join(tempfile.gettempdir(), "vic-story-assets.zip")
    for attempt in range(3):                              # a dropped connection gets two more tries
        try:
            with urllib.request.urlopen(ASSETS_ZIP_URL, timeout=600) as r, open(tmp, "wb") as f:
                while True:
                    chunk = r.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
            break
        except Exception as e:  # noqa: BLE001 - network errors, 404 if the release is not up yet
            if attempt < 2 and "404" not in str(e):
                print("  download interrupted (%s), trying again..." % e)
                time.sleep(3 * (attempt + 1))
                continue
            print("  could not download the assets (%s)" % e)
            print("  The release may not be published yet: upload assets.zip to the")
            print("  GitHub release %s, then run this check again." % ASSETS_TAG)
            return False
    print("  downloaded %.1f MB, checking SHA-256 ..." % (os.path.getsize(tmp) / 1048576))
    h = hashlib.sha256()
    with open(tmp, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    if h.hexdigest() != ASSETS_SHA256:
        print("  SHA-256 does not match assets.sha256 — the download is damaged, deleting it.")
        os.remove(tmp)
        return False
    print("  SHA-256 matches, unpacking into assets/ ...")
    with zipfile.ZipFile(tmp) as z:
        z.extractall(ROOT)
    os.remove(tmp)
    return True


def check_assets(fetch):
    if assets_present():
        return ok("Assets (pictures, sounds, models)")
    if fetch:
        if fetch_assets() and assets_present():
            return ok("Assets downloaded from the release and unpacked")
        return bad("Assets could not be downloaded",
                   "Upload assets.zip to the GitHub release %s, then run:  "
                   "python setup_check.py --fetch-assets" % ASSETS_TAG)
    bad("Assets (pictures, sounds, models) are not here yet",
        "Run:  python setup_check.py --fetch-assets  (downloads assets.zip from the "
        "GitHub release, about 109 MB, once)")


def check_voice(kokoro, refresh=False):
    import settings
    cfg = settings.load()["voice"]
    p = cfg.get("provider", "kokoro")
    if p == "elevenlabs":
        if settings.key("ELEVENLABS_API_KEY"):
            ok("Voice: ElevenLabs (key found in keys.env)")
        else:
            bad("Voice is set to ElevenLabs but there is no key",
                "Put ELEVENLABS_API_KEY=... in keys.env, or set \"provider\": \"kokoro\" in settings.json (free, offline).")
    elif p == "kokoro":
        kokoro = True
        ok("Voice: Kokoro, high-pitched (%s, speed %s)" % (cfg.get("kokoro_voice"), cfg.get("speed")))
    else:
        ok("Voice: free Microsoft voice (%s)" % cfg.get("edge_voice"))
    if kokoro:
        if not _importable("kokoro_onnx"):
            run([sys.executable, "-m", "pip", "install", "kokoro-onnx"])
            importlib.invalidate_caches()
        if _importable("kokoro_onnx"):
            sys.path.insert(0, os.path.join(ROOT, "audio_tools"))
            import make_voice
            make_voice.ensure_kokoro(force=refresh)
            ok("Offline voice (Kokoro) ready")
        else:
            bad("Offline voice (Kokoro) would not install on this Python",
                "Use the free Microsoft voice instead (the default), or install Python 3.12.")


def check_extras():
    from rbx import opencloud
    if opencloud.read_key():
        ok("Roblox Open Cloud API key connected (custom sets unlocked: "
           "python sets.py custom <name> --accessory <catalog id>)")
    else:
        note("No Roblox Open Cloud API key connected: sets/characters can only use the bundled "
             "clothes (that's fine). Connect a free key to make custom sets: python sets.py connect")
    roblox = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "Versions") if WIN else \
        "/Applications/Roblox.app" if MAC else ""
    if roblox and os.path.exists(roblox):
        ok("Roblox is installed (needed only to make new characters)")
    else:
        note("Roblox is not installed: you can still make videos; install it only to make new characters")


def make_personal_files():
    for src, dst in (("settings.example.json", "settings.json"), ("keys.example.env", "keys.env")):
        if not os.path.exists(os.path.join(ROOT, dst)) and os.path.exists(os.path.join(ROOT, src)):
            shutil.copy(os.path.join(ROOT, src), os.path.join(ROOT, dst))
            print("  made %s (your own settings; safe to edit)" % dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--kokoro", action="store_true")
    ap.add_argument("--kokoro-refresh", action="store_true",
                    help="force a fresh download of the Kokoro voice models")
    ap.add_argument("--fetch-assets", action="store_true",
                    help="download the binary assets zip from the GitHub release and unpack it")
    a = ap.parse_args()
    print("\nChecking your computer for the Vic Story Engine...\n")
    make_personal_files()
    check_python()
    check_packages(a.fix)
    check_ffmpeg(a.fix)
    check_blender(a.fix)
    check_renderer()
    check_assets(a.fix or a.fetch_assets)
    if not any("package" in p for p in problems):
        check_voice(a.kokoro or a.kokoro_refresh, refresh=a.kokoro_refresh)
    check_extras()
    print()
    if problems:
        print("NOT READY YET: %d thing(s) to fix (see [MISSING] above)." % len(problems))
        if not a.fix:
            print("Tip: run  python setup_check.py --fix  to install them automatically.")
        sys.exit(1)
    print("ALL READY! Make the test video with:  python make_video.py demo")


if __name__ == "__main__":
    main()
