"""Download Roblox assets by id, with an on-disk cache (assets/cache/<id>.bin).

Everything the bundled characters and sets need is already in the cache, so nothing is downloaded for them.
New clothing / hair — custom sets — needs a free Roblox Open Cloud API key connected with
``python sets.py connect`` (permission "legacy-asset:manage"; stored only in keys.env, never printed).
That is Roblox's official way: you can delete the key any time, and it is not your password.
How to make one: CHARACTERS.md. This tool never asks for your Roblox password or browser login.
"""
import gzip
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "assets", "cache")

GZIP_MAGIC = bytes([0x1F, 0x8B])
PNG_MAGIC = bytes([0x89]) + b"PNG"
JPG_MAGIC = bytes([0xFF, 0xD8, 0xFF])


class NeedKey(PermissionError):
    pass


def asset_id(ref):
    """'rbxassetid://123', 'http://www.roblox.com/asset/?id=123', 123 -> 123"""
    if isinstance(ref, int):
        return ref
    m = re.search(r"(\d{4,})", str(ref))
    return int(m.group(1)) if m else None


def _api_key():
    sys.path.insert(0, ROOT)
    from rbx import opencloud
    return opencloud.read_key()


def _get(url, headers=None):
    h = {"User-Agent": "vic-story-engine"}
    h.update(headers or {})
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60).read()


def _download(aid):
    key = _api_key()
    if not key:
        raise NeedKey("Roblox item %d is not bundled. To download new Roblox items (custom sets), connect a "
                      "free Roblox Open Cloud API key first: python sets.py connect "
                      "(steps in CHARACTERS.md) — or use clothing that is already bundled." % aid)
    sys.path.insert(0, ROOT)
    from rbx import opencloud
    # Roblox answers with where the file lives; that link is then fetched WITHOUT the key,
    # and the temporary link itself is never printed or stored.
    try:
        loc = opencloud.asset_location(key, aid)
    except opencloud.OpenCloudError as e:
        if e.status in (401, 403):
            raise NeedKey(str(e)) from None
        raise RuntimeError(str(e)) from None
    return _get(loc)


def fetch(ref):
    aid = asset_id(ref)
    if aid is None:
        raise ValueError("no asset id in %r" % (ref,))
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "%d.bin" % aid)
    if os.path.exists(path):
        return open(path, "rb").read()
    data = _download(aid)
    if data[:2] == GZIP_MAGIC:
        data = gzip.decompress(data)
    with open(path, "wb") as f:
        f.write(data)
    return data


def kind(data):
    if data.startswith(b"<roblox"):
        return "model"
    if data.startswith(b"version "):
        return "mesh"
    if data.startswith(PNG_MAGIC):
        return "png"
    if data[:3] == JPG_MAGIC:
        return "jpg"
    return "unknown"
