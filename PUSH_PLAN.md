# Push plan — Vic Story Engine to limyuzhevic/Vic-engine

Target: `limyuzhevic/Vic-engine`, branch `main`. It is **not** empty: it has an
initial commit (`b08adc5d789575628283f4ea7124400e8323eac7`) with only `LICENSE` +
`README.md`. GitHub is connected via the Muse GitHub connector, account
`limyuzhevic`. The user chose the **Release zip** route for binaries on
2026-12-13 and gave explicit go-ahead to push after an execution-risk warning.

## Measured working copy (2026-12-13, `~/workspace/vic-engine/`)

| group | files | size |
|---|---|---|
| UTF-8 text files found | 352 | 33,754,250 B (~32.2 MiB) |
| Non-UTF-8 binary files | 535 | 124,875,690 B (~119.1 MiB) |
| `examples/demo/demo_preview.mp4` (regenerable, not pushed) | 1 | 10,052,071 B |
| Personal files, never pushed (`keys.env`, `settings.json`) | 2 | — |

The connector's `push_files` snapshot only fits **UTF-8 text, max 2000 files,
max 16 MiB total, no binaries, no deletions, no git history**.

## Text pushes (4 snapshot pushes, all within limits)

| # | contents | files | size |
|---|---|---|---|
| 1 | Everything text **except** the big data below and the cache blobs: all code (`.py`), docs (`.md`), `sets/` + `sets.py`, configs, small data, `assets.sha256` | 257 | 1.03 MiB |
| 2 | `assets/avatars_classic/*/avatar.json`, 15 largest | 15 | 14.42 MiB |
| 3 | `assets/avatars_classic/*/avatar.json`, remaining 18 | 18 | 7.99 MiB |
| 4 | `assets/anims/r6.json` + `assets/anims/r15.json` | 2 | 8.37 MiB |

Total pushed as text: 292 files, 33,358,117 B (~31.8 MiB).

Each push is a separate commit via `github push-files` (see
`/opt/hatch/connectors/github/references/snapshot-push.md`). Before each one:
verify the branch exists, record the head SHA, and check each path against the
remote. `settings.json` and `keys.env` are gitignored and are **not** pushed;
`settings.example.json` is. Sync history is recorded in the adjacent file
`~/workspace/vic-engine.muse-github-snapshot-sync.json` (never inside the repo).

Two reconciliations, decided while pushing:

- **LICENSE:** the remote `LICENSE` (MIT, Copyright (c) 2026 limyuzhevic) and
  the local one (MIT, Copyright (c) 2026 Town Story Engine contributors) had
  different copyright lines, so the local file was **not** pushed over it
  blindly. The pushed `LICENSE` carries **both** copyright lines with the MIT
  terms unchanged. See `ATTRIBUTION.md`.
- **Cache blobs:** 61 files under `assets/cache/*.bin` happen to be valid
  UTF-8 (Roblox XML / model text), but they are cache assets, so they were
  **not** pushed as text. All 256 `assets/cache/*.bin` files go in the
  release zip instead.

## Binaries — GitHub Release zip (chosen route)

All binary assets live in one zip in a GitHub Release, not in the repo:

- Release tag: `v0.1.0-assets`
- File: `assets.zip` — 597 files under `assets/` (256 `.bin`, 157 `.png`,
  141 `.wav`, 32 `.npz`, 7 `.jpg`, 3 `.ttf`, plus `assets/anims/r15.json`),
  131,986,831 B unpacked (~125.9 MiB), 113,902,143 B zipped (108.6 MiB)
- SHA-256: `2cf50e4b23ff0d55720a3dea04e903a744b2763629d2ba2246a0cb48664c5193`
  (also in `assets.sha256` at the repo root)
- Why `r15.json` is in the zip: at 6,710,736 B it is a single file too big for
  the connector's request body (pushing it alone failed with HTTP 413, as did
  any batch over ~5.3 MB of content). `r6.json` (2,070,289 B) did fit and is
  in the repo. `setup_check.py` checks for `assets/anims/r15.json` as one of
  its asset sentinels, so a fresh clone without the fetch reports the assets
  as missing until `--fetch-assets` runs.
