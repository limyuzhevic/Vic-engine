#!/usr/bin/env python3
"""Sets agent: fetch the sets, props and simple animations a story needs that the engine doesn't have yet.

Runs between the story/script agent and the render, headless (Kaggle T4 / Saturn Cloud / any CPU box, no Blender):

    python sets_agent.py bounce/clips/<clip>              reads <clip>/plan.json (+ script.txt), edits plan.json in place
    python sets_agent.py <plan.json> --out plan2.json     or any plan file
    python sets_agent.py <clip> --dry-run                 decide + search only, change nothing
    python sets_agent.py <clip> --fetch-only              render box: just download + convert the models plan.json names
    python sets_agent.py <clip> --need '[{"name":"snowman","query":"snowman","height":6,"uses":[{"beat":0,"pos":[4,-2]}]}]'
                                                          skip the AI and fetch exactly this (tests / manual use)
    python sets_agent.py <clip> --need @<clip>/sets_need.json   exactly what the shot plan asks for (shot_plan.py)

What it does
 1. Groq (openai/gpt-oss-120b -> qwen/qwen3.8-27b -> openai/gpt-oss-20b) reads the plan and the engine's inventory
    (sets, prop library, converted models) and lists anything a line names that can't be shown yet. None -> the plan
    passes through unchanged.
 2. Searches the Roblox Creator Store: Open Cloud POST /toolbox-service/v2/assets:search (creator-store-product:read);
    if the key lacks that scope it falls back to the public toolbox search. Picks free, well-rated Models/MeshParts.
 3. Downloads them through Open Cloud asset delivery (legacy-asset:manage, CDN file fetched with gzip) and converts
    them with rbx/model.py -> assets/models/<id>/model.npz (what the Blender renderer loads) + model.glb + model.obj
    (with textures) for other engines (Vic-engine-lite / Three.js).
 0. (2026-12-29) Dresses every beat's set with built-in props, mood lighting and animated elements tied to the
    narrated words (set_dresser.py), then runs the set gate (too few props / no animation / spooky without mood).
 4. Places them in the beats the agent chose ({"model": id, ...} props, scaled to a real height, kept clear of the
    actors) and turns simple animations (move, hop, spin, bob, drop, grow, shake) into prop path keyframes.
Writes <clip>/sets_report.json (what was needed, found, converted, placed, timings, any API scope gaps) and keeps the
original plan as plan.before_sets.json.

Keys (never printed or logged): ROBLOX_API_KEY (or ROBLOX_OPEN_CLOUD_API_KEY) and GROQ_API_KEY from the environment
or keys.env. Exit code is 0 whenever the plan file is valid afterwards (a failed fetch leaves that item out and says so
in the report), so the render can always go on.
"""
import argparse
import glob
import gzip
import json
import math
import os
import re
import shutil
import struct
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ROOT, os.path.join(ROOT, "bounce", "core")]
MODELS = os.path.join(ROOT, "assets", "models")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
OC_SEARCH = "https://apis.roblox.com/toolbox-service/v2/assets:search"
PUB_SEARCH = "https://apis.roblox.com/toolbox-service/v1/marketplace/%d?keyword=%s&limit=%d&includeOnlyVerifiedCreators=false"
PUB_DETAILS = "https://apis.roblox.com/toolbox-service/v1/items/details?assetIds=%s"
DELIVERY = "https://apis.roblox.com/asset-delivery-api/v1/assetId/%d"
MODEL_TYPES = {10: "Model", 40: "MeshPart"}
LIB = None               # sets library (sets_library.py): reuse models earlier runs already fetched
MAX_ITEMS = 3            # at most this many new things per story
MAX_TRIES = 3            # candidates tried per thing before giving up on it
LOG = []
GAPS = []                # API scope / permission problems, for the report


def log(msg):
    LOG.append(msg)
    print("[sets] " + msg, flush=True)


# ------------------------------------------------------------------ keys (never printed)
def _keys_env():
    out = {}
    p = os.path.join(ROOT, "keys.env")
    if os.path.exists(p):
        for line in open(p, encoding="utf8").read().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v:
                    out[k.strip()] = v
    return out


def key(*names):
    env = _keys_env()
    for n in names:
        v = (os.environ.get(n) or "").strip() or env.get(n)
        if v:
            return v
    return None


ROBLOX_KEY = key("ROBLOX_API_KEY", "ROBLOX_OPEN_CLOUD_API_KEY")
GROQ_KEY = key("GROQ_API_KEY")
_SECRETS = [k for k in (ROBLOX_KEY, GROQ_KEY, key("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")) if k]


def scrub(text):
    text = str(text)
    for s in _SECRETS:
        text = text.replace(s, "<hidden>")
    return re.sub(r"https://[^\s\"']*(rbxcdn|roblox)\.com/[^\s\"']*\?[^\s\"']*", "<cdn-link>", text)[:400]


# ------------------------------------------------------------------ http
class HttpError(RuntimeError):
    def __init__(self, status, body):
        super().__init__("HTTP %s: %s" % (status, scrub(body)))
        self.status, self.body = status, scrub(body)


def http(url, data=None, headers=None, timeout=45, method=None, gz=False):
    h = {"User-Agent": "vic-story-engine sets_agent", "Accept": "application/json"}
    h.update(headers or {})
    if gz:
        h["Accept-Encoding"] = "gzip"
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        raw = r.read()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode("utf8", "replace")) from None
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw


def roblox_headers():
    return {"x-api-key": ROBLOX_KEY} if ROBLOX_KEY else {}


