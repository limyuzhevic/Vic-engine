"""Renderer selection for Vic Story Engine (Blender side).

The engine renders with the GPU when one is available and falls back to
Eevee when there is not:

    renderer = "auto"        # default: Cycles on a GPU if one is found, else Eevee
    renderer = "eevee"       # always Eevee (the old behaviour; works everywhere)
    renderer = "cycles"      # always Cycles, on the CPU if there is no GPU
    renderer = "cycles-gpu"  # Cycles on the GPU; falls back to Eevee if no GPU is found

GPU detection runs inside Blender through the Cycles preferences: for each
compute device type (OPTIX, CUDA, HIP, METAL, ONEAPI) it asks Blender for
that type's devices and takes the first type with a real device. A machine
with no GPU (this project's dev VM, most laptops without a discrete card)
simply gets Eevee, exactly as before.

The setting lives in settings.json under "renderer" (see settings.py) and
can be overridden per render with --renderer on run.py / story_render.py /
make_video.py, or with the VIC_RENDERER environment variable.

Nothing here fails when there is no GPU: detection is all try/except, and
the Eevee path is unchanged from the original engine.
"""
import json

RENDERERS = ("auto", "eevee", "cycles", "cycles-gpu")

# Compute device types Blender's Cycles can use, best first. OPTIX (NVIDIA
# RTX) is fastest where it exists; CUDA covers older NVIDIA cards; HIP is
# AMD on Windows/Linux, METAL is Apple Silicon, ONEAPI is Intel Arc.
GPU_DEVICE_TYPES = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")


def normalize(value):
    """Coerce a renderer setting to one of RENDERERS; anything unknown means auto."""
    v = str(value or "auto").strip().lower().replace("_", "-")
    if v in ("gpu", "cycle-gpu", "cyclesgpu"):
        v = "cycles-gpu"
    return v if v in RENDERERS else "auto"


def detect_gpu_devices():
    """[(device_type, device_name), ...] for every GPU Blender can see, [] if none.

    Runs inside Blender only; returns [] anywhere else (or if Cycles is
    unavailable), so callers can always fall back to Eevee.
    """
    try:
        import bpy
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except Exception:
        return []
    found = []
    for kind in GPU_DEVICE_TYPES:
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                if d.type == kind:
                    found.append((kind, d.name))
        except Exception:
            continue
    return found


def enable_gpu_devices(kind):
    """Enable the devices of `kind` in the Cycles preferences (GPU compute on)."""
    try:
        import bpy
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = kind
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == kind)
    except Exception:
        pass


def resolve(requested="auto"):
    """Pick the engine for this machine. Returns a JSON-safe dict:

    {"requested": ..., "effective": "eevee" | "cycles-gpu" | "cycles-cpu",
     "engine": "BLENDER_EEVEE" | "CYCLES", "device": "GPU" | "CPU" | None,
     "gpu_type": "CUDA" | ..., "gpu_names": [...], "note": ...}
    """
    requested = normalize(requested)
    info = {"requested": requested, "effective": "eevee", "engine": "BLENDER_EEVEE",
            "device": None, "gpu_type": None, "gpu_names": [], "note": ""}
    if requested == "eevee":
        info["note"] = "renderer forced to eevee"
        return info
    gpus = detect_gpu_devices()
    if requested in ("auto", "cycles-gpu"):
        if gpus:
            kind = gpus[0][0]
            info.update(effective="cycles-gpu", engine="CYCLES", device="GPU",
                        gpu_type=kind, gpu_names=[n for _, n in gpus],
                        note="GPU found (%s): %s" % (kind, ", ".join(n for _, n in gpus)))
            return info
        if requested == "cycles-gpu":
            info["note"] = "cycles-gpu asked for but no GPU was found; falling back to Eevee"
        else:
            info["note"] = "no GPU found; falling back to Eevee"
        return info
    # requested == "cycles": Cycles on whatever is available, GPU preferred.
    if gpus:
        kind = gpus[0][0]
        info.update(effective="cycles-gpu", engine="CYCLES", device="GPU",
                    gpu_type=kind, gpu_names=[n for _, n in gpus],
                    note="Cycles on GPU (%s): %s" % (kind, ", ".join(n for _, n in gpus)))
        return info
    info.update(effective="cycles-cpu", engine="CYCLES", device="CPU",
                note="Cycles on CPU (no GPU found)")
    return info


def describe(info):
    """One-line summary for render logs, e.g. 'cycles-gpu (CUDA: GeForce RTX 4060)'."""
    if info["effective"] == "cycles-gpu":
        return "cycles-gpu (%s: %s)" % (info["gpu_type"], ", ".join(info["gpu_names"]))
    return info["effective"]


def configure_eevee(scene, samples, final):
    """The original Eevee setup, unchanged: TAA samples, raytraced shadows on
    final, fast GI, soft shadows where Blender 5 supports them."""
    scene.render.engine = "BLENDER_EEVEE"
    ee = scene.eevee
    ee.taa_render_samples = samples
    for attr, val in (("use_shadows", True), ("use_raytracing", final), ("shadow_ray_count", 3 if final else 2),
                      ("shadow_step_count", 12 if final else 8), ("use_fast_gi", True),
                      ("fast_gi_distance", 6.0), ("shadow_resolution_scale", 1.0 if final else 0.75),
                      ("use_soft_shadows", True),
                      ("bokeh_max_size", 60.0), ("gi_diffuse_bounces", 2)):
        try:
            setattr(ee, attr, val)
        except Exception:
            pass
    try:
        ee.ray_tracing_options.resolution_scale = "2"
    except Exception:
        pass


def configure_cycles(scene, samples, final, device="GPU", gpu_type=None):
    """Cycles setup: denoising on (low sample counts stay clean), modest
    bounces so previews stay fast, GPU compute when a GPU was detected."""
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.samples = max(1, min(int(samples), 256))
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 6 if final else 4
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 3
    cy.transparent_max_bounces = 8
    try:
        cy.device = device
    except Exception:
        pass
    if device == "GPU" and gpu_type:
        enable_gpu_devices(gpu_type)


def configure(scene, samples, final, requested="auto"):
    """Resolve + configure in one call; returns the resolve() info dict."""
    info = resolve(requested)
    if info["engine"] == "CYCLES":
        configure_cycles(scene, samples, final, device=info["device"] or "CPU",
                         gpu_type=info["gpu_type"])
    else:
        configure_eevee(scene, samples, final)
    return info


if __name__ == "__main__":
    # Blender-side self-check:  blender -b --python renderer.py -- [auto|eevee|cycles|cycles-gpu]
    import sys
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    print("VIC_RENDERER_JSON " + json.dumps(resolve(argv[0] if argv else "auto")))
