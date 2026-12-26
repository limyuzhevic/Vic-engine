"""HF store logic against an in-memory fake Hub (no network, no token): repo created private, parent_commit
conflicts (HTTP 412) are retried and merged. Skips when huggingface_hub is not installed."""
import json, os, sys, tempfile, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
try:
    import huggingface_hub as H
except ImportError:
    print("SKIPPED (no huggingface_hub)"); sys.exit(0)
import sets_library as L

class Err(Exception):
    def __init__(self, code): super().__init__("HTTP %d" % code); self.response = types.SimpleNamespace(status_code=code)

HUB = {"repos": {}, "commits": 0}
class FakeApi:
    def __init__(self, token=None): self.token = token
    def whoami(self): return {"name": "vic"}
    def create_repo(self, repo, repo_type=None, private=None, exist_ok=False):
        assert repo_type == "dataset" and private is True
        HUB["repos"].setdefault(repo, {"sha": "c0", "files": {}, "history": {"c0": {}}})
    def repo_info(self, repo, repo_type=None):
        if repo not in HUB["repos"]: raise Err(404)
        return types.SimpleNamespace(sha=HUB["repos"][repo]["sha"])
    def create_commit(self, repo, ops, commit_message=None, repo_type=None, parent_commit=None):
        r = HUB["repos"][repo]
        if parent_commit and parent_commit != r["sha"]: raise Err(412)
        files = dict(r["files"])
        for op in ops:
            d = op.path_or_fileobj
            files[op.path_in_repo] = d if isinstance(d, bytes) else open(d, "rb").read()
        HUB["commits"] += 1; sha = "c%d" % HUB["commits"]
        r["sha"], r["files"] = sha, files; r["history"][sha] = files
        return types.SimpleNamespace(oid=sha)

def fake_download(repo, path, repo_type=None, revision=None, token=None, cache_dir=None):
    files = HUB["repos"][repo]["history"][revision]
    if path not in files: raise Err(404)
    p = tempfile.mktemp(); open(p, "wb").write(files[path]); return p

def fake_snapshot(repo, repo_type=None, revision=None, token=None, local_dir=None, allow_patterns=None):
    pre = allow_patterns[0].rstrip("*")
    for k, v in HUB["repos"][repo]["history"][revision].items():
        if k.startswith(pre):
            os.makedirs(os.path.dirname(os.path.join(local_dir, k)), exist_ok=True); open(os.path.join(local_dir, k), "wb").write(v)

H.HfApi, H.hf_hub_download, H.snapshot_download = FakeApi, fake_download, fake_snapshot
os.environ["HF_TOKEN"] = "hf_" + "x" * 30
os.environ.pop("SETS_LIBRARY", None)
a = L.open_library(); b = L.open_library()
assert isinstance(a, L.HFLibrary) and a.repo == "vic/vic-sets-library"
a.load(); b.load()                               # empty, repo not created yet
assert a.records() == [] and a.rev is None
m = tempfile.mkdtemp(); open(os.path.join(m, "model.npz"), "wb").write(b"npz"); json.dump({"name": "x"}, open(os.path.join(m, "model.json"), "w"))
a.add_model(m, {"asset_id": 11, "name": "Snowman", "tags": ["snowman"]}); a.add_use({"asset_id": 11, "story": "s1"})
print(a.flush("t"))
b.add_model(m, {"asset_id": 22, "name": "UFO", "tags": ["ufo"]}); b.add_use({"asset_id": 22, "story": "s2"})
print(b.flush("t"))                              # b read before the repo existed: re-read, merged (a kept)
e = L.open_library().load(); f = L.open_library().load()      # both read the same revision
e.add_model(m, {"asset_id": 33, "name": "Rocket", "tags": ["rocket"]}); e.add_use({"asset_id": 33, "story": "s3"})
f.add_use({"asset_id": 11, "story": "s4"})
print(e.flush("t")); st = f.flush("t"); print(st)
assert "retr" in st, st                          # f's commit refused (412), merged onto e's, retried
c = L.open_library().load()
assert sorted(r["asset_id"] for r in c.records()) == [11, 22, 33]
assert c.get(11)["used_in"] == ["s1", "s4"], c.get(11)
assert len(HUB["repos"]["vic/vic-sets-library"]["files"]["uses.jsonl"].decode().splitlines()) == 4
d = tempfile.mkdtemp()
assert c.download(22, d) and open(os.path.join(d, "22", "model.npz"), "rb").read() == b"npz"
assert L.scrub("token " + os.environ["HF_TOKEN"]) == "token <hidden>"
print("ALL PASSED")