# ------------------------------------------------------------------ Groq
def groq_json(system, user, max_tokens=2500):
    hdr = {"Authorization": "Bearer " + GROQ_KEY} if GROQ_KEY else {}
    last = None
    for model in GROQ_MODELS:
        body = {"model": model, "temperature": 0.2, "max_completion_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if "gpt-oss" in model:
            body["reasoning_effort"] = "low"
        if model.startswith("qwen/"):
            body["reasoning_effort"] = "none"
        for attempt in range(2):
            try:
                t0 = time.time()
                r = json.loads(http(GROQ_URL, body, hdr, timeout=90))
                txt = r["choices"][0]["message"]["content"] or ""
                txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
                m = re.search(r"\{.*\}", txt, re.S)
                out = json.loads(m.group(0) if m else txt)
                log("groq %s answered in %.1fs" % (model, time.time() - t0))
                return out, model
            except HttpError as e:
                last = "%s: %s" % (model, e)
                if e.status == 400 and "reasoning_effort" in e.body and "reasoning_effort" in body:
                    body.pop("reasoning_effort")       # model without that switch: ask again without it
                    continue
                if e.status == 429 and attempt == 0:
                    time.sleep(8)
                    continue
                break
            except Exception as e:  # noqa: BLE001 - bad JSON / timeout: next model
                last = "%s: %s" % (model, scrub(e))
                break
        log("groq %s failed (%s), trying the next model" % (model, scrub(last)[:160]))
    raise RuntimeError("all Groq models failed: " + scrub(last))


# ------------------------------------------------------------------ engine inventory
def inventory():
    import propinfo
    import setinfo
    hand = sorted(getattr(propinfo, "HAND", []) or [k for k, v in propinfo.PROPS.items() if v.get("hand")])
    placed = sorted(k for k in propinfo.PROPS if k not in hand)
    models = []
    for p in sorted(glob.glob(os.path.join(MODELS, "*", "model.json"))):
        try:
            m = json.load(open(p))
            if os.path.exists(os.path.join(os.path.dirname(p), "model.npz")):
                models.append("%s=%s" % (m.get("id"), str(m.get("name"))[:28]))
        except Exception:  # noqa: BLE001
            pass
    stages = {n: list(v.get("stage", ())) for n, v in setinfo.SETS.items()}
    libm = []
    if LIB is not None:
        try:
            have = {m.split("=")[0] for m in models}
            libm = [l for l in LIB.inventory_lines() if l.split("=")[0] not in have]
        except Exception as e:  # noqa: BLE001
            log("library inventory failed: %s" % scrub(e))
    return dict(sets=stages, hand_items=hand, placed_props=placed, converted_models=models, library_models=libm,
                built_in="actors (blocky people), turkeys, pigeons, bugs, a school bus (school_front), bikes, "
                         "background extras, sparkle/vanish effects, signs")


SYSTEM = """You are the SETS agent of a Roblox-style story Short engine. You get a staged story (plan beats) and the
engine's inventory. Decide if any line names a physical OBJECT, SET PIECE or VEHICLE that the engine cannot show with
its inventory (sets, placed_props, hand_items, built_in). converted_models and library_models ("id=name [tags]") are
ready-made models from earlier stories: they only show up if you list them, so when one fits a needed object, list it
like any other item and add "model_id": <that id> (no store search then). Prefer them over new searches. People, faces, poses and actions are NOT
your job. Only ask for things a free Roblox Creator Store model could be: a snowman, a UFO, a rocket, a tree, a
statue, a car, a balloon, a trophy, a giant cake... Never ask for something already in the inventory or a near
synonym of it (a "swing" is the swing_set, "slides" is slide, "benches" exist in the park set, "presents" exist at
the north_pole). Ignore similes and verbs: "float up like a balloon" needs no balloon, "rockets into the air" needs
no rocket, "freezes like a statue" needs no statue. Only things that are physically THERE in the scene. Never
weapons. At most 3 items; zero is common and fine.

For each item give where it appears and, if the line says it moves, simple animations. Coordinates are studs:
x left/right, y depth (camera is at +y looking toward -y; put objects a bit BEHIND or beside the actors, y between
-4 and 2), keep |x| <= 8 and at least 4 studs from every actor position in that beat. yaw 0 faces the camera.
"at" is a word cue "wN" or "wN+0.4" (N = 0-based word index in THAT beat's text). Animation types:
 move {"to":[x,y],"at","dur"} | hop {"at","height"} | spin {"at","dur","turns"} | bob {"at","dur","height"}
 drop {"at","height"} (falls from the sky, lands at "at") | rise {"at","dur","height"} (floats up)
 grow {"at","dur","to": scale factor} | shake {"at","dur"}
"show"/"hide" (word cues) make it appear / disappear inside the beat.

Answer ONLY JSON:
{"needed": [{"name": "snowman", "query": "snowman", "model_id": null, "why": "beat 2 line names a snowman",
  "height": 6, "uses": [{"beat": 2, "pos": [5, -2], "yaw": -20, "show": null, "hide": null,
  "anim": [{"type": "hop", "at": "w4", "height": 2}]}]}]}
"query" = 1-3 plain words to search the Roblox Creator Store. "model_id" = a converted_models/library_models id, or null. "height" = real height in studs (a person is 5).
If nothing is missing: {"needed": []}"""


def decide(plan, inv):
    beats = [{"beat": i, "text": b.get("text", ""), "set": b.get("set"),
              "actors": {k: v[:2] for k, v in (b.get("place") or {}).items()},
              "props": [p.get("prop") or p.get("name") or p.get("model") for p in b.get("props", [])]}
             for i, b in enumerate(plan.get("beats", []))]
    user = "INVENTORY:\n" + json.dumps(inv, separators=(",", ":")) + "\n\nSTORY BEATS:\n" + json.dumps(beats, separators=(",", ":"))
    out, model = groq_json(SYSTEM, user)
    need = out.get("needed") or []
    return [n for n in need if isinstance(n, dict) and n.get("query") and n.get("uses")][:MAX_ITEMS], model


# ------------------------------------------------------------------ Creator Store search
def search_ids(query, limit=30):
    """-> list of asset ids. Open Cloud first; the public toolbox search if the key lacks the scope."""
    body = {"searchCategoryType": "Model", "query": query, "maxPageSize": min(limit, 100)}
    try:
        r = json.loads(http(OC_SEARCH, body, roblox_headers(), method="POST"))
        ids = []
        for it in r.get("creatorStoreAssets") or r.get("assets") or r.get("data") or []:
            a = it.get("asset", it) if isinstance(it, dict) else {}
            aid = a.get("id") or a.get("assetId")
            if aid:
                ids.append(int(aid))
        log("Open Cloud search %r: %d results" % (query, len(ids)))
        if ids:
            return ids, "opencloud"
    except HttpError as e:
        gap = "creator-store-product:read" if e.status in (401, 403) else None
        if gap and not any(g["scope"] == gap for g in GAPS):
            GAPS.append({"scope": gap, "api": "POST " + OC_SEARCH, "status": e.status, "said": e.body[:120]})
        log("Open Cloud search refused (HTTP %s%s); using the public toolbox search" %
            (e.status, ", key lacks creator-store-product:read" if gap else ""))
    except Exception as e:  # noqa: BLE001
        log("Open Cloud search failed (%s); using the public toolbox search" % scrub(e))
    ids = []
    for cat in (10, 40):   # Models, then MeshParts
        try:
            r = json.loads(http(PUB_SEARCH % (cat, urllib.request.quote(query), limit)))
            ids += [int(d["id"]) for d in r.get("data", []) if d.get("id")]
        except Exception as e:  # noqa: BLE001
            log("public search %s failed: %s" % (cat, scrub(e)))
    return ids, "public"


def details(ids):
    out = {}
    for i in range(0, len(ids), 30):
        chunk = ids[i:i + 30]
        try:
            r = json.loads(http(PUB_DETAILS % ",".join(map(str, chunk))))
        except Exception as e:  # noqa: BLE001
            log("details failed: %s" % scrub(e))
            continue
        for d in r.get("data", []):
            a = d.get("asset") or {}
            if a.get("id"):
                out[int(a["id"])] = d
    return out


def score(d):
    """None = not usable (not free / not a model / scripted heavy); higher is better."""
    a, v, fp = d.get("asset") or {}, d.get("voting") or {}, d.get("fiatProduct") or {}
    if a.get("typeId") not in MODEL_TYPES:
        return None
    if fp and not fp.get("isFree", False):
        return None
    if a.get("visibilityStatus") not in (None, 1) or a.get("isAssetHashApproved") is False:
        return None
    tech = a.get("modelTechnicalDetails") or {}
    tris = (tech.get("objectMeshSummary") or {}).get("triangles") or 0
    ic = tech.get("instanceCounts") or {}
    if tris and (tris < 12 or tris > 60000):
        return None
    up, n = v.get("upVotePercent", 0) or 0, v.get("voteCount", 0) or 0
    if n >= 5 and up < 60:
        return None
    s = (up / 100.0) * math.log10(n + 1) * 2.0
    s += 1.5 if a.get("isEndorsed") else 0.0
    s += 0.5 if (d.get("creator") or {}).get("isVerifiedCreator") else 0.0
    s -= 1.0 if a.get("hasScripts") or ic.get("script") else 0.0
    s -= 0.5 if ic.get("audio") or ic.get("tool") else 0.0
    s -= 0.4 if tris > 20000 else 0.0
    s -= 0.6 if n < 3 else 0.0                     # nobody has rated it yet
    return round(s, 3)


BAD_WORDS = re.compile(r"\b(gun|launcher|sword|weapon|rifle|pistol|bomb|tool|gear|admin|script|kit|morph|"
                       r"giver|spawner|simulator|obby|tycoon|map|game|uncopylocked|ugc)\b", re.I)


def rank(query, limit=30):
    ids, src = search_ids(query, limit)
    det = details(ids[:60])
    ranked = []
    for pos, aid in enumerate(ids):
        d = det.get(aid)
        if not d:
            continue
        s = score(d)
        if s is None:
            continue
        s -= pos * 0.02                      # keep a little of the store's own relevance order
        a = d["asset"]
        nm = str(a.get("name") or "")
        if BAD_WORDS.search(nm) and not BAD_WORDS.search(query):
            continue
        qw = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2]
        if qw and not any(w.rstrip("s") in nm.lower() for w in qw):
            s -= 0.8                         # name doesn't even mention what we asked for
        ranked.append(dict(id=aid, name=a.get("name"), type=MODEL_TYPES[a["typeId"]], score=round(s, 3),
                           votes=(d.get("voting") or {}).get("voteCount", 0),
                           up=(d.get("voting") or {}).get("upVotePercent"),
                           creator=(d.get("creator") or {}).get("name"),
                           triangles=((a.get("modelTechnicalDetails") or {}).get("objectMeshSummary") or {}).get("triangles")))
    ranked.sort(key=lambda r: -r["score"])
    return ranked, src


