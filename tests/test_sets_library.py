"""Offline tests for sets_library.py + the sets agent reusing it (local folder store, no network, no keys)."""
import json, multiprocessing as mp, os, shutil, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import numpy as np
import sets_library as L

# matching: plural/near spellings/tags hit, unrelated words don't
rec = {"asset_id": 1, "name": "Snowman", "tags": ["snowman", "winter"], "queries": ["snowman"]}
assert L.match_score("snowmen", rec) >= 0.6 and L.match_score("snowman", rec) == 1.0
assert L.match_score("a big snowman", rec) == 1.0 and L.match_score("rocket", rec) < 0.6
assert L.match_score("flying saucer", {"asset_id": 2, "name": "UFO", "tags": ["ufo", "flying", "saucer"]}) == 1.0


def fake_model(models, mid, name):
    f = os.path.join(models, str(mid)); os.makedirs(f, exist_ok=True)
    v = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (0, 2)], dtype=np.float32)
    fa = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                   [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]], dtype=np.int32)
    np.savez_compressed(os.path.join(f, "model.npz"), solid_v=v, solid_f=fa,
                        solid_c=np.tile(np.array([[1, 0.5, 0]], dtype=np.float32), (12, 1)))
    json.dump({"id": int(mid), "name": name, "size_studs": [2, 2, 2], "textured": [], "stats": {"parts": 1},
               "source": {"name": name, "creator": "tester", "votes": 9, "up": 90, "type": "Model"}},
              open(os.path.join(f, "model.json"), "w"))
    return f


def writer(store, models, mid, name, barrier):
    lib = L.LocalLibrary(store).load()           # both read the same revision ...
    barrier.wait()                               # ... then commit at the same moment
    lib.add_model(os.path.join(models, str(mid)), L.record_from_meta(mid, json.load(open(os.path.join(models, str(mid), "model.json"))), {"story": "race " + name}))
    lib.add_use({"asset_id": mid, "story": "race " + name, "placements": [{"beat": 0}]})
    print(name, lib.flush("race"), flush=True)


