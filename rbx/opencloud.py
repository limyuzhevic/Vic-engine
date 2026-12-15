"""Roblox Open Cloud API key handling for Vic Story Engine.

Connecting an Open Cloud API key unlocks *custom sets*: downloading any
Roblox catalog clothing / hair / accessory (see ``sets.py custom``) instead
of only the items bundled with the engine.

The key is a Roblox Open Cloud API key with the ``legacy-asset:manage``
permission (create one at https://create.roblox.com/dashboard/credentials —
full steps in CHARACTERS.md). It is stored only in ``keys.env`` next to the
engine (or read from the environment), it is listed in ``.gitignore``, and
nothing in this project ever prints it. It is NOT a Roblox password and NOT
a browser cookie (.ROBLOSECURITY) — never give those to anyone.
"""
import json
import os
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS_ENV = os.path.join(ROOT, "keys.env")

# Canonical name first; the longer alias is accepted too, because people
# naturally call it their "Open Cloud API key".
KEY_NAMES = ("ROBLOX_API_KEY", "ROBLOX_OPEN_CLOUD_API_KEY")

# A public, bundled catalog item (Holly's Elf Hat) used only to check that a
# key is accepted by Roblox and has the download permission. Checking never
# downloads the item and never shows the temporary download link.
TEST_ASSET_ID = 5919566275

DELIVERY_URL = "https://apis.roblox.com/asset-delivery-api/v1/assetId/%d"