# ------------------------------------------------------------------ download + convert
def _download(aid):
    """rbx.fetch hook: Open Cloud asset delivery -> CDN file (gzip). The temporary link is never printed."""
    try:
        info = json.loads(http(DELIVERY % int(aid), headers=roblox_headers()))
    except HttpError as e:
        if e.status == 401 and not ROBLOX_KEY:
            if not any(g["scope"] == "no key" for g in GAPS):
                GAPS.append({"scope": "no key", "api": "asset delivery", "status": 401,
                             "said": "ROBLOX_API_KEY is not set (environment or keys.env)"})
        elif e.status in (401, 403) and not any(g["scope"] == "legacy-asset:manage" for g in GAPS):
            GAPS.append({"scope": "legacy-asset:manage", "api": "GET " + DELIVERY.replace("%d", "{id}"),
                         "status": e.status, "said": e.body[:120]})
        raise
    loc = info.get("location") or ((info.get("locations") or [{}])[0] or {}).get("location")
    if not loc:
        raise RuntimeError("asset %s: no download location (%s)" % (aid, scrub(info)[:120]))
    return http(loc, headers={"Accept": "*/*"}, timeout=90, gz=True)


def convert(aid):
    from rbx import fetch as rfetch
    from rbx import model as rmodel
    rfetch._download = _download                     # our Open Cloud downloader (key optional, gzip)
    folder = os.path.join(MODELS, str(aid))
    if os.path.exists(os.path.join(folder, "model.npz")) and os.path.exists(os.path.join(folder, "model.json")):
        return folder, json.load(open(os.path.join(folder, "model.json"))), True
    out, meta = rmodel.convert(aid)
    return out, meta, False


def usable(meta):
    s, sz = meta.get("stats", {}), meta.get("size_studs", [0, 0, 0])
    geo = s.get("parts", 0) + s.get("wedges", 0) + s.get("meshes", 0) + s.get("unions", 0)
    if geo == 0:
        return "no geometry"
    if s.get("meshes", 0) and s.get("mesh_fail", 0) >= max(1, s.get("meshes", 0)):
        return "every mesh failed to download"
    if s.get("unions", 0) > 0.6 * geo and s.get("unions", 0) > 3:
        return "mostly unions (would render as boxes)"
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in sz):
        return "size is not a number %s" % sz                   # NaN bounds (broken mesh): never place it
    if max(sz) > 400 or max(sz) < 0.2:
        return "odd size %s" % [round(v, 1) for v in sz]
    return None


# ------------------------------------------------------------------ exports (GLB + OBJ), pure numpy
def export(folder):
    import numpy as np
    meta = json.load(open(os.path.join(folder, "model.json")))
    d = np.load(os.path.join(folder, "model.npz"))
    prims = []                                       # (verts Nx3 blender-space, uv or None, colors Nx3 or None, tex or None)
    for kind in ("solid", "neon", "glass"):
        if kind + "_v" in d:
            v, f, c = d[kind + "_v"], d[kind + "_f"], d[kind + "_c"]
            prims.append((kind, v[f.ravel()], None, np.repeat(c, 3, axis=0), None))
    for t in meta.get("textured", []):
        i = t["index"]
        v, f, uv = d["t%d_v" % i], d["t%d_f" % i], d["t%d_uv" % i]
        prims.append(("tex%d" % i, v[f.ravel()], uv[f.ravel()], None, t["tex"]))
    _write_obj(folder, prims, np)
    _write_glb(folder, prims, np)
    return ["model.glb", "model.obj", "model.mtl"]


