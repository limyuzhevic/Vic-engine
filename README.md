# Vic Story Engine

> A rework of the Town Story Engine by CocajolaOffical — see [ATTRIBUTION.md](ATTRIBUTION.md).
> Blender 5.3.1 with GPU rendering (Cycles) when a graphics card is available and Eevee
> as the fallback, Kokoro offline voice (high-pitched `af_heart`), and outfit sets in `sets/`.

Make **"In this town..."** story videos: the vertical Roblox-style Shorts where a weird rule runs a whole town.
Blocky characters in real Roblox clothing, bouncy animation, a narrator, one-word captions, fast cuts. You
describe the idea; **Claude writes it, stages it, voices it and renders it** on your own computer.

![The 33 characters that come with it](assets/cast_lineup.jpg)

**Cost:** everything is free except Claude. You need a **Claude Pro plan** (or higher) to use Claude Code. Voices,
music, Blender and all the tools are free.

---

## Start here (about 15 minutes, no coding)

New to all of this? **[TUTORIAL.md](TUTORIAL.md)** walks through every click, with what you'll see at each step.

### 1. Get Claude

1. Get a Claude plan at **https://claude.ai** (Pro or higher includes Claude Code).
2. Install the **Claude desktop app**: **https://claude.ai/download**, and sign in.

### 2. Get this folder

1. On this GitHub page, click the green **Code** button, then **Download ZIP**.
2. Open your Downloads, right-click the ZIP, click **Extract All**, and put it somewhere easy, like your Desktop.

### 3. Open it in Claude

1. In the Claude app, click **Code** (top left).
2. Choose this folder (the one with `README.md` in it) as your project folder.
3. Type: **`set me up`** and press Enter.

Claude checks your computer and installs what's missing: Python packages, FFmpeg (glues picture and sound
together) and **Blender** (the free 3D program that draws the video). It explains each step and tells you if you
need to click anything. Then it makes a short **test video** so you know it all works.

### 4. Make videos

Just talk to Claude:

- *"Make a video: in this town, every time you lie, your nose grows."*
- *"Give me 3 video ideas."*
- *"Here's my script: ..."* (it uses your words exactly)
- *"Make a new character: a gym coach with a beard."*

Your finished video appears at `bounce/clips/<name>/out.mp4` (1080x1920, ready for Shorts / TikTok / Reels).

---

## Free vs paid options

| part | free option (default) | other options |
|---|---|---|
| the brain (script, staging) | (needs Claude Pro) | Claude API key also works in Claude Code |
| voice | **Kokoro** (default): free, offline, runs on your PC — high-pitched `af_heart` at 1.15x speed, verified on every run | **Microsoft voices** via edge-tts: free, no account · **ElevenLabs**: best quality, free plan ~10 min/month, then paid |
| music | a soft background bed is made for you | drop any instrumental in `audio/music.mp3` (free: YouTube Audio Library, pixabay.com/music) |
| drawing the video | **Blender** (free) — GPU (Cycles) when one is found, Eevee otherwise | force one with `"renderer": "eevee"` / `"cycles"` / `"cycles-gpu"` in `settings.json`, or `--renderer` per render |
| characters | 33 included; mix and match into new ones | any Roblox item with a free Roblox Open Cloud API key ([CHARACTERS.md](CHARACTERS.md)) |
| outfits (sets) | every character has a set in `sets/` — hair, hat, shirt, pants and more | connect your Open Cloud key (`python sets.py connect`) and make **custom sets** from any Roblox item: `python sets.py custom <name> --accessory <id>` (see [sets/README.md](sets/README.md)) |

Change the voice in `settings.json` (Claude can do it for you: *"use a girl's voice"*, *"switch to Kokoro"*). Kokoro is checked on every run and re-downloaded if it is missing or damaged; `python setup_check.py --kokoro-refresh` (or `python audio_tools/make_voice.py --kokoro-refresh`) forces a fresh download.
Keys you add (ElevenLabs, Roblox Open Cloud) go in `keys.env`, which never leaves your computer and is git-ignored.

**This project never asks for your Roblox password or browser cookie.** If any tool asks for your `.ROBLOSECURITY`
cookie, don't give it: that's how accounts get stolen.

## What your computer needs

- Windows 10/11 or a Mac (Linux works too). Tested on Windows 11.
- About 3 GB free space (Blender + this folder + renders).
- Any normal computer works; a graphics card makes rendering much faster. The renderer is `auto` by default:
  if Blender can see a GPU (NVIDIA CUDA/Optix, AMD HIP, Apple Metal, Intel oneAPI) it renders with Cycles on
  that GPU, otherwise it falls back to Eevee — so the same project works on a gaming PC, a Colab T4, and a
  laptop with no GPU at all. A 60-second video takes roughly 5-30 minutes to render in full quality on a GPU,
  and much longer in Eevee on a machine with no GPU. `python setup_check.py` tells you which renderer it will use.
- Internet for the free voice (or use the offline Kokoro voice).

## For the curious: doing it by hand

Claude runs these for you, but you can too:

```
python setup_check.py --fix                         install / check everything
python setup_check.py --kokoro-refresh              force a fresh Kokoro download
python sets.py connect                              connect your Roblox Open Cloud key (custom sets)
python sets.py custom my_look --from-user SomeName   make a custom set end to end
python sets.py list                                 see the outfit sets (sets/README.md)
python make_video.py demo                           test video -> bounce/clips/demo/out.mp4
python make_video.py new my_video --text "In this town, ..."
# write bounce/clips/my_video/plan.json  (format: top of bounce/tools/plan_story.py; example: examples/demo)
python make_video.py voice my_video --target 30     narration + word timings
python make_video.py check my_video                 fix every problem it lists
python make_video.py preview my_video               quick look
python make_video.py final my_video                 full quality
```

How it works: `plan.json` says, for each sentence, where it happens, who stands where and what they do on which
word. The engine animates it with spring physics, picks camera shots, adds extras, footsteps and effects, and
Blender renders it. Details: [bounce/STORY_PIPELINE.md](bounce/STORY_PIPELINE.md).

## Problems?

Tell Claude what happened (*"it says Blender was not found"*). The `setup` skill knows the usual fixes. Or run
`python setup_check.py` and read the `[MISSING]` lines.

## What's new in Vic Story Engine

- **Faster finishing, same picture:** after Blender, each frame is now graded, captioned and turned into its contact-sheet tile in one pass on every CPU core (it used to be read and written three times, with the captions done one frame at a time). The frames come out pixel-for-pixel the same, and the final encode (x264 `faster`, CRF 16.5) is a touch closer to them than before while taking less time; on a 38 s Short this step went from about 12 minutes to about 4½ on a small 2-core machine. The sound mix runs at the same time, `make_video.py check` uses 20-40 % less time (the animation springs are no longer re-simulated when nothing changed), the voice is aligned once instead of twice, and story segments skip the critic's curve plot.
- **Sturdier runs:** a Blender crash on a segment is retried once; a segment that comes back a few frames short no longer cuts the video off there (the nearest frame is held, with a warning); `check` names a beat that crashes and keeps checking the others; downloads of the assets and the Kokoro voice retry when the connection drops; with no word aligner installed the voice still gets even word timings.
- **Tests:** `python tests/run_all.py` runs every offline test (no Blender, network or keys needed), including an end-to-end render with a stand-in for Blender.
- **GPU rendering:** the renderer is `auto` by default — Cycles on a GPU when one is found (CUDA/Optix, HIP, Metal, oneAPI), Eevee when there is none, so the same project runs fast on a GPU machine or a Colab T4 and still works on a laptop with no GPU. Force it with `"renderer": "eevee" | "cycles" | "cycles-gpu"` in `settings.json`, `--renderer` on `run.py` / `story_render.py` / `make_video.py`, or the `VIC_RENDERER` environment variable. `setup_check.py` reports the detected GPU and the effective renderer. The Cycles path uses denoising and the same compositor bloom/grade as Eevee, so the Vic look carries over.
- **Look:** brighter Vic look for Eevee (Blender 5.3.1), crisper preview shadows, bigger captions, new `vic` colour grade, one render job at a time so 6 GB machines don't run out of memory.
- **Voice:** Kokoro is the default and is verified on every run; the narrator is the high-pitched `af_heart` voice at 1.15x speed.
- **Sets + custom sets:** `sets/` holds an outfit set for every bundled character. Connect a free Roblox Open Cloud API key (`python sets.py connect` — hidden prompt, checked with Roblox, saved only in git-ignored `keys.env`) and `python sets.py custom <name> --accessory <id>` / `--from-user <RobloxName>` / `--like <set>` makes a custom set end to end: saved, downloaded via Open Cloud, applied to the character, and built. `python sets.py status` checks the connection.
- **Assets:** the binary assets (pictures, sounds, models — 597 files) ship as `assets.zip` in the GitHub Release `v0.1.0-assets`. On a fresh clone, run `python setup_check.py --fetch-assets` to download it (about 109 MB, once), check its SHA-256, and unpack it into `assets/`. That zip also carries the large animation file `assets/anims/r15.json`, which is too big to push to GitHub as a single file through the connector.

## License

The code and docs are MIT licensed (see [LICENSE](LICENSE)): use them, change them, make money with your videos.
Included third-party assets keep their own terms: Roblox avatar items and models belong to Roblox and their
creators (bundled so the tool works out of the box; use them under Roblox's terms); sound effects are from Kenney
(CC0) and BigSoundBank (free, don't resell the raw sounds), see `assets/sfx/LICENSES.md`; ground textures are
ambientCG (CC0); fonts Fredoka and Montserrat are SIL Open Font License. Not affiliated with Roblox.

## 💬 Join the Discord

Come hang out in **VicMod** — announcements, leaks/teasers, video ideas, showcase, help, and updates for Vic Engine, Vic Engine Light and VicX:

**https://discord.gg/Vt2Gv4EPs**

## Customization 🐉
AI can make custom creatures (dragons!), sets, animations, props and effects as JSON — Blender builds them.
`python customization.py list` · `python customization.py build customization/examples/dragon.json --render dragon.png`
Pull real Roblox stuff via Open Cloud: `python customization.py import-roblox <catalog id>` · `--from-user <name>` · `--place <id>`
See [customization/README.md](customization/README.md).
