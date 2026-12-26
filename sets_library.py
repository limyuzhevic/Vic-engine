#!/usr/bin/env python3
"""Sets library: every Roblox model the sets agent fetches, converts or places is kept here, so later runs reuse it
instead of searching the Creator Store again.

Store (pick with SETS_LIBRARY, else the default below):
  hf:<user>/<repo>   a PRIVATE Hugging Face dataset repo (needs HF_TOKEN; created on first write). "hf:<repo>" = under
                     the token's own account. Default when HF_TOKEN is set and SETS_LIBRARY is not: hf:vic-sets-library
  local:<folder>     a plain folder (tests, offline use)
  off                no library

Layout (same for both stores):
  index.jsonl              one JSON record per model (asset id, name, creator, store link, tags, queries, size, files,
                           first story, date added, ...). One line per asset id.
  uses.jsonl               one JSON record per placement (asset id, story, beats, pos/yaw/scale, animations, date).
  models/<asset_id>/...    the converted files: model.npz, model.json, model.glb, model.obj, model.mtl, tex_*.png

Writes are one commit per run (files + both index files together) made against the revision the run read
(optimistic concurrency: HF parent_commit, a version counter under a file lock for local). When another run committed
first, the commit is refused, the index is read again, the records are merged (one line per asset id, uses appended)
and the commit is retried (up to 6 times with jittered backoff). Nothing here ever prints a token.

python sets_library.py list [query]      browse the library (name, id, tags, uses)
python sets_library.py get <asset_id>    download one model into assets/models/<id>/
python sets_library.py seed <id> [...]   add already-converted models from assets/models/ (tags from model.json)
"""
import fcntl
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from difflib import SequenceMatcher

ROOT = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(ROOT, "assets", "models")
DEFAULT_HF_REPO = "vic-sets-library"
FILE_RE = re.compile(r"^(model\.(npz|json|glb|obj|mtl)|tex_[\w.-]+\.png)$")
STOP = {"the", "a", "an", "of", "and", "with", "for", "big", "giant", "small", "little", "model", "free", "new",
        "old", "roblox", "mesh", "meshpart", "part", "low", "poly", "lowpoly", "realistic", "cute", "my", "v2", "v1"}


class Conflict(Exception):
    """Someone else committed first: read again and retry."""


def words(*texts):
    out = []
    for t in texts:
        for w in re.findall(r"[a-z0-9]+", str(t or "").lower()):
            if len(w) > 1 and w not in STOP and not w.isdigit():
                w = re.sub(r"(ies)$", "y", w)
                w = w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
                if w not in out:
                    out.append(w)
    return out


def match_score(query, rec):
    """0..1: how well a library record answers a search (tags/queries/name words, fuzzy on near spellings)."""
    q = words(query)
    if not q:
        return 0.0
    have = set(words(rec.get("name"), rec.get("asset_name"), " ".join(rec.get("tags") or []),
                     " ".join(rec.get("queries") or [])))
    if not have:
        return 0.0
    hit = 0.0
    for w in q:
        if w in have:
            hit += 1.0
        else:
            best = max((SequenceMatcher(None, w, h).ratio() for h in have), default=0.0)
            if best >= 0.84:                       # snowmen/snowman, saucer/sauser
                hit += 0.8
            elif any(len(w) >= 4 and (w in h or h in w) for h in have if len(h) >= 4):   # "spaceship" ~ "ship"
                hit += 0.6
    return round(hit / len(q), 3)


def _now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _uid():
    return "%s-%04x" % (time.strftime("%Y%m%d%H%M%S"), random.getrandbits(16))


