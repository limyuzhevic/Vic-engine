"""Tests for the Roblox Open Cloud connect flow and custom sets.

Everything Roblox-facing is mocked: no real key, no network, and nothing
touches the real keys.env, sets/ or assets/cache.

    python -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sets as sets_mod
from rbx import fetch as fetch_mod
from rbx import opencloud

FAKE_KEY = "fake-test-key-not-a-real-credential"


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode()

    def read(self):
        return self._data


def http_error(code, message="nope"):
    return urllib.error.HTTPError(
        "https://apis.roblox.com/", code, message, {},
        io.BytesIO(json.dumps({"errors": [{"message": message}]}).encode()))


class OpenCloudKeyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.keys = os.path.join(self.tmp.name, "keys.env")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_read_preserves_other_lines(self):
        with open(self.keys, "w") as f:
            f.write("# mine\nELEVENLABS_API_KEY=keepme\nROBLOX_API_KEY=\n"
                    "ROBLOX_OPEN_CLOUD_API_KEY=old-alias\n")
        opencloud.save_key(FAKE_KEY, keys_path=self.keys)
        text = open(self.keys).read()
        self.assertIn("ELEVENLABS_API_KEY=keepme", text)
        self.assertIn("ROBLOX_OPEN_CLOUD_API_KEY=\n", text)
        self.assertEqual(opencloud.read_key(keys_path=self.keys, environ={}), FAKE_KEY)
        self.assertEqual(opencloud.key_source(keys_path=self.keys, environ={}), "keys.env")
        if os.name == "posix":
            self.assertEqual(os.stat(self.keys).st_mode & 0o777, 0o600)

    def test_alias_and_environment_are_accepted(self):
        with open(self.keys, "w") as f:
            f.write("ROBLOX_OPEN_CLOUD_API_KEY=alias-key\n")
        self.assertEqual(opencloud.read_key(keys_path=self.keys, environ={}), "alias-key")
        self.assertEqual(
            opencloud.read_key(keys_path=self.keys,
                               environ={"ROBLOX_OPEN_CLOUD_API_KEY": "env-key"}),
            "env-key")

    def test_save_rejects_empty_or_spaced_keys(self):
        with self.assertRaises(ValueError):
            opencloud.save_key("  ", keys_path=self.keys)
        with self.assertRaises(ValueError):
            opencloud.save_key("two words", keys_path=self.keys)

    def test_validate_key_success_hides_location_and_key(self):
        seen = {}

        def opener(req, timeout=None):
            seen["url"] = req.full_url
            seen["header"] = req.headers.get("X-api-key") or req.headers.get("x-api-key")
            return FakeResponse({"location": "https://cdn.example/secret-link"})

        ok, message = opencloud.validate_key(FAKE_KEY, opener=opener)
        self.assertTrue(ok)
        self.assertIn("asset-delivery-api", seen["url"])
        self.assertEqual(seen["header"], FAKE_KEY)
        self.assertNotIn("secret-link", message)
        self.assertNotIn(FAKE_KEY, message)

    def test_validate_key_refusals_are_plain_words_and_scrubbed(self):
        for code, needle in ((401, "did not accept"), (403, "legacy-asset:manage")):
            def opener(req, timeout=None, code=code):
                raise http_error(code, "bad key " + FAKE_KEY)
            ok, message = opencloud.validate_key(FAKE_KEY, opener=opener)
            self.assertFalse(ok)
            self.assertIn(needle, message)
            self.assertNotIn(FAKE_KEY, message)


class CustomSetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.sets_dir = os.path.join(base, "sets")
        self.classic_dir = os.path.join(base, "avatars_classic")
        self.cache_dir = os.path.join(base, "cache")
        for d in (self.sets_dir, self.classic_dir, self.cache_dir):
            os.makedirs(d)
        self._saved = (sets_mod.SETS_DIR, sets_mod.CLASSIC, sets_mod.CACHE,
                       sets_mod.asset_meta)
        sets_mod.SETS_DIR, sets_mod.CLASSIC, sets_mod.CACHE = (
            self.sets_dir, self.classic_dir, self.cache_dir)
        slots = {111: "hat", 222: "shirt", 333: "pants", 444: "hair"}
        sets_mod.asset_meta = lambda aid: {
            "name": "Item %d" % aid, "asset_type_id": None,
            "slot": slots.get(int(aid), "accessory")}
        with open(os.path.join(self.sets_dir, "dad.json"), "w") as f:
            json.dump({"name": "dad", "character": "dad", "description": "dad",
                       "version": 1, "source": "test", "outfit": {},
                       "body_colors": {p: "#F5CDB0" for p in sets_mod.BODY_PARTS},
                       "height": 1.15, "face": None, "shirt_asset_id": 900,
                       "pants_asset_id": 901,
                       "accessories": [{"slot": "hair", "asset_id": 444,
                                        "name": "Hair", "source": "bundled"}]}, f)
        # Dad's pieces are already here.
        for aid in (444, 900, 901):
            open(os.path.join(self.cache_dir, "%d.bin" % aid), "wb").write(b"x")

    def tearDown(self):
        (sets_mod.SETS_DIR, sets_mod.CLASSIC, sets_mod.CACHE,
         sets_mod.asset_meta) = self._saved
        self.tmp.cleanup()

    def test_custom_set_end_to_end_with_mocked_open_cloud(self):
        downloaded = []

        def fake_fetch(aid):
            downloaded.append(aid)
            open(os.path.join(self.cache_dir, "%d.bin" % aid), "wb").write(b"y")
            return b"y"

        out = io.StringIO()
        with mock.patch.object(opencloud, "read_key", return_value=FAKE_KEY), \
                mock.patch.object(fetch_mod, "fetch", fake_fetch), \
                contextlib.redirect_stdout(out):
            # 222 is a shirt passed as an accessory: it must become the shirt.
            result = sets_mod.custom_set(
                "coach_dad", like="dad", accessories=[111, 222],
                as_name="coach", build=False)
        self.assertTrue(result["fetched"])
        self.assertTrue(result["applied"])
        data = json.load(open(os.path.join(self.sets_dir, "coach_dad.json")))
        self.assertEqual(data["shirt_asset_id"], 222)
        self.assertEqual(data["pants_asset_id"], 901)
        self.assertEqual(data["source"].split(" — ")[0], "custom set (Roblox Open Cloud)")
        by_id = {a["asset_id"]: a for a in data["accessories"]}
        self.assertEqual(by_id[111]["slot"], "hat")
        self.assertEqual(by_id[111]["source"], "opencloud")
        self.assertEqual(by_id[444]["source"], "bundled")
        recipe = json.load(open(os.path.join(self.classic_dir, "coach.json")))
        self.assertEqual(recipe["shirt"], 222)
        self.assertIn(111, recipe["accessories"])
        self.assertNotIn(222, recipe["accessories"])  # shirt is not an accessory
        self.assertIn(111, downloaded)
        self.assertNotIn(FAKE_KEY, out.getvalue())

    def test_custom_set_without_key_and_missing_items_saves_nothing(self):
        with mock.patch.object(opencloud, "read_key", return_value=None):
            with self.assertRaises(SystemExit) as ctx:
                sets_mod.custom_set("nope", accessories=[111], build=False)
        self.assertIn("python sets.py connect", str(ctx.exception))
        self.assertFalse(os.path.exists(os.path.join(self.sets_dir, "nope.json")))

    def test_custom_set_dry_run_changes_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = sets_mod.custom_set("ghost", like="dad", dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(os.path.exists(os.path.join(self.sets_dir, "ghost.json")))
        self.assertIn("Dry run", out.getvalue())

    def test_set_from_user_copies_wearing(self):
        replies = [
            FakeResponse({"data": [{"id": 42, "name": "SomeRobloxName"}]}),
            FakeResponse({
                "bodyColor3s": {"headColor3": "F5CD30"},
                "assets": [
                    {"id": 222, "name": "Cool Shirt", "assetType": {"id": 11, "name": "Shirt"}},
                    {"id": 333, "name": "Cool Pants", "assetType": {"id": 12, "name": "Pants"}},
                    {"id": 111, "name": "Cool Hat", "assetType": {"id": 8, "name": "Hat"}},
                    {"id": 555, "name": "Dance", "assetType": {"id": 51, "name": "Emote"}},
                ]}),
        ]
        with mock.patch.object(sets_mod.urllib.request, "urlopen",
                               side_effect=lambda req, timeout=None: replies.pop(0)):
            data = sets_mod.set_from_user("SomeRobloxName")
        self.assertEqual(data["shirt_asset_id"], 222)
        self.assertEqual(data["pants_asset_id"], 333)
        self.assertEqual([a["asset_id"] for a in data["accessories"]], [111])
        self.assertEqual(data["body_colors"]["head"], "#F5CD30")


class ConnectFlowTests(unittest.TestCase):
    def test_connect_from_env_never_prints_the_key(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"ROBLOX_API_KEY": FAKE_KEY}), \
                mock.patch.object(opencloud, "validate_key",
                                  return_value=(True, "Roblox accepted the key")), \
                mock.patch.object(opencloud, "save_key",
                                  return_value="keys.env") as save, \
                contextlib.redirect_stdout(out):
            ok = sets_mod.connect_opencloud(from_env=True)
        self.assertTrue(ok)
        save.assert_called_once_with(FAKE_KEY)
        self.assertNotIn(FAKE_KEY, out.getvalue())
        self.assertIn("Custom sets are unlocked", out.getvalue())

    def test_connect_refused_key_is_not_saved(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"ROBLOX_API_KEY": FAKE_KEY}), \
                mock.patch.object(opencloud, "validate_key",
                                  return_value=(False, "Roblox did not accept that API key (401).")), \
                mock.patch.object(opencloud, "save_key") as save, \
                contextlib.redirect_stdout(out):
            ok = sets_mod.connect_opencloud(from_env=True)
        self.assertFalse(ok)
        save.assert_not_called()
        self.assertIn("NOT saved", out.getvalue())

    def test_status_without_key_points_to_connect(self):
        out = io.StringIO()
        with mock.patch.object(opencloud, "key_source", return_value=None), \
                contextlib.redirect_stdout(out):
            ok = sets_mod.status_opencloud()
        self.assertFalse(ok)
        self.assertIn("python sets.py connect", out.getvalue())


if __name__ == "__main__":
    unittest.main()
