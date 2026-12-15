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
import os

RENDERERS = ("auto", "eevee", "cycles", "cycles-gpu")

# OptiX denoiser weights. Some cloud GPU images (e.g. Colab T4) ship the
# driver without this file; Blender then fails hard at render time when the
# OPTIX denoiser is selected, instead of falling back.
OPTIX_WEIGHT_PATHS = (
    "/usr/share/nvidia/nvoptix.bin",
    "/usr/share/nvidia/nvoptix/nvoptix.bin",
    "/usr/lib/nvidia/nvoptix.bin",
    r"C:\ProgramData\NVIDIA Corporation\OptiX\nvoptix.bin",
)


def optix_weights_present():
    """True if the OptiX denoiser weights file exists in a known location."""
    return any(os.path.isfile(p) for p in OPTIX_WEIGHT_PATHS)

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
    """Enable only GPU devices of `kind`; CPU device explicitly OFF.

    Returns list of enabled device names and logs them. Leaving the CPU
    device enabled (or GPU devices not refreshed after switching
    compute_device_type) can make Cycles render CPU-bound while reporting
    device=GPU, so refresh, set every device explicitly, and verify.
    """
    enabled = []
    try:
        import bpy
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = kind
        prefs.get_devices()
        for d in prefs.devices:
            # GPU devices of the chosen type ON; CPU (and any other type) OFF.
            d.use = (d.type == kind)
            if d.use:
                enabled.append(d.name)
        # Refresh again so the enabled flags are committed before rendering.
        prefs.get_devices()
        enabled = [d.name for d in prefs.devices if getattr(d, "use", False)
                   and d.type == kind]
        print("VIC_RENDERER_DEVICES kind=%s enabled=%s cpu_off=%s" % (
            kind, enabled,
            all(not d.use for d in prefs.devices if d.type == "CPU")))
    except Exception as e:
        print("VIC_RENDERER_DEVICES failed kind=%s: %r" % (kind, e))
    return enabled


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
    """Cycles setup, everything on GPU when a GPU is present.

    Denoiser matters: OPENIMAGEDENOISE runs on CPU every frame and can
    dominate frame time / hide GPU use. With an OPTIX device use the
    OPTIX denoiser (GPU) when its weights file is present; if the weights
    are missing (e.g. Colab T4 has no /usr/share/nvidia/nvoptix.bin, and
    Blender fails hard instead of falling back), disable denoising so
    rendering stays GPU-only with no CPU denoise. OIDN only for CPU /
    non-OPTIX devices.
    """
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.samples = max(1, min(int(samples), 256))
    if device == "GPU" and gpu_type == "OPTIX" and not optix_weights_present():
        cy.use_denoising = False
        denoiser = "NONE"
        try:
            cy.denoiser = "NONE"
        except Exception:
            pass
        print("VIC_RENDERER_DENOISER none: OPTIX weights nvoptix.bin not "
              "found in %s; denoising disabled to stay GPU-only "
              "(no CPU OIDN fallback)" % (", ".join(OPTIX_WEIGHT_PATHS),))
    else:
        cy.use_denoising = True
        denoiser = "OPTIX" if (device == "GPU" and gpu_type == "OPTIX") \
            else "OPENIMAGEDENOISE"
        try:
            cy.denoiser = denoiser
        except Exception:
            # Older/newer Blender enum differences: fall back, never crash.
            try:
                cy.denoiser = "OPENIMAGEDENOISE"
                denoiser = "OPENIMAGEDENOISE (fallback)"
            except Exception:
                denoiser = "default"
    cy.max_bounces = 6 if final else 4
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 3
    cy.transparent_max_bounces = 8
    try:
        cy.device = device
    except Exception:
        pass
    enabled = []
    if device == "GPU" and gpu_type:
        enabled = enable_gpu_devices(gpu_type)
    # Speed-only settings; look/samples defaults unchanged.
    for obj, attr, val in (
        # Keep BVH/textures between frames of an animation render.
        (scene.render, "use_persistent_data", device == "GPU"),
        # Adaptive sampling stops easy pixels early; threshold is the
        # noise target, samples above remains the cap.
        (cy, "use_adaptive_sampling", True),
        (cy, "adaptive_threshold", 0.01 if final else 0.05),
        (cy, "use_light_tree", True),
        # One big GPU tile instead of many small CPU-style tiles.
        (cy, "use_auto_tile", device == "GPU"),
        (cy, "tile_size", 2048),
    ):
        try:
            setattr(obj, attr, val)
        except Exception:
            pass
    print("VIC_RENDERER_CYCLES device=%s gpu_type=%s denoiser=%s "
          "samples=%s enabled=%s" % (device, gpu_type, denoiser,
                                     cy.samples, enabled))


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
