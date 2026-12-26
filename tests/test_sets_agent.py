"""Offline tests for sets_agent.py (no network, no keys, no Blender): animation keys, placement, ranking filters,
GLB/OBJ export, and a {"model": id} prop going through plan_story + shot_check."""
import json, os, shutil, struct, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np
import sets_agent as A

# animation keys: sorted by cue, one per time, two animations on one cue play one after the other
keys = A.compile_anim([4, -2, 0, 0, 0, 1.0], [{"type": "move", "to": [6, -3], "at": "w6", "dur": 1},
                                            {"type": "hop", "at": "w6", "height": 2}], 10)
cues = [A._cue(k[0]) for k in keys]
assert cues == sorted(cues) and len(set(k[0] for k in keys)) == len(keys), keys
assert keys[0][0] == "w0" and keys[-1][1:3] == [6.0, -3.0], keys
drop = A.compile_anim([0, -2, 0, 0, 0, 1.0], [{"type": "drop", "at": "w4", "height": 10}], 8)
assert drop[0][4] == 10.0 and any(k[0] == "w4" and k[4] == 0.0 for k in drop), drop
assert A.compile_anim([0, 0, 0, 0, 0, 1], [], 5) is None

# placement: inside the stage and clear of where actors stand and run to
beat = {"set": "school_front", "place": {"mia": [-5, 1, 30], "teacher": [5, 1, -30]},
        "do": [{"who": "mia", "do": "run", "to": [0, -2], "at": "w0"}]}
x, y = A.place_pos(beat, [0, -2], 4, 4)
assert all(((ax - x) ** 2 + (ay - y) ** 2) ** 0.5 >= 4 for ax, ay in [(-5, 1), (5, 1), (0, -2)]), (x, y)

# ranking: paid, weapons-only and badly rated assets are dropped
free = {"asset": {"typeId": 10, "name": "snowman"}, "voting": {"upVotePercent": 95, "voteCount": 100},
        "fiatProduct": {"isFree": True}}
assert A.score(free) > 0
assert A.score(dict(free, fiatProduct={"isFree": False})) is None
assert A.score(dict(free, voting={"upVotePercent": 30, "voteCount": 50})) is None
assert A.score(dict(free, asset={"typeId": 13, "name": "decal"})) is None
assert A.BAD_WORDS.search("Rocket Launcher") and not A.BAD_WORDS.search("Snowman")

# export + plan_story: a tiny fake converted model
mid = "990000000001"
folder = os.path.join(A.MODELS, mid)
clip = tempfile.mkdtemp(prefix="sets_t_", dir=os.path.join(ROOT, "bounce", "clips")) if os.path.isdir(
    os.path.join(ROOT, "bounce", "clips")) else tempfile.mkdtemp()
try:
    os.makedirs(folder, exist_ok=True)
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (0, 2)], dtype=np.float32)
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                  [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], dtype=np.int32)
    np.savez_compressed(os.path.join(folder, "model.npz"), solid_v=v, solid_f=f,
                        solid_c=np.tile(np.array([[1, 0.5, 0]], dtype=np.float32), (12, 1)))
    json.dump({"id": int(mid), "name": "Box", "size_studs": [2, 2, 2], "textured": [], "stats": {"parts": 1}},
              open(os.path.join(folder, "model.json"), "w"))
    A.export(folder)
    glb = open(os.path.join(folder, "model.glb"), "rb").read()
    magic, ver, total = struct.unpack_from("<III", glb)
    assert magic == 0x46546C67 and ver == 2 and total == len(glb)
    jl = struct.unpack_from("<I", glb, 12)[0]
    gl = json.loads(glb[20:20 + jl])
    assert gl["accessors"][0]["count"] == 36 and "COLOR_0" in gl["meshes"][0]["primitives"][0]["attributes"]
    assert open(os.path.join(folder, "model.obj")).read().count("\nf ") == 12

    plan = {"cast": {"leo": "red"}, "beats": [{"text": "In this town, a big orange box hops.", "set": "playground",
            "place": {"leo": [-4, 0.5, 30]}, "do": [{"who": "leo", "do": "run", "to": [-1, 0.5], "at": "w0"}],
            "props": [{"model": int(mid), "name": "box", "pos": [5, -2, 0], "scale": 1.5,
                       "path": A.compile_anim([5, -2, 0, 0, 0, 1.5], [{"type": "hop", "at": "w6"}], 8)}]}]}
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    sys.path[:0] = [os.path.join(ROOT, "bounce", d) for d in ("tools", "core", "moves", "camera")]
    import plan_story, shot_check
    P = plan_story.Plan(clip)
    S = plan_story.build_beat(P, 0)
    mp = [p for p in S.props if p.get("kind") == "model"]
    assert mp and mp[0]["id"] == mid and mp[0]["size"] == (3.0, 3.0, 3.0) and len(mp[0]["path"]) >= 3, mp
    shot_check.check(S)
finally:
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(clip, ignore_errors=True)
print("ALL PASSED")