class Library:
    """Shared logic; a store implements head(), read(path, rev), fetch_dir(asset_id, rev, dest), commit(...)."""
    name = "?"

    def ensure(self):
        pass

    def __init__(self):
        self.rev = None
        self.index = {}          # asset_id(str) -> record
        self.pending_models = {}  # asset_id -> local folder to upload
        self.pending_records = {}
        self.pending_uses = []
        self.loaded = False

    # ---------- reading
    def load(self):
        self.rev = self.head()
        self.index = {}
        txt = self.read("index.jsonl", self.rev) if self.rev is not None else None
        for line in (txt or "").splitlines():
            line = line.strip()
            if line:
                try:
                    r = json.loads(line)
                    self.index[str(r["asset_id"])] = r
                except Exception:  # noqa: BLE001 - a bad line never breaks a run
                    pass
        self.loaded = True
        return self

    def records(self):
        if not self.loaded:
            self.load()
        return list(self.index.values())

    def search(self, query, min_score=0.6, limit=5):
        out = []
        for r in self.records():
            s = match_score(query, r)
            if s >= min_score:
                out.append((s, len(r.get("used_in") or []), r))
        out.sort(key=lambda t: (-t[0], -t[1]))
        return [dict(r, match=s) for s, _, r in out[:limit]]

    def get(self, asset_id):
        if not self.loaded:
            self.load()
        return self.index.get(str(asset_id))

    def download(self, asset_id, models_dir=MODELS):
        """-> local folder with model.npz/json(+exports), or None. Local copy wins if it already exists."""
        rec = self.get(asset_id)
        dest = os.path.join(models_dir, str(asset_id))
        if os.path.exists(os.path.join(dest, "model.npz")) and os.path.exists(os.path.join(dest, "model.json")):
            return dest
        if not rec:
            return None
        tmp = tempfile.mkdtemp(prefix="setslib_")
        try:
            self.fetch_dir(str(asset_id), self.rev, tmp)
            src = os.path.join(tmp, "models", str(asset_id))
            if not os.path.exists(os.path.join(src, "model.npz")):
                return None
            os.makedirs(dest, exist_ok=True)
            for f in os.listdir(src):
                if FILE_RE.match(f):
                    shutil.copy(os.path.join(src, f), os.path.join(dest, f))
            return dest
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def inventory_lines(self, limit=60):
        """Short lines for the agent's inventory, most used first."""
        recs = sorted(self.records(), key=lambda r: -len(r.get("used_in") or []))[:limit]
        return ["%s=%s [%s]" % (r["asset_id"], str(r.get("name"))[:24], ",".join((r.get("tags") or [])[:5]))
                for r in recs]

    # ---------- writing (batched; one commit per run)
    def add_model(self, folder, record, replace=False):
        aid = str(record["asset_id"])
        old = self.get(aid)
        rec = self._merge(old, record)
        if replace and old:
            rec.update({k: v for k, v in record.items() if v not in (None, "", [], {}) and k not in ("tags", "queries", "used_in")})
        self.pending_records[aid] = rec
        if not old or not old.get("files"):
            self.pending_models[aid] = folder
            rec["files"] = sorted(f for f in os.listdir(folder) if FILE_RE.match(f))
        return rec

    def add_use(self, use):
        use = dict(use)
        use.setdefault("date", _now())
        use.setdefault("id", _uid())
        self.pending_uses.append(use)
        aid = str(use["asset_id"])
        rec = self.pending_records.get(aid) or (dict(self.get(aid)) if self.get(aid) else None)
        if rec is not None:
            story = use.get("story")
            if story and story not in (rec.get("used_in") or []):
                rec["used_in"] = (rec.get("used_in") or []) + [story]
            rec["last_used"] = use["date"]
            self.pending_records[aid] = rec

    @staticmethod
    def _merge(old, new):
        if not old:
            r = dict(new)
            r.setdefault("added", _now())
            return r
        r = dict(old)
        for k, v in new.items():
            if k in ("tags", "queries", "used_in"):
                r[k] = list(dict.fromkeys((old.get(k) or []) + (v or [])))
            elif k == "added":
                continue
            elif v not in (None, "", [], {}):
                if k not in old or k in ("last_used", "placements", "scale_used", "height_used"):
                    r[k] = v
        return r

    def flush(self, message="sets agent", tries=6):
        """Commit everything pending. Returns a short status string (never raises)."""
        if not (self.pending_records or self.pending_uses):
            return "nothing to save"
        last = None
        for attempt in range(tries):
            try:
                if self.rev is None:                               # store didn't exist when we read it: create it,
                    self.ensure()                                  # then read again so another run's first
                if attempt or self.rev is None:                    # commit is merged, never overwritten
                    mine = dict(self.pending_records)
                    self.load()                                    # someone else committed: merge onto theirs
                    for aid, rec in mine.items():
                        self.pending_records[aid] = self._merge(self.index.get(aid), rec)
                        if self.index.get(aid, {}).get("files"):
                            self.pending_models.pop(aid, None)      # their copy of the files is already there
                            self.pending_records[aid]["files"] = self.index[aid]["files"]
                merged = dict(self.index)
                merged.update(self.pending_records)
                index_txt = "".join(json.dumps(merged[k], sort_keys=True) + "\n" for k in sorted(merged, key=lambda x: int(x) if x.isdigit() else 0))
                old_uses = (self.read("uses.jsonl", self.rev) if self.rev is not None else None) or ""
                have = {json.loads(l).get("id") for l in old_uses.splitlines() if l.strip().startswith("{")}
                new_uses = [u for u in self.pending_uses if u["id"] not in have]
                uses_txt = old_uses + "".join(json.dumps(u, sort_keys=True) + "\n" for u in new_uses)
                files = {"index.jsonl": index_txt.encode(), "uses.jsonl": uses_txt.encode()}
                for aid, folder in self.pending_models.items():
                    for f in sorted(os.listdir(folder)):
                        if FILE_RE.match(f):
                            files["models/%s/%s" % (aid, f)] = os.path.join(folder, f)
                self.rev = self.commit(files, self.rev, "%s: %d model(s), %d use(s)" % (
                    message, len(self.pending_records), len(new_uses)))
                self.index = merged
                n = (len(self.pending_models), len(self.pending_records), len(new_uses))
                self.pending_models, self.pending_records, self.pending_uses = {}, {}, []
                return "saved %d new model folder(s), %d record(s), %d use(s)%s" % (
                    n[0], n[1], n[2], " after %d retr%s" % (attempt, "y" if attempt == 1 else "ies") if attempt else "")
            except Conflict as e:
                last = "conflict"
                time.sleep(min(20.0, (2 ** attempt) * 0.5) * (0.5 + random.random()))
            except Exception as e:  # noqa: BLE001
                last = scrub(e)
                time.sleep(1.0 + random.random())
        return "NOT saved (%s)" % last