- Download URL (once the release is published):
  `https://github.com/limyuzhevic/Vic-engine/releases/download/v0.1.0-assets/assets.zip`
- Local copies of the zip: `~/workspace/vic-engine/assets.zip` and the backup
  `~/workspace/vic-assets.zip` (the zip itself is **not** pushed to the repo)

On a fresh clone, `python setup_check.py --fetch-assets` downloads that zip,
checks its SHA-256, and unpacks it into `assets/`. `setup_check.py` also
reports the assets as `[MISSING]` with that fix when they are absent.

**The GitHub connector has no release-creation tool** (only
`get_latest_release` / `get_release_by_tag` / `list_releases`), so the
release itself must be created by hand in the GitHub web UI:

1. GitHub > `limyuzhevic/Vic-engine` > **Releases** > **Draft a new release**
2. Tag: `v0.1.0-assets`, title: `Vic Story Engine assets v0.1.0`
3. Upload `assets.zip` (use `~/workspace/vic-assets.zip`), then **Publish release**
4. After that, `setup_check.py --fetch-assets` works from a fresh clone.

`examples/demo_preview.mp4` is a regenerable demo render — left out of the
repo and the zip.

## Order

1. Push 1 (code + docs + sets) — the repo becomes usable for reading/review.
2. Pushes 2–4 (big text data).
3. Create release `v0.1.0-assets` by hand in the web UI and upload `assets.zip`.
4. Verify: `setup_check.py --fetch-assets` from a fresh clone reports
   ALL READY, and the demo renders.

## What actually happened (2026-12-13)

The 16 MiB snapshot limit is not the real limit: the connector's request body
tops out at roughly 5.3 MB of file content (a 5.18 MB batch passed, a 5.29 MB
batch failed with HTTP 413, and the 6.7 MB `r15.json` alone failed too). So
the big files went up in ~3 MB batches instead of the 4 pushes above:

| push | contents | files | commit |
|---|---|---|---|
| 1 | code, docs, sets, setup (incl. merged LICENSE) | 257 | `0eb15df971e0bd87fbb99360c6adbe780c1fbffb` |
| 2a | avatar.json, largest 3 | 3 | `c88b6b0b1d2489db27e6a5cae72bdc231ba6f8e6` |
| 2b | avatar.json, next 5 | 5 | `8b76723d52f3229758aaf3adb8b8660cbd335118` |
| 2c-a | avatar.json, 3 more | 3 | `611997297af078406a3a2b9be1bc40173af8240e` |
| 2c-b | avatar.json, 4 more | 4 | `7858afa5e89183d585d7fc98cccc91e363f1517d` |
| 3a-a | avatar.json, 4 more | 4 | `51646035e48627cfba436462b50cc30e3998a53e` |
| 3a-b | avatar.json, 5 more | 5 | `c40cc77089e2add9016a2560eb18dca39c96d9d2` |
| 3b | avatar.json, last 9 | 9 | `878c7d6349cdd0caabe84d97126579713a250556` |
| 4b | `assets/anims/r6.json` + updated setup/docs for the r15 zip move | 6 | *(final push — SHA recorded after it lands)* |

That is all 33 `avatar.json` files and `r6.json` in the repo; `r15.json` is in
the release zip (see above). Nothing was pushed that failed validation — the
two HTTP 413 attempts pushed nothing and are not in the sync record.

**Update 2026-12-13:** the release `v0.1.0-assets` is now live (created and
published in the browser on github.com, 11:46 KST; `assets.zip` 109 MB, SHA-256
matches), so `setup_check.py --fetch-assets` works from a fresh clone — the
manual steps above are done, not pending. The final push SHA in the table
above is `aa55d8513efed3ff725b7b8cb10ea64282ffae6b`.

**GPU rendering update (2026-12-13):** the engine is no longer Eevee-only.
`bounce/render/renderer.py` (new) detects a GPU through Cycles preferences
and uses Cycles on it, falling back to Eevee with no GPU; `blender_render.py`,
`settings.py` / `settings.example.json` (`"renderer": "auto"`), `run.py`,
`tools/story_render.py`, `make_video.py`, `setup_check.py` (new renderer
check), `README.md`, `TUTORIAL.md` and `bounce/STYLE.md` (§9) change with it.
Text-only, one small push; no release or assets change.
