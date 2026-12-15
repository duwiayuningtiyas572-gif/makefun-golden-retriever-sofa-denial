#!/usr/bin/env python3
"""It Exploded. I Supervised.

A stdlib-only editorial cartoon renderer. Draws a proud golden retriever
sitting on the exploded stuffing of a sofa cushion, denying everything.
Rendered at 2x supersampling with a hand-written rasterizer, downsampled,
and encoded as PNG with zlib. Deterministic: same bytes on every run.
"""
import math
import os
import random
import struct
import zlib

S = 2                 # supersampling factor
W = H = 1024          # final size
SW = SH = W * S       # working size

INK = (38, 32, 40)
CREAM = (250, 238, 214)
WALL = (246, 231, 199)
WALL_SH = (236, 216, 178)
FLOOR = (146, 96, 58)
FLOOR_D = (118, 74, 42)
FLOOR_L = (170, 116, 72)
TEAL = (18, 128, 132)
TEAL_D = (12, 96, 104)
TEAL_L = (44, 158, 160)
TEAL_XD = (9, 72, 80)
GOLD = (232, 168, 62)
GOLD_D = (196, 128, 40)
GOLD_XD = (160, 100, 34)
CREAM_FUR = (252, 240, 210)
FLUFF = (255, 252, 246)
FLUFF_SH = (216, 224, 232)
RED = (208, 48, 52)
RED_D = (164, 34, 42)
TAG = (246, 196, 64)
PINK = (238, 150, 140)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def span(self, y, x0, x1, c):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(c) * n

    def rect(self, x, y, w, h, c):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        if rot == 0.0:
            y0 = int((cy - ry) * S)
            y1 = int((cy + ry) * S)
            for yy in range(y0, y1 + 1):
                dy = (yy / S - cy) / ry
                if abs(dy) >= 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                self.span(yy, int((cx - dx) * S), int((cx + dx) * S), c)
        else:
            ca, sa = math.cos(rot), math.sin(rot)
            ext = math.hypot(rx, ry)
            y0 = int((cy - ext) * S)
            y1 = int((cy + ext) * S)
            x0 = int((cx - ext) * S)
            x1 = int((cx + ext) * S)
            for yy in range(max(0, y0), min(SH - 1, y1) + 1):
                py = yy / S - cy
                run = None
                for xx in range(max(0, x0), min(SW - 1, x1) + 1):
                    pxv = xx / S - cx
                    u = (pxv * ca + py * sa) / rx
                    v = (-pxv * sa + py * ca) / ry
                    inside = u * u + v * v <= 1
                    if inside and run is None:
                        run = xx
                    elif not inside and run is not None:
                        self.span(yy, run, xx - 1, c)
                        run = None
                if run is not None:
                    self.span(yy, run, x1, c)

    def polygon(self, pts, c):
        ys = [p[1] for p in pts]
        y0 = int(min(ys) * S)
        y1 = int(max(ys) * S)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            y = yy / S
            xs = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    xs.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * S), int(xs[i + 1] * S), c)

    def line(self, pts, width, c, closed=False):
        r = width / 2
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            x_a, y_a = seq[i]
            x_b, y_b = seq[i + 1]
            steps = max(1, int(math.hypot(x_b - x_a, y_b - y_a) / max(1.0, r * 0.55)))
            for k in range(steps + 1):
                t = k / steps
                self.ellipse(x_a + (x_b - x_a) * t, y_a + (y_b - y_a) * t, r, r, c)

    def rrect(self, x, y, w, h, r, c):
        self.rect(x + r, y, w - 2 * r, h, c)
        self.rect(x, y + r, w, h - 2 * r, c)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, c)

    # ---- outlined helpers ----
    def ell_o(self, cx, cy, rx, ry, c, ow=5, rot=0.0):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, c, rot)

    def poly_o(self, pts, c, ow=5):
        self.polygon(pts, c)
        self.line(pts, ow * 1.7, INK, closed=True)

    def rrect_o(self, x, y, w, h, r, c, ow=5):
        self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, INK)
        self.rrect(x, y, w, h, r, c)


def arc_pts(cx, cy, rx, ry, a0, a1, n=40):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
             cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def bez(p0, p1, p2, p3, n=36):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def puff(cv, cx, cy, r, ow=4):
    """One cushion-stuffing puff: clustered lobes, ink outline, soft shade."""
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.16, 0.68),
             (-0.3, -0.42, 0.62), (0.34, -0.4, 0.6), (0, 0.34, 0.7)]
    for dx, dy, k in lobes:
        cv.ellipse(cx + dx * r, cy + dy * r + ow * 0.7, r * k + ow, r * k * 0.82 + ow, INK)
    for dx, dy, k in lobes:
        cv.ellipse(cx + dx * r, cy + dy * r + r * 0.16, r * k, r * k * 0.82, FLUFF_SH)
    for dx, dy, k in lobes:
        cv.ellipse(cx + dx * r, cy + dy * r - r * 0.05, r * k, r * k * 0.8, FLUFF)