# ------------------------------------------------------------------ local folder store
class LocalLibrary(Library):
    def __init__(self, folder):
        super().__init__()
        self.folder = os.path.abspath(folder)
        self.name = "local:" + self.folder
        os.makedirs(self.folder, exist_ok=True)

    def _lock(self):
        f = open(os.path.join(self.folder, ".lock"), "a+")
        fcntl.flock(f, fcntl.LOCK_EX)
        return f

    def head(self):
        p = os.path.join(self.folder, "HEAD")
        return open(p).read().strip() if os.path.exists(p) else "0"

    def read(self, path, rev):
        p = os.path.join(self.folder, path)
        return open(p, encoding="utf8").read() if os.path.exists(p) else None

    def fetch_dir(self, aid, rev, dest):
        src = os.path.join(self.folder, "models", aid)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dest, "models", aid))

    def commit(self, files, parent, message):
        lk = self._lock()
        try:
            if self.head() != (parent or "0"):
                raise Conflict(message)
            for path, data in files.items():
                p = os.path.join(self.folder, path)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                tmp = p + ".tmp"
                if isinstance(data, bytes):
                    open(tmp, "wb").write(data)
                else:
                    shutil.copy(data, tmp)
                os.replace(tmp, p)
            new = str(int(self.head()) + 1)
            open(os.path.join(self.folder, "HEAD"), "w").write(new)
            with open(os.path.join(self.folder, "log.txt"), "a") as f:
                f.write("%s %s %s\n" % (new, time.strftime("%Y-%m-%d %H:%M:%S"), message))
            return new
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)
            lk.close()


# ------------------------------------------------------------------ Hugging Face private dataset store
class HFLibrary(Library):
    def __init__(self, repo, token):
        super().__init__()
        from huggingface_hub import HfApi
        self.api = HfApi(token=token)
        self.token = token
        if "/" not in repo:
            repo = "%s/%s" % (self.api.whoami()["name"], repo)
        self.repo = repo
        self.name = "hf:" + repo
        self._exists = None

    def ensure(self):
        if self._exists:
            return
        self.api.create_repo(self.repo, repo_type="dataset", private=True, exist_ok=True)
        self._exists = True

    def head(self):
        try:
            sha = self.api.repo_info(self.repo, repo_type="dataset").sha
            self._exists = True
            return sha
        except Exception as e:  # noqa: BLE001
            if _status(e) in (401, 404):
                return None                      # not created yet (or no access): empty library
            raise

    def read(self, path, rev):
        from huggingface_hub import hf_hub_download
        try:
            p = hf_hub_download(self.repo, path, repo_type="dataset", revision=rev, token=self.token,
                                cache_dir=os.path.join(tempfile.gettempdir(), "setslib_cache"))
            return open(p, encoding="utf8").read()
        except Exception as e:  # noqa: BLE001
            if _status(e) == 404 or "EntryNotFound" in type(e).__name__:
                return None
            raise

    def fetch_dir(self, aid, rev, dest):
        from huggingface_hub import snapshot_download
        snapshot_download(self.repo, repo_type="dataset", revision=rev, token=self.token, local_dir=dest,
                          allow_patterns=["models/%s/*" % aid])

    def commit(self, files, parent, message):
        from huggingface_hub import CommitOperationAdd
        self.ensure()
        if parent is None:
            raise Conflict("no parent revision")
        ops = [CommitOperationAdd(path_in_repo=p, path_or_fileobj=d) for p, d in files.items()]
        try:
            info = self.api.create_commit(self.repo, ops, commit_message=message, repo_type="dataset",
                                          parent_commit=parent)
        except Exception as e:  # noqa: BLE001
            if _status(e) in (409, 412) or "parent" in str(e).lower() and "commit" in str(e).lower():
                raise Conflict(message) from None
            raise
        oid = getattr(info, "oid", None)
        return oid or self.head()


