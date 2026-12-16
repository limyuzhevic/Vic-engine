# customize — make custom creatures, sets, animations, props, effects
Use when the user wants something that doesn't exist yet: a dragon, a cave, a portal,
a new animation. Read customization/README.md, copy the closest file in
customization/examples/, edit the JSON parts (front +y, base z=0, pivots on hinges),
then run: python customization.py validate <file> && python customization.py build <file> --render /tmp/preview.png
Look at the preview picture and iterate. Never hand-edit .blend files; the JSON is the source.
To pull real Roblox stuff instead (Open Cloud key in keys.env):
`python customization.py import-roblox <catalog id> --kind prop` · `--from-user <name>` (avatar character) · `--place <id>` (set). Specs land in customization/imported/, then validate/build as above.