# ---------------------------------------------------------------- stroke font
# Glyphs as polylines in a unit box (x: 0..w, y: 0 baseline .. 1 cap height).
def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
             cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


GLYPHS = {
    "I": (0.34, [[(0.02, 1), (0.32, 1)], [(0.17, 1), (0.17, 0)], [(0.02, 0), (0.32, 0)]]),
    "t": (0.4, [[(0.2, 0.86), (0.2, 0.1), (0.3, 0.0), (0.4, 0.03)],
                [(0.02, 0.62), (0.38, 0.62)]]),
    "e": (0.52, [[(0.04, 0.34), (0.48, 0.34)] + _arc(0.26, 0.32, 0.23, 0.32, 0.15, 5.6)]),
    "x": (0.5, [[(0.03, 0.64), (0.47, 0)], [(0.47, 0.64), (0.03, 0)]]),
    "p": (0.54, [[(0.06, 0.64), (0.06, -0.34)],
                 [(0.06, 0.64), (0.3, 0.64)] + _arc(0.3, 0.32, 0.22, 0.32, 1.57, -1.57) + [(0.06, 0.0)]]),
    "l": (0.3, [[(0.15, 1), (0.15, 0.02), (0.3, 0.0)]]),
    "o": (0.56, [_arc(0.28, 0.32, 0.25, 0.32, 0, 6.283)]),
    "d": (0.56, [[(0.5, 1), (0.5, 0)],
                 _arc(0.27, 0.32, 0.24, 0.32, 0, 6.283)]),
    ".": (0.26, [[(0.13, 0.02), (0.14, 0.03)]]),
    "s": (0.5, [bez((0.46, 0.56), (0.34, 0.72), (0.06, 0.66), (0.08, 0.46), 12)
                + bez((0.08, 0.46), (0.1, 0.28), (0.44, 0.36), (0.44, 0.16), 12)
                + bez((0.44, 0.16), (0.44, -0.02), (0.08, -0.04), (0.04, 0.1), 12)]),
    "u": (0.56, [[(0.05, 0.64), (0.05, 0.16)] + _arc(0.28, 0.16, 0.23, 0.17, 3.14, 6.28)
                 + [(0.51, 0.64)], [(0.51, 0.18), (0.51, 0)]]),
    "r": (0.42, [[(0.06, 0.64), (0.06, 0)],
                 [(0.06, 0.42)] + _arc(0.2, 0.44, 0.17, 0.2, 3.14, -0.4)]),
    "v": (0.54, [[(0.02, 0.64), (0.27, 0), (0.52, 0.64)]]),
    "i": (0.28, [[(0.14, 0.64), (0.14, 0)], [(0.14, 0.86), (0.15, 0.87)]]),
    " ": (0.34, []),
}


def draw_text(cv, text, cx, baseline, cap_h, color, weight):
    widths = [GLYPHS[ch][0] for ch in text]
    total = (sum(widths) + 0.16 * (len(text) - 1)) * cap_h
    x = cx - total / 2
    for ch, w in zip(text, widths):
        for stroke in GLYPHS[ch][1]:
            pts = [(x + gx * cap_h, baseline - gy * cap_h) for gx, gy in stroke]
            if len(pts) == 1:
                pts = pts * 2
            cv.line(pts, weight, color)
        x += (w + 0.16) * cap_h


