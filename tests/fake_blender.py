#!/usr/bin/env python3
"""Stand-in for Blender in the offline tests: `fake_blender.py -b --python <script> -- <bake.json> <outdir> ...`
writes one PNG per baked frame (a colour that changes with the frame + the camera position, so frames differ) and
prints RENDERED like bounce/render/blender_render.py. FAKE_BLENDER_FAIL_ONCE=<file>: the first call that finds
that file missing creates it and fails (tests run.py's retry)."""
import json
import os
import sys

import cv2
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
bake, out = argv[0], argv[1]
res = argv[argv.index("--res") + 1] if "--res" in argv else "540x960"
W, H = (int(v) for v in res.split("x"))
flag = os.environ.get("FAKE_BLENDER_FAIL_ONCE")
if flag and not os.path.exists(flag):
    open(flag, "w").write("failed once")
    print("fake blender: simulated crash", flush=True)
    sys.exit(3)
data = json.load(open(bake))
os.makedirs(out, exist_ok=True)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
for i, fr in enumerate(data["frames"]):
    c = fr["cam"]["pos"]
    img = np.zeros((H, W, 4), np.uint8)
    img[..., 0] = (xx / W * 200 + i * 3) % 255
    img[..., 1] = (yy / H * 200 + abs(c[0]) * 10) % 255
    img[..., 2] = (90 + 40 * np.sin((xx + yy) / 37.0 + i / 5.0)).astype(np.uint8)
    img[..., 3] = 255
    cv2.imwrite(os.path.join(out, "%04d.png" % (i + 1)), img)
print("RENDERED 1 %d -> %s" % (len(data["frames"]), out), flush=True)
