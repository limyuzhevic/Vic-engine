# Customization — AI makes creatures, sets, animations, props, effects

Everything custom is one JSON file. The AI writes the JSON, Blender builds real chunky
Roblox-style geometry from it. No downloads, no external models.

## Commands
```
python customization.py list
python customization.py new creature my_dragon
python customization.py validate customization/examples/dragon.json
python customization.py build customization/examples/dragon.json --render /tmp/dragon.png
python customization.py build customization/examples/dragon.json --anim customization/examples/dragon_flap.json
```
`build` writes a `.blend` next to the spec (open it, or append its root object into a scene).

## Spec format (see schema.json)
- `kind`: creature | set | animation | prop | effect
- `parts[]`: `name`, `shape` (box/sphere/cylinder/cone/torus), `pos` [x,y,z] studs
  (front faces **+y**, base at **z=0**), `size` [x,y,z], `color` #rrggbb,
  optional `rot` degrees, `emit` glow, `rough`, and `pivot` [x,y,z] — a hinge:
  animation tracks targeting that part rotate around the pivot (wings, doors, jaws).
- `animation`: `fps`, `loop`, `tracks[]` = {target (part/pivot name), property
  (location/rotation_euler/scale), keys [[frame,[x,y,z]],...]}. Rotation keys are degrees.
  A standalone `kind:"animation"` file applies to a creature/prop via `--anim`.
- `effect`: style sparkles/fire/smoke/portal/rain/confetti, count, colors, spread,
  height, rise, size, seed, optional point `light`. Particles are keyframed emissive
  spheres — cheap in Cycles, no simulation.
- `set`: parts + optional `sun` {energy, rot}.

## Examples
`examples/dragon.json` (creature, wings on pivots, embedded flap animation),
`dragon_flap.json` (standalone animation), `dragon_cave.json` (set),
`treasure_chest.json` (prop), `magic_portal.json` (effect).

## AI recipe
1. Copy the closest example. 2. Change parts/colors/sizes — keep names unique,
   pivots on anything that hinges. 3. `validate`, fix errors. 4. `build --render`
   and LOOK at the picture. 5. Iterate until it reads clearly at phone size.

## Import from Roblox (Open Cloud)
Needs the connected Open Cloud key (`python sets.py connect`, legacy-asset:manage,
stored only in keys.env, never printed). Downloads cache in `assets/cache/`
(git-ignored); imported specs land in `customization/imported/` (git-ignored).
```
python customization.py import-roblox 5919566275 --kind prop   # catalog asset -> prop/creature/set/character
python customization.py import-roblox --from-user builderman   # avatar -> character (R6 + worn items)
python customization.py import-roblox --place 123456789        # place -> set
python customization.py build customization/imported/builderman.json --render /tmp/b.png
```
Real .rbxm parts become spec parts (size/pos/color/rotation, neon -> emit);
mesh parts become bounding boxes with `mesh_asset_id` kept for later swap-in.
Clothing/image assets import as a placeholder box + roblox metadata.