def _status(e):
    r = getattr(e, "response", None)
    return getattr(r, "status_code", None)


def scrub(e):
    t = str(e)
    for k in (os.environ.get("HF_TOKEN"), os.environ.get("HUGGING_FACE_HUB_TOKEN")):
        if k:
            t = t.replace(k, "<hidden>")
    return re.sub(r"hf_[A-Za-z0-9]{20,}", "<hidden>", t)[:300]


def open_library(spec=None):
    """-> Library or None (off / not configured / unreachable)."""
    spec = (spec if spec is not None else os.environ.get("SETS_LIBRARY", "")).strip()
    token = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
    if spec.lower() in ("off", "none", "0"):
        return None
    if not spec:
        if not token:
            return None
        spec = "hf:" + DEFAULT_HF_REPO
    if spec.startswith("local:"):
        return LocalLibrary(spec[6:])
    if spec.startswith("hf:"):
        if not token:
            return None
        return HFLibrary(spec[3:], token)
    return LocalLibrary(spec)


def record_from_meta(aid, meta, extra=None):
    src = meta.get("source") or {}
    sz = meta.get("size_studs") or [0, 0, 0]
    nm = meta.get("name") if str(meta.get("name") or "").lower() not in ("", "model", "meshpart") else None
    r = {"asset_id": int(aid), "name": (str(src.get("name") or "").strip() or nm or str(aid)),
         "asset_name": src.get("name") or meta.get("name"), "creator": src.get("creator"),
         "store": src.get("store") or "https://create.roblox.com/store/asset/%s" % aid, "type": src.get("type"),
         "votes": src.get("votes"), "up": src.get("up"), "size_studs": [round(float(v), 2) for v in sz],
         "stats": meta.get("stats"), "textured": len(meta.get("textured", []) or []),
         "tags": words(meta.get("name"), src.get("name"))}
    for k, v in (extra or {}).items():
        if k == "tags":
            r["tags"] = list(dict.fromkeys(r["tags"] + words(*v)))
        elif v is not None:
            r[k] = v
    return r


def main():
    a = sys.argv[1:]
    lib = open_library()
    if lib is None:
        sys.exit("no library: set SETS_LIBRARY (hf:<user>/<repo> with HF_TOKEN, or local:<folder>)")
    if not a or a[0] == "list":
        q = " ".join(a[1:])
        recs = lib.search(q, 0.01, 999) if q else lib.records()
        print("%s @ %s: %d model(s)" % (lib.name, str(lib.rev)[:10], len(lib.records())))
        for r in recs:
            print("  %-16s %-28s by %-18s tags=%s used=%d%s" % (r["asset_id"], str(r.get("name"))[:28],
                  str(r.get("creator"))[:18], ",".join((r.get("tags") or [])[:6]), len(r.get("used_in") or []),
                  "  match=%.2f" % r["match"] if "match" in r else ""))
    elif a[0] == "get":
        for aid in a[1:]:
            print(aid, lib.download(aid) or "not in the library")
    elif a[0] == "seed":                     # seed <id>[:name[:creator[:tag,tag]]] ...
        lib.load()
        for spec in a[1:]:
            aid, name, creator, tags = (spec.split(":") + ["", "", ""])[:4]
            folder = os.path.join(MODELS, aid)
            meta = json.load(open(os.path.join(folder, "model.json")))
            src = dict(meta.get("source") or {})
            if name:
                src["name"] = name
            if creator:
                src["creator"] = creator
            meta["source"] = src
            lib.add_model(folder, record_from_meta(aid, meta, {"story": "seed (tested model)", "queries": [name] if name else None,
                                                               "tags": tags.split(",") if tags else []}), replace=True)
        print(lib.flush("seed"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