class OpenCloudError(RuntimeError):
    """Roblox Open Cloud refused or failed a request. ``status`` is the HTTP
    code when Roblox answered, else None (network trouble)."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _clean(value):
    value = (value or "").strip().strip('"').strip("'")
    return value or None


def _read_lines(path):
    with open(path, encoding="utf8") as f:
        return f.read().splitlines()


def read_key(keys_path=None, environ=None):
    """The connected Open Cloud key, from the environment or keys.env.

    Returns None when nothing is connected. Never printed anywhere.
    """
    environ = os.environ if environ is None else environ
    for name in KEY_NAMES:
        if _clean(environ.get(name)):
            return _clean(environ[name])
    path = keys_path or KEYS_ENV
    if os.path.exists(path):
        found = {}
        for line in _read_lines(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() in KEY_NAMES and _clean(v):
                    found[k.strip()] = _clean(v)
        for name in KEY_NAMES:
            if found.get(name):
                return found[name]
    return None


def key_source(keys_path=None, environ=None):
    """Where the connected key comes from: 'environment', 'keys.env' or None.
    For status messages — reveals nothing about the key itself."""
    environ = os.environ if environ is None else environ
    for name in KEY_NAMES:
        if _clean(environ.get(name)):
            return "environment"
    path = keys_path or KEYS_ENV
    if os.path.exists(path):
        for line in _read_lines(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() in KEY_NAMES and _clean(v):
                    return "keys.env"
    return None


def save_key(key, keys_path=None):
    """Save the key into keys.env, keeping every other line untouched.

    The file is written atomically and made owner-only where the OS allows.
    keys.env is in .gitignore, so the key is never committed or uploaded.
    """
    key = _clean(key)
    if not key:
        raise ValueError("That key is empty.")
    if any(c.isspace() for c in key):
        raise ValueError("That doesn't look like an API key (it has spaces in it). "
                         "Copy the whole key and try again.")
    path = keys_path or KEYS_ENV
    lines = []
    if os.path.exists(path):
        lines = _read_lines(path)
    else:
        example = os.path.join(os.path.dirname(path), "keys.example.env")
        if os.path.exists(example):
            lines = _read_lines(example)
    out, written = [], False
    for line in lines:
        stripped = line.strip()
        name = stripped.split("=", 1)[0].strip() if "=" in stripped else ""
        if name in KEY_NAMES and not stripped.startswith("#"):
            if not written:
                out.append("ROBLOX_API_KEY=" + key)
                written = True
            elif name == "ROBLOX_OPEN_CLOUD_API_KEY":
                out.append("ROBLOX_OPEN_CLOUD_API_KEY=")
            # duplicate canonical lines are dropped
        else:
            out.append(line)
    if not written:
        if out and out[-1].strip():
            out.append("")
        out.append("# Roblox Open Cloud API key (custom sets). Keep private.")
        out.append("ROBLOX_API_KEY=" + key)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf8") as f:
        f.write("\n".join(out) + "\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def _scrub(text, key):
    return text.replace(key, "<hidden>") if key and text else text


def asset_location(key, asset_id, opener=None):
    """Ask Roblox Open Cloud where an asset's file lives.

    Returns the temporary download URL (callers must not print or store it).
    Raises OpenCloudError with a plain-words message on any refusal.
    """
    if not key:
        raise OpenCloudError("No Roblox Open Cloud API key is connected yet. "
                             "Run: python sets.py connect")
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(
        DELIVERY_URL % int(asset_id),
        headers={"User-Agent": "vic-story-engine", "x-api-key": key,
                 "Accept": "application/json"})
    try:
        info = json.loads(opener(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            body = json.loads(e.read().decode("utf8", "replace"))
            errs = body.get("errors") or []
            if errs and isinstance(errs[0], dict):
                detail = str(errs[0].get("message") or "")
        except Exception:  # noqa: BLE001 - error body is best-effort only
            detail = ""
        detail = _scrub(detail, key)[:160]
        if e.code == 401:
            msg = ("Roblox did not accept that API key (401). It may be copied "
                   "incompletely, expired, or deleted. Make a fresh key and "
                   "connect again: python sets.py connect")
        elif e.code == 403:
            msg = ("Roblox refused that API key for downloading items (403). "
                   "Check the key has the legacy-asset:manage permission, is on "
                   "your own account (not a group's), and its IP allowlist "
                   "includes this computer (0.0.0.0/0 means anywhere).")
        elif e.code == 404:
            msg = "Roblox could not find item %d (404). Check the catalog id." % int(asset_id)
        elif e.code == 429:
            msg = "Roblox is rate-limiting downloads (429). Wait a minute and try again."
        else:
            msg = "Roblox could not send item %d (HTTP %d)." % (int(asset_id), e.code)
        if detail:
            msg += " Roblox said: " + detail
        raise OpenCloudError(msg, status=e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise OpenCloudError("Could not reach Roblox Open Cloud (%s). "
                             "Check your internet and try again." % e) from None
    loc = info.get("location") or (info.get("locations") or [{}])[0].get("location")
    if not loc:
        raise OpenCloudError("Roblox did not send item %d: %s"
                             % (int(asset_id), _scrub(str(info.get("errors") or info), key)[:160]))
    return loc


def validate_key(key, asset_id=TEST_ASSET_ID, opener=None):
    """Check a key against Roblox without downloading anything.

    Returns (True, message) when Roblox accepts the key for asset
    downloads, else (False, plain-words reason).
    """
    if not _clean(key):
        return False, "No key given."
    try:
        asset_location(_clean(key), asset_id, opener=opener)
    except OpenCloudError as e:
        return False, str(e)
    return True, ("Roblox accepted the key — it can download catalog items "
                  "(legacy-asset:manage). Custom sets are unlocked.")


CONNECT_STEPS = """Connect your Roblox Open Cloud API key (free, about 3 minutes):
  1. Go to https://create.roblox.com/dashboard/credentials and sign in to Roblox.
  2. Click Create API Key and name it vic-story-engine.
  3. Under Access Permissions, Select API System -> legacy-asset -> Add API System,
     then in Select Operations tick manage. (That permission is called
     legacy-asset:manage — it is the one custom sets need.)
  4. Under Security, in Accepted IP Addresses add 0.0.0.0/0 (means "from any
     computer"; or just your own IP if you know it).
  5. Pick an expiration date if you like, click Save & Generate Key, then
     Copy Key to Clipboard. (You only see it once. Keys unused for 60 days
     expire by themselves.)
  6. Paste it at the hidden prompt below. It is saved only in keys.env on
     this computer (never uploaded, never printed, git-ignored).

It must be a key on your own account — keys made for a group don't work here.
Never give anyone your Roblox password or browser cookie (.ROBLOSECURITY);
this project never asks for them."""