def _write_obj(folder, prims, np):
    lines, mtl, vi, ti = ["# Vic sets_agent export (studs, z up)", "mtllib model.mtl"], [], 1, 1
    for name, v, uv, c, tex in prims:
        lines.append("o %s" % name)
        lines.append("usemtl %s" % name)
        mtl.append("newmtl %s\nKd 1 1 1\n%s" % (name, ("map_Kd %s\n" % tex) if tex else ""))
        if c is not None:
            lines += ["v %.4f %.4f %.4f %.4f %.4f %.4f" % (*p, *col) for p, col in zip(v, c)]
        else:
            lines += ["v %.4f %.4f %.4f" % tuple(p) for p in v]
        if uv is not None:
            lines += ["vt %.5f %.5f" % (u[0], 1.0 - u[1]) for u in uv]
            lines += ["f %d/%d %d/%d %d/%d" % (vi + k, ti + k, vi + k + 1, ti + k + 1, vi + k + 2, ti + k + 2)
                      for k in range(0, len(v), 3)]
            ti += len(uv)
        else:
            lines += ["f %d %d %d" % (vi + k, vi + k + 1, vi + k + 2) for k in range(0, len(v), 3)]
        vi += len(v)
    open(os.path.join(folder, "model.obj"), "w").write("\n".join(lines) + "\n")
    open(os.path.join(folder, "model.mtl"), "w").write("\n".join(mtl))


