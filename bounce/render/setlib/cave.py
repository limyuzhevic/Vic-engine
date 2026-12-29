"""cave: a hidden underground grotto, warm and magical, never scary (saved set; metadata in cave.json).

Rock walls behind and beside the actors, glowing crystal clusters, warm lanterns on the walls, a shaft of daylight
from a hole far above, a stone pedestal with the glowing treasure at the back (centre (0, -9)) and a carpet of glowing
mushrooms/flowers. Built 2026-12-29 for storybook fables (the hero finds a secret place under the town).
"""
import math

import proplib
import sets as S
from sets import Batch, mat, emit_mat, plane, cutaway, _noise_mat

X0, X1, Y0, Y1, H = -18.0, 18.0, -14.0, 12.0, 16.0


def _lib(name, x, y, yaw=0.0, scale=1.0, z=0.0):
    r = proplib.build(name)
    r.location = (x, y, z)
    r.rotation_euler = (0, 0, math.radians(yaw))
    r.scale = (scale, scale, scale)
    return r


def build(rng, lk):
    try:
        floor = _noise_mat("cv_floor", "#8a7a66", "#7a6a58", scale=8.0, rough=0.85, bump=0.25)
        rock = _noise_mat("cv_rock", "#8d7b6a", "#a08b76", scale=4.0, rough=0.9, bump=0.4)
    except Exception:
        floor, rock = mat("cv_floor", "#8a7a66", 0.85), mat("cv_rock", "#8d7b6a", 0.9)
    plane("cv_floor", X0 - 30, Y0 - 30, X1 + 30, Y1 + 30, 0.0, floor)
    rock2 = mat("cv_rock2", "#7b6a5a", 0.9)
    # back wall: lumpy stacked rocks
    B = Batch("cv_back")
    for i in range(-9, 10):
        for k in range(5):
            w, h = rng.uniform(3.0, 4.6), rng.uniform(2.8, 4.2)
            B.box((i * 2.0 + rng.uniform(-0.4, 0.4), Y0 - 1.0 + rng.uniform(-0.8, 0.8), k * 3.3 + h / 2),
                  (w, rng.uniform(2.0, 3.4), h), rock if (i + k) % 3 else rock2, yaw=rng.uniform(-12, 12))
    B.build()
    for side, x in ((1, X0), (-1, X1)):          # side walls (cut away when the camera is outside them)
        W = Batch("cv_side%d" % side)
        for j in range(-7, 7):
            for k in range(5):
                h = rng.uniform(2.8, 4.2)
                W.box((x - side * rng.uniform(0.0, 1.2), j * 2.0, k * 3.3 + h / 2), (rng.uniform(2.0, 3.2), 3.6, h),
                      rock if (j + k) % 3 else rock2, yaw=rng.uniform(-12, 12))
        cutaway(W.build(), (x, 0, 0), (side, 0, 0))
    C = Batch("cv_ceiling")                       # ceiling with a hole for a shaft of daylight
    for i in range(-10, 11):
        for j in range(-8, 7):
            if abs(i * 2.0) < 3.0 and abs(j * 2.0 + 6.0) < 3.0:
                continue
            C.box((i * 2.0, j * 2.0, H + rng.uniform(-0.6, 0.6)), (2.2, 2.2, 1.2), rock2)
    for _ in range(14):                           # rounded stalactites (rock, not teeth: short and blunt)
        C.cone((rng.uniform(X0 + 2, X1 - 2), rng.uniform(Y0 + 1, -4.0), H - 1.6), 0.9, 0.35, 1.6, rock2, sides=7)
    cutaway(C.build(shadows=False), (0, 0, H), (0, 0, -1))
    # glowing crystals, lanterns, glowing moss + flowers, the treasure on its pedestal
    for (x, y, s) in ((-14.0, -11.0, 1.4), (14.0, -10.5, 1.5), (-9.0, -12.0, 1.0), (10.0, -12.2, 1.1), (-15.5, -3.0, 1.0),
                      (15.5, -2.0, 1.0)):
        _lib("crystal_cluster", x, y, rng.uniform(0, 360), s)
    _lib("magic_seed", 0.0, -9.0, 0, 1.4)
    G = Batch("cv_glow")
    moss = emit_mat("cv_moss", "#86efac", 0.8)
    for _ in range(40):
        x, y = rng.uniform(X0 + 1, X1 - 1), rng.uniform(Y0 + 1, -5.0)
        G.box((x, y, 0.08), (rng.uniform(0.4, 1.0), rng.uniform(0.4, 1.0), 0.16), moss)
    G.build()
    for x in (-7.0, 7.0):
        _lib("lantern", x, Y0 + 0.2, 0, 1.6, z=6.5)
        S.point((x, Y0 + 1.5, 7.0), "#ffd08a", 700.0, 0.8)
    for (x, y) in ((-11.0, -6.0), (11.0, -6.5)):
        S.point((x, y, 2.5), "#c4b5fd", 260.0, 1.2)          # crystal glow
    S.point((0.0, -9.0, 3.5), "#fde68a", 500.0, 0.8)          # the treasure's glow
    try:                                                      # the daylight shaft from the hole + warm front fill
        import sets_school as K
        K.area_light((0.0, -6.0, H + 4.0), (5.0, 5.0), 2400.0, "#fff4d6", shadow=True, square=True)
        K.area_light((0.0, 6.0, H - 2.0), (14.0, 10.0), 420.0, "#ffe9c7", shadow=False, square=True)
    except Exception:
        pass
    S.point((0.0, 8.0, 7.0), "#fff1dc", 260.0, 2.0)