# ------------------------------------------------------------------- scene
def draw(cv):
    rng = random.Random(20261215)

    # wall + floor
    cv.rect(0, 0, W, 706, WALL)
    cv.rect(0, 0, W, 26, WALL_SH)
    for i in range(9):  # faint wallpaper dots
        for j in range(6):
            cv.ellipse(70 + i * 112 + (28 if j % 2 else 0), 66 + j * 104, 5, 5, WALL_SH)
    cv.rect(0, 700, W, 224, FLOOR)
    cv.rect(0, 694, W, 12, FLOOR_D)
    for i, y in enumerate((742, 786, 832, 880)):
        cv.line([(0, y), (W, y)], 5, FLOOR_D)
        for x in range(90 + (i * 173) % 300, W, 340):
            cv.line([(x, y - 40), (x - 14, y)], 5, FLOOR_D)
    cv.ellipse(512, 856, 400, 74, INK)
    cv.ellipse(512, 852, 394, 70, (196, 74, 66))
    cv.ellipse(512, 852, 330, 52, (214, 96, 80))
    cv.ellipse(512, 852, 258, 36, (196, 74, 66))

    # crooked picture frame (left wall) — knocked askew by the blast
    def rot_rect(cx, cy, w, h, a):
        ca, sa = math.cos(a), math.sin(a)
        return [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
                for dx, dy in ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2))]
    cv.poly_o(rot_rect(158, 196, 196, 150, 0.21), (122, 78, 44), 6)
    cv.polygon(rot_rect(158, 196, 164, 118, 0.21), (168, 214, 226))
    cv.polygon([(96, 238), (150, 176), (196, 222), (226, 196), (238, 252), (110, 262)], TEAL)
    cv.ellipse(196, 162, 20, 20, TAG)

    # (fallen lamp is drawn in the foreground, after the sofa)

    # sofa body
    cv.rrect_o(86, 386, 852, 330, 64, TEAL_D, 7)          # back
    cv.rrect(120, 412, 784, 150, 48, TEAL)                # back cushion sheen
    cv.line([(512, 420), (512, 556)], 7, TEAL_XD)
    for x in (300, 724):                                  # tuft buttons
        for y in (452, 506):
            cv.ellipse(x, y, 9, 9, TEAL_XD)
    cv.rrect_o(58, 512, 148, 238, 58, TEAL, 7)            # arms
    cv.rrect_o(818, 512, 148, 238, 58, TEAL, 7)
    cv.ellipse(132, 548, 52, 30, TEAL_L)
    cv.ellipse(892, 548, 52, 30, TEAL_L)
    cv.rrect_o(176, 606, 300, 118, 34, TEAL_L, 6)         # intact seat cushions
    cv.rrect_o(548, 606, 300, 118, 34, TEAL_L, 6)
    cv.line([(196, 640), (456, 640)], 6, TEAL)
    cv.line([(568, 640), (828, 640)], 6, TEAL)
    for x in (130, 862):                                  # legs
        cv.poly_o([(x, 742), (x + 34, 742), (x + 26, 792), (x + 6, 792)], FLOOR_D, 4)

    # split middle cushion: two torn halves peeled left / right
    # two torn halves peeled UP and outward like banana skin
    peel_l = (bez((462, 652), (352, 648), (272, 616), (248, 556), 18)
              + bez((248, 556), (240, 522), (272, 504), (312, 516), 14)
              + bez((312, 516), (388, 534), (442, 576), (468, 612), 18))
    peel_r = (bez((562, 652), (672, 648), (752, 616), (776, 556), 18)
              + bez((776, 556), (784, 522), (752, 504), (712, 516), 14)
              + bez((712, 516), (636, 534), (582, 576), (556, 612), 18))
    cv.poly_o(peel_l, TEAL_L, 6)
    cv.poly_o(peel_r, TEAL_L, 6)
    cv.line(bez((312, 516), (388, 534), (442, 576), (468, 612), 18), 10, CREAM)
    cv.line(bez((712, 516), (636, 534), (582, 576), (556, 612), 18), 10, CREAM)
    cv.line(bez((286, 572), (356, 592), (420, 616), (452, 634), 16), 6, TEAL)
    cv.line(bez((738, 572), (668, 592), (604, 616), (572, 634), 16), 6, TEAL)
    left_half = [(470, 600), (356, 606), (282, 664), (306, 724), (430, 726), (492, 660)]
    right_half = [(554, 600), (668, 606), (742, 664), (718, 724), (594, 726), (532, 660)]
    cv.poly_o(left_half, TEAL_L, 6)
    cv.poly_o(right_half, TEAL_L, 6)
    for half, sgn in ((left_half, -1), (right_half, 1)):  # torn zigzag seams
        edge = [(478 + sgn * 30 + sgn * (i % 2) * 16, 606 + i * 11) for i in range(11)]
        cv.line(edge, 9, CREAM)
        cv.line(edge, 4, INK)
    cv.line([(316, 648), (428, 606)], 7, TEAL)
    cv.line([(708, 648), (596, 606)], 7, TEAL)
    cv.line([(330, 688), (436, 664)], 6, TEAL)
    cv.line([(694, 688), (588, 664)], 6, TEAL)

    # fluff mountain (back layer) spilling over the seat
    for cx, cy, r in [(300, 700, 62), (392, 664, 74), (632, 664, 74), (724, 700, 62),
                      (452, 624, 66), (572, 624, 66), (512, 660, 84),
                      (356, 742, 58), (668, 742, 58), (512, 736, 80)]:
        puff(cv, cx, cy, r)

    # ---- the dog, enthroned ----
    # torn-cushion cape over his left shoulder (viewer right)
    cape = [(590, 462), (676, 496), (724, 584), (700, 668), (664, 626),
            (636, 686), (604, 622), (584, 540)]
    cv.poly_o(cape, TEAL, 6)
    cv.line(bez((676, 496), (716, 560), (716, 624), (700, 668), 20), 6, TEAL_XD)
    # plume tail sweeping out to viewer-left, held high and proud
    tail = (bez((424, 686), (336, 690), (272, 652), (262, 584), 22)
            + bez((262, 584), (256, 534), (292, 506), (332, 522), 18)
            + bez((332, 522), (384, 544), (412, 584), (428, 624), 18))
    cv.poly_o(tail, GOLD, 6)
    cv.line(bez((408, 656), (340, 650), (300, 618), (292, 574), 20), 7, GOLD_D)
    cv.line(bez((404, 624), (348, 604), (320, 576), (318, 546), 20), 6, CREAM_FUR)
    cv.line(bez((400, 594), (362, 570), (346, 548), (348, 528), 16), 6, CREAM_FUR)

    # body
    cv.ell_o(512, 590, 138, 150, GOLD, 7)
    cv.ellipse(452, 560, 52, 108, GOLD_D)                 # side shading
    cv.ellipse(512, 590, 138, 150, GOLD)
    cv.ell_o(512, 612, 82, 112, CREAM_FUR, 0)             # cream chest (no outline)
    for i in range(5):                                    # chest fur zigzags
        y = 548 + i * 34
        cv.line([(478, y), (512, y + 18), (546, y)], 6, (238, 216, 170))

    # ears (behind head)
    cv.ell_o(382, 356, 52, 104, GOLD_XD, 6, rot=0.32)
    cv.ell_o(642, 356, 52, 104, GOLD_XD, 6, rot=-0.32)
    cv.ellipse(388, 366, 30, 76, GOLD_D, rot=0.32)
    cv.ellipse(636, 366, 30, 76, GOLD_D, rot=-0.32)

    # head — big and dominant
    cv.ell_o(512, 336, 152, 138, GOLD, 7)
    cv.ellipse(512, 300, 128, 96, (240, 182, 82))         # forehead light
    cv.ellipse(404, 392, 44, 62, GOLD_D)                  # cheek shading
    cv.ellipse(620, 392, 44, 62, GOLD_D)
    cv.ellipse(512, 336, 152, 138, GOLD)
    cv.ellipse(512, 292, 118, 82, (240, 182, 82))

    # muzzle
    cv.ell_o(512, 416, 88, 62, CREAM_FUR, 5)
    cv.ell_o(512, 382, 44, 30, INK, 0)                    # nose
    cv.ellipse(496, 372, 15, 9, (110, 104, 118))          # nose shine
    cv.line([(512, 408), (512, 430)], 7, INK)
    # smug lopsided smirk: rises higher on viewer-right
    cv.line([(512, 428), (478, 440), (458, 438)], 8, INK)
    cv.line(bez((512, 428), (556, 458), (592, 448), (602, 416), 20), 9, INK)
    cv.line([(602, 416), (614, 402)], 8, INK)             # smirk tick
    cv.ellipse(408, 420, 20, 10, PINK)                     # smug blush
    cv.ellipse(616, 420, 20, 10, PINK)

    # eyes: heavy-lidded side-eye glancing at the viewer
    for cx, brow_y, brow_tilt in ((446, 276, 0), (578, 242, 1)):
        cv.ell_o(cx, 322, 34, 30, (255, 255, 255), 5)
        cv.ellipse(cx + 13, 328, 16, 18, INK)             # pupil slid sideways
        cv.ellipse(cx + 18, 320, 5, 6, (255, 255, 255))
        cv.polygon([(cx - 38, 300), (cx + 38, 300), (cx + 38, 312), (cx - 38, 316)], GOLD)
        cv.line([(cx - 38, 312), (cx + 38, 308)], 8, INK)  # unimpressed lid line
        if brow_tilt:
            cv.line(arc_pts(cx, brow_y + 30, 38, 30, math.pi * 1.05, math.pi * 1.95), 13, GOLD_XD)
        else:
            cv.line([(cx - 38, brow_y), (cx + 38, brow_y - 4)], 13, GOLD_XD)
    # one brow raised much higher = the denial eyebrow (viewer right done above)

    # fluff wig on top of head + fluff beard on chin (evidence, denied)
    puff(cv, 470, 196, 44)
    puff(cv, 548, 188, 50)
    puff(cv, 512, 214, 40)
    puff(cv, 424, 478, 24)
    puff(cv, 600, 478, 24)

    # collar + tag
    cv.line(arc_pts(512, 452, 104, 62, 0.25, math.pi - 0.25), 30, INK)
    cv.line(arc_pts(512, 452, 104, 62, 0.25, math.pi - 0.25), 20, RED)
    cv.ell_o(512, 528, 24, 24, TAG, 4)
    cv.ellipse(512, 528, 9, 9, GOLD_XD)

    # front legs: left planted, right raised in a casual "wasn't me" wave
    cv.ell_o(398, 700, 62, 62, GOLD, 6, rot=0.35)         # sitting haunches
    cv.ell_o(626, 700, 62, 62, GOLD, 6, rot=-0.35)
    cv.line(arc_pts(398, 700, 44, 44, 2.6, 4.4), 6, GOLD_D)
    cv.line(arc_pts(626, 700, 44, 44, -1.3, 0.5), 6, GOLD_D)
    cv.rrect_o(414, 626, 50, 112, 24, GOLD, 6)
    cv.ell_o(439, 744, 42, 25, CREAM_FUR, 5)
    for dx in (-18, 0, 18):
        cv.line([(439 + dx, 728), (439 + dx, 748)], 5, GOLD_XD)
    raised = bez((566, 636), (640, 620), (676, 566), (668, 500), 28)
    cv.line(raised, 62, INK)
    cv.line(raised, 50, GOLD)
    cv.ell_o(664, 478, 42, 46, CREAM_FUR, 6)              # raised paw, pads showing
    cv.ellipse(664, 492, 19, 15, PINK)
    for dx, dy in ((-26, -22), (0, -32), (26, -22)):
        cv.ellipse(664 + dx, 478 + dy, 10, 13, PINK)

    # front fluff drift burying the seat front + trail toward camera
    for cx, cy, r in [(330, 776, 52), (436, 792, 58), (588, 792, 58), (694, 776, 52),
                      (512, 812, 62), (262, 820, 36), (762, 820, 36)]:
        puff(cv, cx, cy, r)
    for cx, cy, r in [(420, 862, 24), (540, 878, 20), (636, 860, 16), (470, 896, 13)]:
        puff(cv, cx, cy, r, ow=3)

    for cx, cy, r in [(632, 724, 26), (512, 756, 28), (724, 790, 24)]:
        puff(cv, cx, cy, r, ow=3)
    # planted paw resting proudly on top of the drift
    cv.ell_o(439, 758, 46, 25, GOLD, 5)
    for dx in (-18, 0, 18):
        cv.line([(439 + dx, 756), (439 + dx, 766)], 5, GOLD_XD)

    # fallen floor lamp leaning in the right foreground, shade askew
    cv.line([(936, 856), (892, 596)], 15, INK)
    cv.line([(936, 856), (892, 596)], 8, (90, 70, 60))
    cv.ell_o(940, 862, 56, 14, (90, 70, 60), 4)
    shade = [(852, 500), (922, 522), (962, 632), (812, 600)]
    cv.poly_o(shade, (246, 196, 92), 6)
    cv.line([(812, 600), (962, 632)], 9, GOLD_XD)
    cv.line([(838, 552), (942, 580)], 6, GOLD_XD)
    cv.ellipse(888, 622, 18, 12, (255, 244, 200))         # exposed bulb glow
    cv.line([(888, 512), (884, 486)], 7, INK)             # bent finial

    # airborne fluff still settling
    for cx, cy, r in [(238, 330, 30), (806, 300, 34), (716, 168, 24), (300, 150, 22),
                      (868, 470, 22), (168, 500, 24), (640, 96, 17), (392, 92, 15)]:
        puff(cv, cx, cy, r, ow=3)
    for _ in range(26):                                   # tiny specks
        x, y = rng.uniform(90, 934), rng.uniform(70, 640)
        if math.hypot(x - 512, y - 360) < 210:
            continue
        cv.ellipse(x, y, rng.uniform(3, 7), rng.uniform(3, 6), FLUFF)

    # caption band
    cv.rect(0, 924, W, 100, TEAL_XD)
    cv.rect(0, 924, W, 7, TAG)
    draw_text(cv, "It exploded. I supervised.", 512, 994, 52, CREAM, 9)


def downsample(cv):
    out = bytearray(W * H * 3)
    src = cv.px
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = r0 + SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return out


def encode_png(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    cv = Canvas()
    draw(cv)
    png = encode_png(downsample(cv))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(png)


if __name__ == "__main__":
    main()
