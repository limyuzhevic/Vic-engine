# Attribution

Vic Story Engine is a rework of the **Town Story Engine** by
[CocajolaOffical](https://github.com/CocajolaOffical/town-story-engine)
(https://github.com/CocajolaOffical/town-story-engine), used under its MIT
license (see `LICENSE`, which carries both copyright lines: limyuzhevic's and
the Town Story Engine contributors').

What changed in this rework (Vic Story Engine, 2026-12-13):

- Renamed/rebranded to Vic Story Engine (`limyuzhevic/Vic-engine`).
- Visual revamp: brighter Vic look (Eevee, Blender 5.3.1), crisper preview
  shadows, bigger captions, one render job at a time, new `vic` colour grade.
- Kokoro offline voice is now the default and is verified on every run
  (re-downloaded only if missing or damaged; `--kokoro-refresh` forces a
  fresh download). Default narrator is the high-pitched Kokoro voice
  `af_heart` at 1.15x speed.
- New `sets/` folder: outfit sets for all bundled characters, plus a CLI
  (`sets.py`) so the AI can make new sets from Roblox catalog accessories
  with a free Roblox API key.
- Binary assets (pictures, sounds, models) ship as `assets.zip` in the
  GitHub Release `v0.1.0-assets`; `setup_check.py --fetch-assets`
  downloads it, checks its SHA-256, and unpacks it on first setup.

The original engine's third-party assets keep their own terms (see the
License section in `README.md`): Roblox avatar items belong to Roblox and
their creators; sound effects are Kenney (CC0) and BigSoundBank; ground
textures are ambientCG (CC0); fonts Fredoka and Montserrat are SIL OFL.
Vic Story Engine is not affiliated with Roblox.