def _write_glb(folder, prims, np):
    """glTF 2.0 binary, y up, 1 unit = 1 stud. Vertex colours as COLOR_0, textures embedded."""
    binv, views, accs, meshes_p, mats, imgs, texs = bytearray(), [], [], [], [], [], []

    def add_view(data, target=None):
        while len(binv) % 4:
            binv.append(0)
        views.append(dict(buffer=0, byteOffset=len(binv), byteLength=len(data), **({"target": target} if target else {})))
        binv.extend(data)
        return len(views) - 1

    def add_acc(arr, typ, minmax=False):
        arr = np.ascontiguousarray(arr, dtype=np.float32)
        a = dict(bufferView=add_view(arr.tobytes(), 34962), componentType=5126, count=int(arr.shape[0]), type=typ)
        if minmax:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    for name, v, uv, c, tex in prims:
        if len(v) == 0:
            continue
        p = np.stack([v[:, 0], v[:, 2], -v[:, 1]], axis=1)          # z-up studs -> glTF y-up
        tri = p.reshape(-1, 3, 3)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        attrs = {"POSITION": add_acc(p, "VEC3", True), "NORMAL": add_acc(np.repeat(n, 3, axis=0), "VEC3")}
        mat = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0,
                                                      "roughnessFactor": 0.7}, "doubleSided": True}
        if c is not None:
            lin = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
            attrs["COLOR_0"] = add_acc(lin, "VEC3")
            if name == "neon":
                mat["emissiveFactor"] = [1, 1, 1]
            if name == "glass":
                mat["alphaMode"] = "BLEND"
                mat["pbrMetallicRoughness"]["baseColorFactor"] = [1, 1, 1, 0.35]
        if uv is not None and tex:
            attrs["TEXCOORD_0"] = add_acc(uv, "VEC2")
            png = open(os.path.join(folder, tex), "rb").read()
            imgs.append(dict(bufferView=add_view(png), mimeType="image/png"))
            texs.append(dict(source=len(imgs) - 1))
            mat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(texs) - 1}
            mat["alphaMode"] = "MASK"
        mats.append(mat)
        meshes_p.append(dict(attributes=attrs, material=len(mats) - 1, mode=4))
    gl = dict(asset={"version": "2.0", "generator": "vic sets_agent"}, scene=0, scenes=[{"nodes": [0]}],
              nodes=[{"mesh": 0, "name": os.path.basename(folder)}], meshes=[{"primitives": meshes_p}],
              materials=mats, accessors=accs, bufferViews=views, buffers=[{"byteLength": len(binv)}])
    if imgs:
        gl["images"], gl["textures"] = imgs, texs
    js = json.dumps(gl, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    while len(binv) % 4:
        binv.append(0)
    total = 12 + 8 + len(js) + 8 + len(binv)
    with open(os.path.join(folder, "model.glb"), "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binv), 0x004E4942) + bytes(binv))


# ------------------------------------------------------------------ placement + animation
def _cue(v, default="w0"):
    m = re.match(r"w(\d+)\s*([+-]\s*[\d.]+)?$", str(v if v is not None else default).strip())
    if not m:
        return 0, 0.0
    return int(m.group(1)), float(m.group(2).replace(" ", "")) if m.group(2) else 0.0


def _fmt(w, off):
    return "w%d" % w if abs(off) < 1e-3 else "w%d%+.2f" % (w, off)


def _clamp_word(cue, nwords):
    w, off = _cue(cue)
    return min(w, max(0, nwords - 1)), off


def place_pos(beat, pos, height, width):
    """Nearest spot to the asked one that is inside the set's stage and clear of every actor in the beat
    (big things may go further back, behind the actors)."""
    import setinfo
    st = (setinfo.SETS.get(beat.get("set", "baseplate"), {}) or {}).get("stage") or (-20, -20, 20, 20)
    x0 = max(max(st[0], -8.0), min(min(st[2], 8.0), float(pos[0])))
    y0 = max(max(st[1], -4.0), min(min(st[3], 3.0), float(pos[1]) if len(pos) > 1 else -2.0))
    actors = _actor_spots(beat)
    clear = 2.0 + width / 2
    if all(math.hypot(ax - x0, ay - y0) >= clear for ax, ay in actors):
        return round(x0, 2), round(y0, 2)
    best = None
    ylo = max(st[1], -4.0 - width)
    for xi in range(int(max(st[0], -10)), int(min(st[2], 10)) + 1):
        for yi in range(int(math.ceil(ylo)), int(min(st[3], 3.0)) + 1):
            if all(math.hypot(ax - xi, ay - yi) >= clear for ax, ay in actors):
                d = math.hypot(xi - x0, (yi - y0) * 0.7)
                if best is None or d < best[0]:
                    best = (d, xi, yi)
    if best is None:
        return round(x0, 2), round(max(st[1], ylo), 2)
    return float(best[1]), float(best[2])


def compile_anim(start, anims, nwords):
    """start = [x, y, yaw, z, pitch, scale] -> path keys [[cue, x, y, yaw, z, pitch, scale], ...] (word cues)."""
    st = list(start)
    keys = [["w0", *st]]
    evs = []
    for a in anims or []:
        if isinstance(a, dict) and a.get("type"):
            evs.append((_clamp_word(a.get("at"), nwords), a))
    evs.sort(key=lambda e: (e[0][0], e[0][1]))

    def k(w, off, s):
        keys.append([_fmt(w, off), *[round(float(v), 3) for v in s]])

    busy = {}                                   # word cue -> offset when the last animation on it ends
    for (w, off), a in evs:
        t = a["type"]
        dur = max(0.15, min(4.0, float(a.get("dur", 0.8) or 0.8)))
        off = max(off, busy.get(w, -9.0))        # two animations on one cue play one after the other
        busy[w] = off + {"hop": 0.45, "drop": 0.2}.get(t, dur)
        for w2 in list(busy):                    # an animation still running blocks the next cues a little too
            if w2 < w:
                busy[w] = max(busy[w], busy[w2] - 0.3 * (w - w2))
        k(w, off, st)                                                   # hold until the cue
        if t == "move" and a.get("to"):
            st[0], st[1] = float(a["to"][0]), float(a["to"][1])
            k(w, off + dur, st)
        elif t == "hop":
            h = float(a.get("height", 2.0) or 2.0)
            up = list(st); up[3] = st[3] + h
            k(w, off + 0.22, up); k(w, off + 0.45, st)
        elif t == "spin":
            st[2] += 360.0 * float(a.get("turns", 1) or 1)
            k(w, off + dur, st)
        elif t == "bob":
            h = float(a.get("height", 0.5) or 0.5)
            n = max(1, int(dur / 0.5))
            for j in range(n):
                up = list(st); up[3] = st[3] + h
                k(w, off + j * dur / n + dur / n / 2, up); k(w, off + (j + 1) * dur / n, st)
        elif t == "drop":
            h = float(a.get("height", 10.0) or 10.0)
            hi = list(st); hi[3] = st[3] + h
            keys.pop()                                                  # no ground hold: it comes from the sky
            if len(keys) == 1:
                keys[0] = ["w0", *[round(float(v), 3) for v in hi]]
            else:
                k(w, off - 0.62, st)
            k(w, off - 0.6, hi)
            k(w, off, st)                                               # impact on the cue, small squash
            sq = list(st); sq[5] = st[5] * 0.85
            k(w, off + 0.08, sq); k(w, off + 0.2, st)
        elif t == "rise":
            st[3] += float(a.get("height", 6.0) or 6.0)
            k(w, off + dur, st)
        elif t == "grow":
            st[5] = st[5] * max(0.1, min(6.0, float(a.get("to", 2.0) or 2.0)))
            k(w, off + dur, st)
        elif t == "shake":
            n = max(2, int(dur / 0.08))
            for j in range(n):
                sh = list(st); sh[2] = st[2] + (8 if j % 2 == 0 else -8)
                k(w, off + (j + 1) * dur / (n + 1), sh)
            k(w, off + dur, st)
    keys.sort(key=lambda kp: _cue(kp[0]))
    out = []
    for kp in keys:                              # one key per cue time (the later one wins)
        if out and out[-1][0] == kp[0]:
            out[-1] = kp
        else:
            out.append(kp)
    return out if len(out) > 1 else None


def place(plan, item, aid, meta):
    sz = meta["size_studs"]
    height = max(0.5, min(40.0, float(item.get("height") or 5.0)))
    scale = height / max(sz[2], 1e-3)
    if max(sz[0], sz[1]) * scale > 14.0:                                 # keep the footprint inside a shot
        scale = 14.0 / max(sz[0], sz[1])
    scale = round(max(0.02, min(25.0, scale)), 4)
    width = max(sz[0], sz[1]) * scale
    placed = []
    for u in item.get("uses") or []:
        try:
            bi = int(u.get("beat"))
        except (TypeError, ValueError):
            continue
        if not 0 <= bi < len(plan["beats"]):
            continue
        b = plan["beats"][bi]
        nwords = max(1, len(b.get("text", "").split()))
        x, y = place_pos(b, u.get("pos") or [4, -2], height, width)
        yaw = max(-180.0, min(180.0, float(u.get("yaw", 0) or 0)))
        pr = {"model": int(aid), "name": str(item.get("name") or meta.get("name") or aid)[:32], "pos": [x, y, 0],
              "yaw": yaw, "scale": scale, "sets_agent": True, "footprint": round(width, 2)}
        for kk in ("show", "hide"):
            if u.get(kk) is not None:
                pr[kk] = _fmt(*_clamp_word(u[kk], nwords))
        path = compile_anim([x, y, yaw, 0.0, 0.0, scale], u.get("anim"), nwords)
        an = [a.get("type") for a in (u.get("anim") or []) if isinstance(a, dict) and a.get("type")]
        if an:
            pr["anims"] = an                                             # picture check: "it fell" = a drop
        if path:
            for kp in path:                                              # clamp moves inside the set too
                kp[1], kp[2] = place_pos({"set": b.get("set"), "place": {}}, [kp[1], kp[2]], height, width)
            pr["path"] = path
        b.setdefault("props", []).append(pr)
        placed.append({"beat": bi, "pos": [x, y], "yaw": yaw, "scale": scale, "animated": bool(path),
                       "keys": len(path or [])})
    return placed


def builtin_for(item):
    """A need the engine's own prop library already covers ("birthday cake" -> birthday_cake) -> prop name, else None.
    Built-in props need no Roblox key and no download, so they are used before any search (2026-12-28: every Roblox
    fetch of a cake failed, the cake was skipped and never appeared on screen)."""
    import propinfo
    for nm in (item.get("name"), item.get("query")):
        if not nm:
            continue
        p = propinfo.canon(nm, hand=False)
        if not propinfo.is_placeholder(p):
            return p
    return None


def place_builtin(plan, item, prop):
    """Place a built-in library prop for every use of a need (same placement + animation rules as models)."""
    import propinfo
    sz = propinfo.size(prop)
    height = max(0.5, min(40.0, float(item.get("height") or sz[2])))
    scale = round(propinfo.story_scale(prop, max(0.3, min(4.0, height / max(sz[2], 1e-3)))), 3)   # cake <= 1.8x
    width = max(sz[0], sz[1]) * scale
    if prop in propinfo.STORY_BIG:               # its edge >= propinfo.STORY_CLEAR studs from every actor
        width = max(width, 2 * (propinfo.story_clearance(prop, scale) - 2.0))
    placed = []
    for u in item.get("uses") or []:
        try:
            bi = int(u.get("beat"))
        except (TypeError, ValueError):
            continue
        if not 0 <= bi < len(plan["beats"]):
            continue
        b = plan["beats"][bi]
        nwords = max(1, len(b.get("text", "").split()))
        x, y = place_pos(b, u.get("pos") or [4, -2], height, width)
        yaw = max(-180.0, min(180.0, float(u.get("yaw", 0) or 0)))
        pr = {"prop": prop, "name": str(item.get("name") or prop)[:32], "pos": [x, y, 0], "yaw": yaw, "scale": scale,
              "sets_agent": True, "footprint": round(width, 2)}
        for kk in ("show", "hide"):
            if u.get(kk) is not None:
                pr[kk] = _fmt(*_clamp_word(u[kk], nwords))
        path = compile_anim([x, y, yaw, 0.0, 0.0, scale], u.get("anim"), nwords)
        an = [a.get("type") for a in (u.get("anim") or []) if isinstance(a, dict) and a.get("type")]
        if an:
            pr["anims"] = an
        if path:
            for kp in path:
                kp[1], kp[2] = place_pos({"set": b.get("set"), "place": {}}, [kp[1], kp[2]], height, width)
            pr["path"] = path
        b.setdefault("props", []).append(pr)
        placed.append({"beat": bi, "pos": [x, y], "yaw": yaw, "scale": scale, "animated": bool(path), "builtin": prop})
    return placed


def _actor_spots(beat):
    """Every spot an actor stands on or moves to in the beat."""
    pts = [tuple(v[:2]) for v in (beat.get("place") or {}).values()]
    for d in beat.get("do") or []:
        to = d.get("to")
        if isinstance(to, (list, tuple)) and len(to) >= 2:
            pts.append((float(to[0]), float(to[1])))
    return pts


def fix_blocking(plan, plan_path, clip, report):
    """Our props must never block a face or get hit: build each beat with the engine's own staging + camera check
    (pure python, no Blender), and move any prop of ours it names to the nearest spot that checks clean."""
    sys.path[:0] = [os.path.join(ROOT, "bounce", d) for d in ("tools", "core", "moves", "camera")]
    try:
        import plan_story
        import shot_check
        import setinfo
        P = plan_story.Plan(clip)
    except Exception as e:  # noqa: BLE001
        report["engine_check"] = "skipped: %s" % scrub(e)
        return
    notes = []
    for i, b in enumerate(P.p["beats"]):
        ours = [k for k, pr in enumerate(b.get("props", [])) if pr.get("sets_agent")]
        if not ours:
            continue

        def probs():
            try:
                return shot_check.check(plan_story.build_beat(P, i))
            except Exception as e:  # noqa: BLE001
                return ["ERROR %s" % scrub(e)]
        base = probs()
        for k in ours:
            pr = b["props"][k]
            tag = (pr["name"] + "@(").lower()
            mine = lambda ms: [m for m in ms if tag in m.lower() or m.startswith("ERROR")]
            if not mine(base):
                continue
            st = (setinfo.SETS.get(b.get("set", "baseplate"), {}) or {}).get("stage") or (-20, -20, 20, 20)
            x0, y0 = pr["pos"][0], pr["pos"][1]
            w = max(pr.get("footprint", 0), 2.0)
            spots = _actor_spots(plan["beats"][i])
            cands = []
            for xi in range(int(max(st[0], -12)), int(min(st[2], 12)) + 1, 2):
                for yi in range(int(max(st[1], -10)), int(min(st[3], 2)) + 1, 2):
                    if all(math.hypot(ax - xi, ay - yi) >= 2.0 + w / 2 for ax, ay in spots):
                        cands.append((math.hypot(xi - x0, (yi - y0) * 0.6) - 0.3 * (y0 - yi), xi, yi))
            cands.sort()
            best = (len(mine(base)), len(base), x0, y0)
            orig_path = [list(kp) for kp in pr.get("path") or []]
            for _, xi, yi in cands[:12]:
                dx, dy = xi - x0, yi - y0
                pr["pos"] = [xi, yi, pr["pos"][2]]
                if orig_path:
                    pr["path"] = [[kp[0], kp[1] + dx, kp[2] + dy] + kp[3:] for kp in orig_path]
                ms = probs()
                if (len(mine(ms)), len(ms)) < best[:2]:
                    best = (len(mine(ms)), len(ms), xi, yi)
                if not mine(ms):
                    break
            dx, dy = best[2] - x0, best[3] - y0
            pr["pos"] = [best[2], best[3], pr["pos"][2]]
            if orig_path:
                pr["path"] = [[kp[0], round(kp[1] + dx, 2), round(kp[2] + dy, 2)] + kp[3:] for kp in orig_path]
            src = plan["beats"][i]["props"][k]
            src["pos"] = pr["pos"]
            if orig_path:
                src["path"] = pr["path"]
            msg = "beat %d: %s blocked the camera at (%.0f, %.0f) -> moved to (%.0f, %.0f)%s" % (
                i, pr["name"], x0, y0, best[2], best[3], "" if best[0] == 0 else " (still flagged: check it)")
            notes.append(msg)
            log("  check: " + msg)
            base = probs()
    report["engine_check"] = notes or "clean: no prop of ours blocks or hits anyone"
    if notes:
        json.dump(plan, open(plan_path, "w"), indent=1)


def engine_supports_models():
    p = os.path.join(ROOT, "bounce", "tools", "plan_story.py")
    return os.path.exists(p) and 'pr.get("model")' in open(p, encoding="utf8").read()


# ------------------------------------------------------------------ sets library
def open_lib():
    global LIB
    try:
        import sets_library
        hf = key("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")      # keys.env works too
        if hf and not os.environ.get("HF_TOKEN"):
            os.environ["HF_TOKEN"] = hf
        LIB = sets_library.open_library()
        if LIB is not None:
            LIB.load()
            log("sets library %s: %d model(s)" % (LIB.name, len(LIB.records())))
    except Exception as e:  # noqa: BLE001 - no library never stops a run
        log("sets library unavailable (%s); using the Roblox store only" % scrub(e))
        LIB = None
    return LIB


def library_candidates(item, q):
    """Models we already have (local converted folder or the library) that fit this item, best first."""
    out, seen = [], set()
    mid = item.get("model_id")
    try:
        mid = int(mid) if mid not in (None, "", "null") else None
    except (TypeError, ValueError):
        mid = None
    if mid:
        rec = LIB.get(mid) if LIB is not None else None
        if rec or os.path.exists(os.path.join(MODELS, str(mid), "model.npz")):
            out.append(dict(id=mid, name=(rec or {}).get("asset_name") or (rec or {}).get("name") or str(mid),
                            creator=(rec or {}).get("creator"), votes=(rec or {}).get("votes"), up=(rec or {}).get("up"),
                            type=(rec or {}).get("type"), match=1.0, picked="agent"))
            seen.add(mid)
    if LIB is not None:
        try:
            for rec in LIB.search("%s %s" % (q, item.get("name") or ""), 0.6) + LIB.search(q, 0.6):
                if rec["asset_id"] not in seen:
                    seen.add(rec["asset_id"])
                    out.append(dict(id=rec["asset_id"], name=rec.get("asset_name") or rec.get("name"),
                                    creator=rec.get("creator"), votes=rec.get("votes"), up=rec.get("up"),
                                    type=rec.get("type"), match=rec["match"], picked="keyword"))
        except Exception as e:  # noqa: BLE001
            log("library search failed: %s" % scrub(e))
    return out


def from_library(aid):
    """-> (folder, meta) from the local folder or the library download, or None."""
    folder = os.path.join(MODELS, str(aid))
    if not os.path.exists(os.path.join(folder, "model.npz")) and LIB is not None:
        folder = LIB.download(aid, MODELS) or folder
    if os.path.exists(os.path.join(folder, "model.npz")) and os.path.exists(os.path.join(folder, "model.json")):
        return folder, json.load(open(os.path.join(folder, "model.json")))
    return None


def story_name(plan, clip):
    s = os.environ.get("SETS_STORY") or plan.get("title")
    if not s:
        st = os.path.join(clip, "script.txt")
        s = open(st, encoding="utf8").read().strip().splitlines()[0] if os.path.exists(st) else ""
    if not s and plan.get("beats"):
        s = plan["beats"][0].get("text", "")
    return re.sub(r"\s+", " ", str(s)).strip()[:100] or os.path.basename(clip)


def remember(item, q, cand, folder, meta, placed, story):
    if LIB is None:
        return
    try:
        import sets_library
        rec = sets_library.record_from_meta(cand["id"], meta, {
            "tags": [item.get("name"), q], "queries": [q], "height_used": item.get("height"),
            "scale_used": placed[0]["scale"] if placed else None, "story": story})
        LIB.add_model(folder, rec)
        LIB.add_use({"asset_id": int(cand["id"]), "story": story, "name": item.get("name"), "query": q,
                     "placements": placed, "anims": [a.get("type") for u in item.get("uses") or []
                                                     for a in (u.get("anim") or []) if isinstance(a, dict)]})
    except Exception as e:  # noqa: BLE001
        log("library: could not queue %s (%s)" % (cand.get("id"), scrub(e)))


# ------------------------------------------------------------------ main
def _plan_mood(plan):
    try:
        import story_format
        return story_format.FORMATS.get(plan.get("format") or "", {}).get("mood", "day")
    except Exception:  # noqa: BLE001
        return "day"


def run(plan_path, out_path=None, dry=False, need=None):
    T0 = time.time()
    clip = os.path.dirname(os.path.abspath(plan_path))
    plan = json.load(open(plan_path))
    report = dict(plan=os.path.relpath(os.path.abspath(plan_path), ROOT), started=time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                  needed=[], fetched=[], skipped=[], scope_gaps=GAPS, log=LOG, timings={})
    story = story_name(plan, clip)
    if not dry:
        open_lib()
    if not engine_supports_models():
        log("this engine's plan_story.py has no {\"model\": id} props yet; plan passes through unchanged")
        report["passthrough"] = "engine lacks model props"
        need = []
    elif need is None:
        try:
            t = time.time()
            need, model = decide(plan, inventory())
            report["agent_model"] = model
            report["timings"]["decide_s"] = round(time.time() - t, 1)
        except Exception as e:  # noqa: BLE001
            log("sets agent could not decide (%s); plan passes through unchanged" % scrub(e))
            report["passthrough"] = "agent failed"
            need = []
    report["needed"] = need
    changed = False
    # 2026-12-29 (Vic: "the sets maker is slacking off"): every beat gets a fully dressed set (several props behind
    # and beside the cast), mood lighting (dark + fog for spooky stories) and animated elements on the narrated words
    # (doors creak open, chairs rock, things hop/fly/fall, lights flicker). Then the set gate runs; see set_dresser.py.
    try:
        import set_dresser
        mood = plan.get("dressed") or plan.get("mood") or _plan_mood(plan)
        dressed = [] if dry else set_dresser.dress_plan(plan, mood=mood)
        if dressed:
            changed = True
            for line in dressed:
                log("dressed " + line)
        gate = set_dresser.dress_problems(plan)
        report["dressing"] = {"mood": mood, "added": dressed, "gate": ["beat %d %s" % g for g in gate]}
        log("set gate: " + ("passed (%d beats, mood %s)" % (len(plan.get("beats", [])), mood) if not gate else
                            "%d problem(s): %s" % (len(gate), "; ".join("beat %d %s" % g for g in gate[:4]))))
    except Exception as e:  # noqa: BLE001
        log("set dresser failed: %s" % scrub(e))
        report["dressing"] = {"error": scrub(e)}
    if not need:
        log("nothing new to fetch")
    for item in need:
        t = time.time()
        q = str(item.get("query") or item.get("name"))[:60]
        got = None
        bi_prop = builtin_for(item)                                             # 0) the engine's own prop library
        if bi_prop:
            placed = [] if dry else place_builtin(plan, item, bi_prop)
            changed = changed or bool(placed)
            report["fetched"].append(dict(name=item.get("name"), query=q, search="built-in", builtin=bi_prop,
                                          placed=placed))
            log("%r: built-in prop %s (no download) -> %s" % (q, bi_prop, ", ".join("beat %d" % p["beat"] for p in placed)))
            continue
        for cand in ([] if dry else library_candidates(item, q))[:MAX_TRIES]:   # 1) what we already have
            t1 = time.time()
            try:
                hit = from_library(cand["id"])
                if not hit:
                    continue
                folder, meta = hit
                bad = usable(meta)
                if bad:
                    log("  library %s rejected: %s" % (cand["id"], bad))
                    continue
                if not os.path.exists(os.path.join(folder, "model.glb")):
                    export(folder)
                files = sorted(f for f in os.listdir(folder) if f.startswith(("model.", "tex_")))
                got = (cand, folder, meta, [f for f in files if f not in ("model.npz", "model.json")], True,
                       round(time.time() - t1, 1))
                src = "library (%s match %.2f)" % (cand["picked"], cand["match"])
                log("%r: reusing library model %s %r (%s)" % (q, cand["id"], cand["name"], src))
                break
            except Exception as e:  # noqa: BLE001
                log("  library %s failed: %s" % (cand["id"], scrub(e)))
        if got:
            ranked = []
        else:                                                                   # 2) the Roblox Creator Store
            ranked, src = rank(q)
        report["timings"]["search_%s_s" % re.sub(r"\W+", "_", q)] = round(time.time() - t, 1)
        if not got:
            log("%r: %d free usable candidates via %s search%s" % (q, len(ranked), src,
                (" (best: %s %s, %s votes)" % (ranked[0]["id"], ranked[0]["name"], ranked[0]["votes"])) if ranked else ""))
        if dry:
            report["fetched"].append(dict(name=item.get("name"), query=q, candidates=ranked[:5], search=src))
            continue
        for cand in ([] if got else ranked[:MAX_TRIES]):
            t1 = time.time()
            try:
                folder, meta, cached = convert(cand["id"])
                bad = usable(meta)
                if bad:
                    log("  %s %r rejected: %s" % (cand["id"], cand["name"], bad))
                    continue
                files = export(folder)
                meta["source"] = {k: cand[k] for k in ("name", "creator", "votes", "up", "type")}
                meta["source"]["store"] = "https://create.roblox.com/store/asset/%d" % cand["id"]
                json.dump(meta, open(os.path.join(folder, "model.json"), "w"), indent=1)
                got = (cand, folder, meta, files, cached, round(time.time() - t1, 1))
                break
            except Exception as e:  # noqa: BLE001
                log("  %s %r failed: %s" % (cand["id"], cand["name"], scrub(e)))
        if not got:
            report["skipped"].append(dict(name=item.get("name"), query=q, reason="no candidate converted" if ranked
                                          else "no free usable result"))
            continue
        cand, folder, meta, files, cached, secs = got
        placed = place(plan, item, cand["id"], meta)
        changed = changed or bool(placed)
        if placed:
            remember(item, q, cand, folder, meta, placed, story)
        s = meta["stats"]
        report["fetched"].append(dict(
            name=item.get("name"), query=q, search=src, asset_id=cand["id"], asset_name=cand["name"], creator=cand["creator"],
            votes=cand["votes"], up=cand["up"], cached=cached, convert_s=secs,
            folder=os.path.relpath(folder, ROOT), files=["model.npz", "model.json"] + files +
            sorted({t["tex"] for t in meta.get("textured", [])}), size_studs=[round(v, 2) for v in meta["size_studs"]],
            stats=s, textured=len(meta.get("textured", [])), placed=placed))
        log("  using %s %r: %d parts, %d meshes, %d textured, %.1fs -> %s" % (
            cand["id"], cand["name"], s.get("parts", 0) + s.get("wedges", 0), s.get("meshes", 0),
            len(meta.get("textured", [])), secs, ", ".join("beat %d" % p["beat"] for p in placed)))
    target = out_path or plan_path
    if changed and not dry:
        if target == plan_path:
            shutil.copy(plan_path, os.path.join(clip, "plan.before_sets.json"))
        json.dump(plan, open(target, "w"), indent=1)
        if target == plan_path:
            t = time.time()
            fix_blocking(plan, plan_path, clip, report)
            for f in report["fetched"]:                  # report where things ended up after the check
                for pl in f.get("placed", []):
                    for pr in plan["beats"][pl["beat"]].get("props", []):
                        if f.get("asset_id") and pr.get("model") == f["asset_id"] and pr.get("sets_agent"):
                            pl["pos"] = pr["pos"][:2]
            report["timings"]["engine_check_s"] = round(time.time() - t, 1)
        log("plan written: %s" % os.path.relpath(os.path.abspath(target), ROOT))
    elif out_path and not dry:
        json.dump(plan, open(out_path, "w"), indent=1)
    report["changed"] = bool(changed and not dry)
    if LIB is not None and not dry:
        t = time.time()
        st = LIB.flush("sets agent: " + story[:60])
        report["library"] = {"store": LIB.name, "models": len(LIB.records()), "save": st}
        report["timings"]["library_save_s"] = round(time.time() - t, 1)
        log("sets library: " + st)
    report["timings"]["total_s"] = round(time.time() - T0, 1)
    if GAPS:
        log("API scope gaps: " + ", ".join(sorted({g["scope"] for g in GAPS})))
    json.dump(report, open(os.path.join(clip, "sets_report.json"), "w"), indent=1)
    log("done in %.1fs (report: %s)" % (time.time() - T0, os.path.relpath(os.path.join(clip, "sets_report.json"), ROOT)))
    return report


def fetch_only(plan_path):
    """Render box: make sure every {"model": id} prop in the plan is downloaded + converted (no AI, no edits)."""
    T0 = time.time()
    plan = json.load(open(plan_path))
    ids = sorted({int(p["model"]) for b in plan.get("beats", []) for p in b.get("props", []) if p.get("model")})
    bad = []
    if ids:
        open_lib()
    if LIB is not None and len(ids) > 1:            # several props: download them from the library side by side
        from concurrent.futures import ThreadPoolExecutor

        def prefetch(aid):
            try:
                if not os.path.exists(os.path.join(MODELS, str(aid), "model.npz")) and LIB.get(aid):
                    LIB.download(aid, MODELS)
            except Exception as e:  # noqa: BLE001 - the loop below retries / falls back to the store
                log("model %d: library prefetch failed (%s)" % (aid, scrub(e)))

        with ThreadPoolExecutor(min(4, len(ids))) as ex:
            list(ex.map(prefetch, ids))
    for aid in ids:
        try:
            hit = from_library(aid)
            if hit:
                folder, meta = hit
                if not os.path.exists(os.path.join(folder, "model.glb")):
                    export(folder)
                log("model %d ready (library)" % aid)
                continue
            folder, meta, cached = convert(aid)
            if not os.path.exists(os.path.join(folder, "model.glb")):
                export(folder)
            log("model %d ready (%s)" % (aid, "cached" if cached else "downloaded + converted"))
            if LIB is not None and not LIB.get(aid):
                import sets_library
                LIB.add_model(folder, sets_library.record_from_meta(aid, meta, {"story": story_name(plan, os.path.dirname(os.path.abspath(plan_path)))}))
        except Exception as e:  # noqa: BLE001
            bad.append(aid)
            log("model %d FAILED: %s" % (aid, scrub(e)))
    if bad:                                          # never break the render: drop props we could not get
        for b in plan["beats"]:
            b["props"] = [p for p in b.get("props", []) if not (p.get("model") and int(p["model"]) in bad)]
        json.dump(plan, open(plan_path, "w"), indent=1)
        log("removed props for models %s from the plan" % bad)
    if LIB is not None:
        log("sets library: " + LIB.flush("sets agent fetch-only"))
    log("fetch-only done in %.1fs" % (time.time() - T0))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("target", help="clip folder (with plan.json) or a plan .json file")
    ap.add_argument("--out", help="write the new plan here instead of editing it in place")
    ap.add_argument("--dry-run", action="store_true", help="decide + search only; download and change nothing")
    ap.add_argument("--need", help="JSON list of items (skips the AI), same shape as the agent's 'needed'")
    ap.add_argument("--fetch-only", action="store_true",
                    help="render box: only download + convert the models the plan already names")
    a = ap.parse_args()
    p = a.target if a.target.endswith(".json") else os.path.join(a.target, "plan.json")
    if not os.path.exists(p):
        sys.exit("no plan at %s" % p)
    if a.fetch_only:
        fetch_only(p)
        return
    need = None
    if a.need:                                       # '[...]' or '@file.json' (the shot plan's sets_need.json)
        need = json.load(open(a.need[1:])) if a.need.startswith("@") else json.loads(a.need)
    run(p, a.out, a.dry_run, need)


if __name__ == "__main__":
    main()
