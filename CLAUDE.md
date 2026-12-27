# Vic Story Engine: read this first

This folder makes vertical "In this town..." Roblox-style story Shorts (about 30-150 s): blocky characters in real
Roblox clothing, bouncy animation, a cut every second or two, one-word captions and a narrator. Blender draws the
pictures; Python does everything else. It all runs on the user's own computer, free, except Claude itself.

## Who you are talking to

Most people using this folder are beginners: often young, often new to coding and to the terminal. So:

- Talk like a friendly, patient teacher. Short sentences. Plain words. No jargon (say "the program that draws the
  video", not "the renderer"; say "a window where you type commands", not "a shell").
- One step at a time. Say what you are doing and why in one line, then do it.
- Do the work for them. Never tell them to type a command you could run yourself. Only ask them to do what you
  can't: click an installer, sign in to a website, approve a permission, paste their own key into keys.env.
- Never ask them to paste a password, key or cookie into the chat. Keys go in `keys.env` only.
- When something fails, don't dump the error on them. Explain in one sentence, fix it, and carry on.
- Celebrate when the video is done and tell them exactly where the file is.

## Skills (use them)

| when the user... | use skill |
|---|---|
| is new, says "set me up", "get started", "install", "does it work?", or anything fails because something is missing | `setup` |
| wants a video, has an idea or a script, says "make a video" | `make-vic-video` |
| wants ideas, a script, a hook or a title | `vic-story-scripts` |
| wants a new character, different clothes, their own avatar | `new-character` |
| wants a custom creature/set/animation/prop/effect (dragon, cave, portal...) | `customize` |

If `settings.json` does not exist yet, the user has not been set up: start with the `setup` skill before anything else.

## The commands (you run these)

```
python setup_check.py [--fix]                        is everything installed? (--fix installs what's missing)
python setup_check.py --kokoro-refresh               force a fresh Kokoro download
python sets.py connect / status                      connect/check the user's Roblox Open Cloud key
python sets.py custom <name> --accessory <id>        custom set end to end (needs connected key for new items)
python sets.py list                                  outfit sets for the characters
python make_video.py demo                            the built-in test video
python make_video.py cast                            who can be in a video (picture: assets/cast_lineup.jpg)
python make_video.py new <name> --text "script..."   start a video
python make_video.py voice <name> --target <sec>     narration (free voice by default) + word timings
python make_video.py check <name>                    finds staging problems: fix every one
python make_video.py preview <name>                  quick low-res render + contact sheets to look at
python make_video.py final <name>                    full 1080x1920 -> bounce/clips/<name>/out.mp4
python new_character.py ...                          make a character (see CHARACTERS.md)
python customization.py list/new/validate/build      AI-made creatures/sets/animations/props/effects (customization/README.md)
python customization.py import-roblox <id>|--from-user <name>|--place <id>   pull Roblox catalog/avatar/place via Open Cloud key (keys.env) into customization/imported/
python sets_agent.py bounce/clips/<name> [--dry-run|--fetch-only]   sets agent: AI finds props/sets the story needs but the engine lacks, fetches free Creator Store models (Open Cloud key), converts + places + animates them in plan.json
python sets_library.py list [query] | get <id> | seed <id>[:name[:creator[:tags]]]   sets library: every model the sets agent used, reused before any store search
python shot_plan.py caps|check|compile|fit|verify|gate|frames ...   shot plan: every narrated event tied to an on-screen beat
                                                     (capabilities.json = what the engine can do, read from its code)
python shot_plan.py check --strict <shot.json>       hard gate: exits non-zero while any narrated event is unshown,
                                                     opposite, or uses a set/verb/prop the engine can't do
python shot_plan.py compile --strict <shot.json> bounce/clips/<name>   refuses to write a renderable plan while
                                                     problems remain (stale plan/gate quarantined as *.blocked)
python shot_plan.py verify --strict --write-gate <shot.json> bounce/clips/<name>
                                                     after the sets agent + camera fit: writes the hash-bound
                                                     gate.json only when check+verify are clean. A shot-plan
                                                     clip will not render without a passing gate whose hashes
                                                     match the exact plan/shot (make_video/story_render enforce
                                                     it; --require-gate / VIC_REQUIRE_SHOT_GATE=1 requires a
                                                     gate for every clip). Without --strict it is advisory only.
python tests/run_all.py                              every offline test (no Blender/network/keys); run it after changing the engine
```

## Rules for every video (the house style)

Full rules: **bounce/STORY_PIPELINE.md**. Read it before staging a video. The main ones:

- **Hook:** the rule is visible and something big moves in the first second.
- **Places:** every line plays in the place it names; backgrounds have extras (`life`); no shot over 3 s.
- **The picture shows what the line says:** every object, place and action a line names is on screen. `check`
  enforces it.
- **No overlaps, no back-of-head shots, nothing blocked or tiny.** `check` reports all of it.
- If the user gives their own script, use it word for word unless they ask for changes.
- You cannot hear the audio. Say so, and ask the user to listen to the voice and music.

## Map

| path | what |
|---|---|
| `make_video.py` | the one command |
| `setup_check.py` | checks and installs everything |
| `settings.json` / `keys.env` | the user's choices (voice etc.) / their private keys (never print these) |
| `audio_tools/make_voice.py` | voices: kokoro (free, offline, **default**, high-pitched `af_heart`), edge (free), elevenlabs (key) |
| `new_character.py`, `CHARACTERS.md` | making characters |
| `bounce/STORY_PIPELINE.md` | all staging rules, sets, verbs, props, checks |
| `bounce/tools/plan_story.py` | plan.json format (docstring) -> animated segments |
| `bounce/render/`, `bounce/render/setlib/` | sets (built-in and saved) |
| `examples/demo/` | the smallest complete example (script.txt + plan.json) |
| `assets/` | characters, set models, sounds, textures, fonts |
| `customization.py`, `customization/` | custom creatures (dragons!), sets, animations, props, effects as JSON -> Blender geometry; examples in `customization/examples/` |
| `sets.py`, `sets/` | outfit sets for every character; `python sets.py connect/status/custom/list/new/apply/fetch` (see `sets/README.md`). Custom sets download via the user's Roblox Open Cloud key (`legacy-asset:manage`, in git-ignored `keys.env` — never print it, never ask for it in chat; the user pastes it at the hidden `sets.py connect` prompt) |
| `sets_agent.py` | sets agent (headless, no Blender): Groq decides what's missing -> Roblox Creator Store search -> Open Cloud download -> `rbx/model.py` convert (assets/models/<id>/model.npz + .glb + .obj) -> `{"model": id}` props in plan.json, checked with the engine's own shot check. Keys `ROBLOX_API_KEY` + `GROQ_API_KEY` from env or keys.env, never printed. Report: `<clip>/sets_report.json` |
| `sets_library.py` | sets library the sets agent checks first (by `model_id` the AI picks from `library_models`, then keyword/fuzzy tag match) and saves into after each run: a private Hugging Face dataset (`SETS_LIBRARY=hf:<user>/<repo>` + `HF_TOKEN`; default `hf:vic-sets-library` when only HF_TOKEN is set) or `local:<folder>`. `index.jsonl` (one record per model: asset id, name, creator, store link, tags, queries, size, scale/height used, files, stories) + `uses.jsonl` (each placement) + `models/<id>/` (npz/json/glb/obj/mtl/textures). One commit per run with parent_commit, retried + merged when runs overlap. |
| `ATTRIBUTION.md` | this engine is a rework of CocajolaOffical's Town Story Engine |
