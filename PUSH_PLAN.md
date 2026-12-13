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
- File: `assets.zip` — 596 files under `assets/` (256 `.bin`, 157 `.png`,
  141 `.wav`, 32 `.npz`, 7 `.jpg`, 3 `.ttf`), 125,276,095 B unpacked
  (~119.5 MiB), 111,746,756 B zipped (106.6 MiB)
- SHA-256: `dca2827f9990b5879f0d23cc7df7040797bddf5ccd72f51f40a06c797b47f049`
  (also in `assets.sha256` at the repo root)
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
