"""town_square: a sunny storybook town square (saved set; metadata in town_square.json). Daytime.

The park base (paths, trees, houses, lamps) with a town square built around the stage: a big fountain right behind
the actors (centre (0, -11)), market stalls on both sides, street lanterns, flower beds and the mayor's gold-roofed
town hall far back. Built 2026-12-29 for storybook fables ("In this town, the mayor always has ...").
"""
import math

import proplib
import sets_school as K
from sets import Batch, mat, emit_mat


def _lib(name, x, y, yaw=0.0, scale=1.0):
    r = proplib.build(name)
    r.location = (x, y, 0.0)
    r.rotation_euler = (0, 0, math.radians(yaw))
    r.scale = (scale, scale, scale)
    return r


def build(rng, lk):
    K.park(rng, lk)
    B = Batch("ts_plaza")
    stone, stone2 = mat("ts_stone", "#d6cbb8", 0.8), mat("ts_stone2", "#c4b8a2", 0.8)
    for i in range(-9, 10):                       # cobbled plaza in two tones behind and around the stage
        for j in range(-8, 2):
            B.box((i * 3.0, -6.0 + j * 3.0, 0.03), (2.9, 2.9, 0.06), stone if (i + j) % 2 else stone2)
    # town hall far back: walls, columns, gold roof, clock
    wall, col = mat("ts_hall", "#f1e4c8", 0.7), mat("ts_col", "#ffffff", 0.5)
    gold = mat("ts_gold", "#f5b301", 0.3)
    B.box((0, -40.0, 7.0), (30.0, 10.0, 14.0), wall)
    for x in range(-12, 13, 4):
        B.box((x, -34.6, 6.0), (1.2, 1.2, 12.0), col)
    B.cone((0, -40.0, 14.0), 17.0, 2.0, 6.0, gold, sides=4, rot=math.pi / 4)
    B.box((0, -34.8, 15.5), (3.4, 0.4, 3.4), col)
    B.box((0, -34.5, 9.5), (4.0, 0.4, 5.0), mat("ts_door", "#7c4a1e", 0.6))
    # colourful house fronts on both sides of the square
    cols = ("#fca5a5", "#93c5fd", "#fde68a", "#a7f3d0", "#f9a8d4", "#c4b5fd")
    roof = mat("ts_roof", "#b45309", 0.7)
    win = emit_mat("ts_win", "#fff3c4", 0.6)
    for side in (-1, 1):
        for k in range(3):
            x = side * (24.0 + k * 9.0)
            y = -22.0 + k * 3.0
            c = mat("ts_house%d%d" % (side + 1, k), cols[(k + (3 if side > 0 else 0)) % 6], 0.7)
            B.box((x, y, 5.0), (8.0, 7.0, 10.0), c)
            B.cone((x, y, 10.0), 6.0, 0.5, 4.0, roof, sides=4, rot=math.pi / 4)
            for dx in (-2.0, 2.0):
                B.box((x + dx, y + 3.55, 6.5), (1.6, 0.1, 1.8), win)
            B.box((x, y + 3.55, 1.8), (1.8, 0.1, 3.6), mat("ts_hdoor", "#7c4a1e", 0.6))
    B.build()
    _lib("fountain", 0.0, -11.0, 0, 1.3)
    _lib("market_stall", -13.0, -8.0, 25, 1.0)
    _lib("market_stall", 13.5, -8.5, -25, 1.0)
    _lib("flower_bed", -6.5, -16.0, 0, 1.0)
    _lib("flower_bed", 6.5, -16.0, 0, 1.0)
    for x in (-18.0, 18.0):
        _lib("lantern_post", x, -4.0, 0, 1.2)