tmp = tempfile.mkdtemp(prefix="setslib_t_")
try:
    store, models, models2 = (os.path.join(tmp, d) for d in ("store", "models", "models2"))
    fake_model(models, 990000000011, "Snowman")
    fake_model(models, 990000000012, "Flying Saucer UFO")
    fake_model(models, 990000000013, "Hot Air Balloon")
    lib = L.LocalLibrary(store).load()
    assert lib.records() == [] and lib.head() == "0"
    lib.add_model(os.path.join(models, "990000000011"), L.record_from_meta(990000000011, json.load(open(os.path.join(models, "990000000011", "model.json"))), {"tags": ["snowman"], "story": "seed"}))
    print(lib.flush("seed"))
    # overlap: two runs commit at once from the same revision -> both land, one after a retry
    bar = mp.Barrier(2)
    ps = [mp.Process(target=writer, args=(store, models, mid, n, bar)) for mid, n in ((990000000012, "A"), (990000000013, "B"))]
    [p.start() for p in ps]; [p.join(60) for p in ps]
    lib2 = L.LocalLibrary(store).load()
    ids = sorted(r["asset_id"] for r in lib2.records())
    assert ids == [990000000011, 990000000012, 990000000013], ids
    uses = open(os.path.join(store, "uses.jsonl")).read().strip().splitlines()
    assert len(uses) == 2, uses
    assert lib2.head() == "3", lib2.head()
    # search + download into a fresh models dir (a new Kaggle box)
    hit = lib2.search("ufo")
    assert hit and hit[0]["asset_id"] == 990000000012, hit
    f = lib2.download(990000000012, models2)
    assert f and os.path.exists(os.path.join(f, "model.npz")) and os.path.exists(os.path.join(f, "model.json"))

    # the sets agent: first run fills the library from the "store", second run (fresh box) reuses it, no store call
    import sets_agent as A
    A.MODELS = os.path.join(tmp, "box1"); os.makedirs(A.MODELS)
    os.environ["SETS_LIBRARY"] = "local:" + os.path.join(tmp, "store2")
    calls = []
    def fake_rank(q, limit=30):
        calls.append(q)
        return [dict(id=990000000014, name="Snowman", type="Model", score=3, votes=50, up=95, creator="tester", triangles=500)], "public"
    def fake_convert(aid):
        return fake_model(A.MODELS, aid, "Snowman"), json.load(open(os.path.join(fake_model(A.MODELS, aid, "Snowman"), "model.json"))), False
    A.rank, A.convert = fake_rank, fake_convert
    clip = os.path.join(tmp, "clip"); os.makedirs(clip)
    plan = {"cast": {"leo": "red"}, "beats": [{"text": "In this town, a snowman hops.", "set": "playground",
            "place": {"leo": [-4, 0.5, 30]}}]}
    need = [{"name": "snowman", "query": "snowman", "height": 6, "uses": [{"beat": 0, "pos": [5, -2], "anim": [{"type": "hop", "at": "w5"}]}]}]
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    r1 = A.run(os.path.join(clip, "plan.json"), need=json.loads(json.dumps(need)))
    assert calls == ["snowman"] and r1["fetched"][0]["search"] == "public" and r1["library"]["save"].startswith("saved"), r1.get("library")
    A.MODELS = os.path.join(tmp, "box2"); os.makedirs(A.MODELS); A.LIB = None
    json.dump(plan, open(os.path.join(clip, "plan.json"), "w"))
    r2 = A.run(os.path.join(clip, "plan.json"), need=json.loads(json.dumps(need)))
    assert calls == ["snowman"], calls                       # no second store search
    assert r2["fetched"][0]["search"].startswith("library") and r2["fetched"][0]["asset_id"] == 990000000014, r2["fetched"]
    assert os.path.exists(os.path.join(A.MODELS, "990000000014", "model.npz"))
    p2 = json.load(open(os.path.join(clip, "plan.json")))
    assert any(p.get("model") == 990000000014 for p in p2["beats"][0]["props"])
    lib3 = L.LocalLibrary(os.path.join(tmp, "store2")).load()
    assert len(lib3.get(990000000014)["used_in"]) == 1 and len(open(os.path.join(tmp, "store2", "uses.jsonl")).read().splitlines()) == 2
    # fetch-only on a third fresh box: the model comes from the library
    A.MODELS = os.path.join(tmp, "box3"); os.makedirs(A.MODELS); A.LIB = None
    A.convert = lambda aid: (_ for _ in ()).throw(AssertionError("store download on fetch-only"))
    assert A.fetch_only(os.path.join(clip, "plan.json")) == []
    assert os.path.exists(os.path.join(A.MODELS, "990000000014", "model.glb"))
    # fetch-only with several props: library downloads run side by side; one the library lacks (and the store
    # can't give) is dropped from the plan instead of breaking the render
    lib4 = L.LocalLibrary(os.path.join(tmp, "store2")).load()
    lib4.add_model(fake_model(os.path.join(tmp, "src4"), 990000000015, "UFO"),
                   L.record_from_meta(990000000015, {"name": "UFO", "size_studs": [2, 2, 2], "stats": {"parts": 1}}))
    assert lib4.flush("test").startswith("saved")
    p3 = json.load(open(os.path.join(clip, "plan.json")))
    p3["beats"][0]["props"] = p3["beats"][0].get("props", []) + [
        {"model": 990000000015, "pos": [2, 3, 0], "sets_agent": True}, {"model": 990000000099, "pos": [0, 4, 0], "sets_agent": True}]
    json.dump(p3, open(os.path.join(clip, "plan.json"), "w"))
    A.MODELS = os.path.join(tmp, "box4"); os.makedirs(A.MODELS); A.LIB = None
    A.convert = lambda aid: (_ for _ in ()).throw(RuntimeError("not in the store either"))
    assert A.fetch_only(os.path.join(clip, "plan.json")) == [990000000099]
    for mid in (990000000014, 990000000015):
        assert os.path.exists(os.path.join(A.MODELS, str(mid), "model.glb")), mid
    left = [p.get("model") for p in json.load(open(os.path.join(clip, "plan.json")))["beats"][0]["props"]]
    assert 990000000099 not in left and 990000000015 in left and 990000000014 in left, left
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASSED")
