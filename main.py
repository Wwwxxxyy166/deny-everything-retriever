#!/usr/bin/env python3
"""Deny Everything: a golden retriever sits proudly in an exploded sofa
cushion, white fluff everywhere, certain that nothing happened.

Pure standard library only (zlib, struct, math, os): a tiny scanline
rasterizer draws the editorial cartoon at 2x supersampling into an RGB
bytearray, downsamples to exactly 1024x1024, and writes a PNG with a
hand-rolled encoder to $MAKEFUN_OUTPUT_DIR/entry.png (default
/output/entry.png). No Pillow needed.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor (2x, downsampled at the end)
LW = LH = 1024             # logical canvas, exactly the competition size
W = H = LW * S             # internal buffer size
buf = bytearray(W * H * 3)
OUT = (74, 44, 30, 255)    # warm dark-brown outline used everywhere

_state = 1234567


def rnd(a=0.0, b=1.0):
    """Deterministic LCG so the fluff lands the same way every run."""
    global _state
    _state = (_state * 1103515245 + 12345) & 0x7FFFFFFF
    return a + (b - a) * (_state / 2147483648.0)


# ---------------------------------------------------------------- rasterizer
def span(y, x0, x1, color):
    """Fill one horizontal run [x0, x1) on internal row y, alpha-blending."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 255
    i = (y * W + x0) * 3
    n = x1 - x0
    if a >= 255:
        buf[i:i + 3 * n] = bytes((r, g, b)) * n
    elif a > 0:
        ia = 255 - a
        ra, ga, ba = r * a, g * a, b * a
        for j in range(i, i + 3 * n, 3):
            buf[j] = (ra + buf[j] * ia) // 255
            buf[j + 1] = (ga + buf[j + 1] * ia) // 255
            buf[j + 2] = (ba + buf[j + 2] * ia) // 255


def ellipse(x0, y0, x1, y1, fill, outline=None, ow=4):
    if outline is not None:
        ellipse(x0, y0, x1, y1, outline)
        ellipse(x0 + ow, y0 + ow, x1 - ow, y1 - ow, fill)
        return
    cx, cy = (x0 + x1) * 0.5 * S, (y0 + y1) * 0.5 * S
    rx, ry = (x1 - x0) * 0.5 * S, (y1 - y0) * 0.5 * S
    if rx <= 0 or ry <= 0:
        return
    for y in range(int(cy - ry), int(cy + ry) + 1):
        dy = (y + 0.5 - cy) / ry
        if dy <= -1.0 or dy >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        span(y, int(cx - dx), int(cx + dx) + 1, fill)


def circle(cx, cy, r, fill, outline=None, ow=4):
    ellipse(cx - r, cy - r, cx + r, cy + r, fill, outline, ow)


def rrect(x0, y0, x1, y1, r, fill, outline=None, ow=4):
    if outline is not None:
        rrect(x0, y0, x1, y1, r, outline)
        rrect(x0 + ow, y0 + ow, x1 - ow, y1 - ow, max(0, r - ow), fill)
        return
    r = max(0.0, min(r, (x1 - x0) * 0.5, (y1 - y0) * 0.5))
    X0, Y0, X1, Y1, R = x0 * S, y0 * S, x1 * S, y1 * S, r * S
    for y in range(int(Y0), int(Y1)):
        yc = y + 0.5
        if R > 0 and yc < Y0 + R:
            dy = (Y0 + R) - yc
            inset = R - math.sqrt(max(0.0, R * R - dy * dy))
        elif R > 0 and yc > Y1 - R:
            dy = yc - (Y1 - R)
            inset = R - math.sqrt(max(0.0, R * R - dy * dy))
        else:
            inset = 0.0
        span(y, int(X0 + inset), int(X1 - inset), fill)


def rect(x0, y0, x1, y1, fill):
    rrect(x0, y0, x1, y1, 0, fill)


def line(pts, fill, width=6):
    """Thick polyline: stamp filled circles along each segment."""
    r = width * 0.5
    step = max(1.0, width * 0.35)
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dist = math.hypot(bx - ax, by - ay)
        steps = max(1, int(dist / step))
        for i in range(steps + 1):
            t = i / steps
            circle(ax + (bx - ax) * t, ay + (by - ay) * t, r, fill)


def poly(pts, fill, outline=None, ow=4):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        yc = y + 0.5
        xs = []
        for (ax, ay), (bx, by) in zip(p, p[1:] + p[:1]):
            if (ay <= yc < by) or (by <= yc < ay):
                xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, int(xs[i]), int(xs[i + 1]) + 1, fill)
    if outline is not None:
        line(list(pts) + [pts[0]], outline, ow)


def arc(x0, y0, x1, y1, a0, a1, fill, width=6):
    """Elliptical arc, degrees clockwise from 3 o'clock (screen coords)."""
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    rx, ry = (x1 - x0) * 0.5, (y1 - y0) * 0.5
    steps = max(8, int(abs(a1 - a0) / 3.0))
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        circle(cx + rx * math.cos(t), cy + ry * math.sin(t),
               width * 0.5, fill)


def rell(cx, cy, a, b, deg, fill, outline=None, ow=6):
    """Rotated ellipse, solved per scanline."""
    if outline is not None:
        rell(cx, cy, a, b, deg, outline)
        rell(cx, cy, a - ow, b - ow, deg, fill)
        return
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    ey = math.sqrt((a * s) ** 2 + (b * c) ** 2)
    qa = (c / a) ** 2 + (s / b) ** 2
    for y in range(int((cy - ey) * S), int((cy + ey) * S) + 1):
        dy = (y + 0.5) / S - cy
        qb = 2.0 * dy * c * s * (1.0 / a ** 2 - 1.0 / b ** 2)
        qc = dy * dy * ((s / a) ** 2 + (c / b) ** 2) - 1.0
        disc = qb * qb - 4.0 * qa * qc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        dx0 = (-qb - root) / (2.0 * qa)
        dx1 = (-qb + root) / (2.0 * qa)
        span(y, int((cx + dx0) * S), int((cx + dx1) * S) + 1, fill)


def shadow(cx, cy, rx, ry):
    ellipse(cx - rx * 1.12, cy - ry * 1.12, cx + rx * 1.12, cy + ry * 1.12,
            (70, 40, 25, 34))
    ellipse(cx - rx, cy - ry, cx + rx, cy + ry, (70, 40, 25, 52))


def fluff(cx, cy, r, n=7):
    """One cloud of cushion stuffing: grey-blue shade puffs, white tops."""
    for _ in range(n):
        px = cx + rnd(-r, r)
        py = cy + rnd(-r * 0.45, r * 0.45)
        pr = rnd(r * 0.32, r * 0.62)
        circle(px, py + pr * 0.22, pr, (203, 214, 224, 255))
        circle(px, py, pr, (255, 253, 248, 255))
    circle(cx, cy - r * 0.18, r * 0.55, (255, 255, 252, 255))


# --------------------------------------------------------------------- room
# warm cream wall, banded gradient (also keeps the PNG small)
for yy in range(0, 724, 8):
    t = yy / 724.0
    rect(0, yy, LW, yy + 8,
         (int(248 - 16 * t), int(226 - 30 * t), int(192 - 44 * t), 255))
# faint wallpaper dots
for dx in range(40, LW, 92):
    for dy in range(44, 700, 92):
        circle(dx + (46 if (dy // 92) % 2 else 0), dy, 5,
               (232, 196, 150, 120))
rect(0, 706, LW, 724, (196, 148, 104, 255))          # skirting board
line([(0, 706), (LW, 706)], OUT, 4)
# wooden floor
rect(0, 724, LW, LH, (176, 118, 76, 255))
for yy in range(724, LH, 8):
    t = (yy - 724) / 300.0
    rect(0, yy, LW, yy + 8,
         (int(186 - 26 * t), int(128 - 22 * t), int(84 - 16 * t), 255))
for fy in (786, 852, 922, 986):
    line([(0, fy), (LW, fy)], (146, 94, 58, 255), 4)
for fx, fy in [(210, 756), (640, 756), (420, 820), (880, 820),
               (150, 890), (560, 890), (330, 955), (760, 955)]:
    line([(fx, fy - 30), (fx, fy + 30)], (146, 94, 58, 255), 4)
# rug under the sofa
ellipse(96, 806, 928, 1010, (176, 74, 58, 255), OUT, 5)
ellipse(140, 832, 884, 986, (196, 96, 72, 255))
ellipse(196, 858, 828, 962, (176, 74, 58, 255))
for ang in range(0, 360, 24):
    rx = 512 + 322 * math.cos(math.radians(ang))
    ry = 910 + 52 * math.sin(math.radians(ang))
    circle(rx, ry, 7, (240, 196, 140, 255))

# crooked picture frame, knocked askew by the blast (upper left)
def rot(cx, cy, dx, dy, deg):
    t = math.radians(deg)
    return (cx + dx * math.cos(t) - dy * math.sin(t),
            cy + dx * math.sin(t) + dy * math.cos(t))


FCX, FCY, FA = 196, 176, -9.0
poly([rot(FCX, FCY, dx, dy, FA) for dx, dy in
      [(-118, -88), (118, -88), (118, 88), (-118, 88)]],
     (146, 92, 58, 255), OUT, 5)
poly([rot(FCX, FCY, dx, dy, FA) for dx, dy in
      [(-98, -68), (98, -68), (98, 68), (-98, 68)]],
     (186, 220, 226, 255))
poly([rot(FCX, FCY, dx, dy, FA) for dx, dy in
      [(-98, 68), (-30, -6), (28, 68)]],
     (128, 178, 128, 255))
poly([rot(FCX, FCY, dx, dy, FA) for dx, dy in
      [(6, 68), (62, 6), (98, 68)]],
     (104, 158, 110, 255))
sx, sy = rot(FCX, FCY, 58, -40, FA)
circle(sx, sy, 22, (250, 204, 102, 255), OUT, 3)
fluff(*rot(FCX, FCY, -104, -84, FA), 26, 5)          # fluff on the frame

# floor lamp, upper right, shade full of fluff
circle(872, 196, 118, (255, 220, 150, 60))           # warm glow
line([(872, 300), (872, 812)], (110, 72, 48, 255), 12)
ellipse(806, 800, 938, 842, (110, 72, 48, 255), OUT, 4)
poly([(806, 308), (938, 308), (904, 158), (840, 158)],
     (240, 176, 92, 255), OUT, 5)
poly([(840, 158), (904, 158), (916, 214), (828, 214)],
     (248, 196, 120, 255))
line([(806, 308), (938, 308)], OUT, 5)
fluff(872, 150, 44, 6)                               # stuffing in the shade
fluff(820, 330, 24, 4)

# --------------------------------------------------------------------- sofa
shadow(512, 884, 430, 46)
TEAL = (32, 112, 108, 255)
TEAL_L = (52, 138, 132, 255)
TEAL_D = (22, 86, 84, 255)
for lx in (168, 856):                                # stubby wooden legs
    poly([(lx - 20, 838), (lx + 20, 838), (lx + 13, 892), (lx - 13, 892)],
         (120, 76, 48, 255), OUT, 4)
rrect(104, 344, 920, 676, 78, TEAL, OUT, 6)          # sofa back
rrect(140, 378, 486, 632, 54, TEAL_L, OUT, 5)        # back cushions
rrect(538, 378, 884, 632, 54, TEAL_L, OUT, 5)
for cx in (313, 711):                                # cushion buttons
    for bx, by in [(cx - 88, 462), (cx + 88, 462), (cx, 540)]:
        circle(bx, by, 10, TEAL_D)
        arc(bx - 34, by - 20, bx + 34, by + 20, 200, 340,
            (24, 96, 94, 160), 5)
rrect(140, 622, 884, 852, 46, TEAL, OUT, 6)          # seat base
rrect(172, 616, 438, 736, 40, TEAL_L, OUT, 5)        # intact seat cushions
rrect(586, 616, 852, 736, 40, TEAL_L, OUT, 5)
line([(196, 640), (414, 640)], (120, 196, 188, 170), 7)
line([(610, 640), (828, 640)], (120, 196, 188, 170), 7)
# mustard throw pillows, still smugly intact at both ends
def pillow(cx, cy, deg, fill, inner, button):
    def pts(w, h, r):
        out = []
        for ccx, ccy, a0 in [(w - r, -h + r, -90), (w - r, h - r, 0),
                             (-w + r, h - r, 90), (-w + r, -h + r, 180)]:
            for i in range(5):
                a = math.radians(a0 + i * 22.5)
                out.append(rot(cx, cy, ccx + r * math.cos(a),
                               ccy + r * math.sin(a), deg))
        return out
    poly(pts(88, 82, 30), fill, OUT, 5)
    poly(pts(64, 58, 22), inner)
    circle(cx, cy, 11, button)


pillow(252, 556, -12, (236, 170, 72, 255), (246, 190, 96, 255),
       (196, 124, 52, 255))
pillow(772, 556, 12, (214, 104, 76, 255), (228, 128, 96, 255),
       (168, 76, 54, 255))
# arms, drawn over the cushions
rrect(56, 516, 216, 848, 64, TEAL, OUT, 6)
rrect(808, 516, 968, 848, 64, TEAL, OUT, 6)
rrect(72, 532, 200, 600, 34, TEAL_L)
rrect(824, 532, 952, 600, 34, TEAL_L)
line([(96, 640), (96, 800)], TEAL_D, 6)
line([(928, 640), (928, 800)], TEAL_D, 6)

# ------- the crime scene: middle cushion, well and truly exploded
ellipse(322, 576, 702, 792, (16, 62, 62, 255))        # dark burst cavity
# jagged torn fabric flaps peeling back from the burst seam
flaps = [
    [(408, 632), (292, 572), (348, 692), (436, 700)],
    [(616, 632), (732, 572), (676, 692), (588, 700)],
    [(452, 600), (512, 516), (572, 600), (512, 644)],
    [(428, 732), (512, 818), (596, 732), (512, 692)],
    [(392, 680), (272, 712), (346, 776), (440, 732)],
    [(632, 680), (752, 712), (678, 776), (584, 732)],
]
for i, flap in enumerate(flaps):
    poly(flap, TEAL_L if i % 2 else TEAL, OUT, 5)
    inner = [(512 + (x - 512) * 0.72, 676 + (y - 676) * 0.72) for x, y in flap]
    poly(inner, (140, 206, 196, 255))
# white zigzag burst seam stitching around the hole
seam = []
for i in range(25):
    ang = i / 24.0 * 2 * math.pi
    rr = 1.0 if i % 2 == 0 else 0.86
    seam.append((512 + 196 * rr * math.cos(ang), 688 + 112 * rr * math.sin(ang)))
line(seam, (255, 248, 230, 255), 6)
# the great mound of stuffing the dog has chosen as a throne
for cx, cy, r in [(512, 700, 150), (372, 716, 104), (652, 716, 104),
                  (436, 640, 92), (588, 640, 92), (512, 756, 120),
                  (316, 612, 66), (708, 612, 66)]:
    fluff(cx, cy, r, 9)
# stuffing erupting behind the dog's shoulders and along the sofa top
fluff(322, 452, 58, 7)
fluff(702, 452, 58, 7)
fluff(238, 356, 44, 6)
fluff(786, 356, 44, 6)

# ---------------------------------------------------------------------- dog
GOLD = (232, 166, 78, 255)
GOLD_L = (246, 196, 116, 255)
GOLD_D = (198, 122, 46, 255)
CREAM = (252, 230, 186, 255)

# tail curled smugly around the right side, cream tip
arc(540, 616, 884, 904, 2, 148, OUT, 64)
arc(540, 616, 884, 904, 2, 148, GOLD, 50)
arc(540, 616, 884, 904, 104, 148, CREAM, 50)
arc(540, 616, 884, 904, 2, 148, GOLD_L, 18)

# haunches splayed either side, hind paws poking out of the fluff
rell(372, 716, 108, 92, -18, GOLD, OUT, 6)
rell(652, 716, 108, 92, 18, GOLD, OUT, 6)
for px, sgn in [(330, -1), (694, 1)]:
    rell(px, 812, 74, 40, sgn * 14, GOLD_L, OUT, 5)
    for toe in (-30, 0, 30):
        line([(px + toe, 788), (px + toe + sgn * 6, 822)], OUT, 5)

# body: proud upright sit, cream chest ruff
ellipse(356, 452, 668, 822, GOLD, OUT, 6)
ellipse(380, 470, 644, 700, GOLD_L)
ellipse(424, 520, 600, 796, CREAM)
for i in range(5):                                   # chest ruff scallops
    arc(448 + i * 4, 540 + i * 46, 576 - i * 4, 616 + i * 46,
        25, 155, (232, 204, 156, 255), 6)
# front legs planted neatly, paws together like a good boy
for lx in (452, 572):
    rrect(lx - 40, 620, lx + 40, 806, 36, GOLD, OUT, 5)
    rrect(lx - 30, 640, lx + 6, 780, 20, GOLD_L)
    ellipse(lx - 48, 778, lx + 48, 838, GOLD_L, OUT, 5)
    for toe in (-24, 0, 24):
        line([(lx + toe, 800), (lx + toe, 830)], OUT, 5)

# floppy retriever ears, darker gold, one slightly higher (the tell)
rell(372, 392, 66, 142, 16, GOLD_D, OUT, 6)
rell(372, 406, 42, 108, 16, (214, 144, 64, 255))
rell(652, 378, 66, 142, -16, GOLD_D, OUT, 6)
rell(652, 392, 42, 108, -16, (214, 144, 64, 255))

# head: big, golden, chin up
ellipse(356, 208, 668, 540, GOLD, OUT, 6)
ellipse(384, 228, 640, 430, GOLD_L)
ellipse(440, 216, 584, 330, (250, 212, 144, 255))     # forehead sheen
# cheek ruffs
for sgn in (-1, 1):
    for i in range(3):
        cx = 512 + sgn * (128 - i * 14)
        cy = 452 + i * 34
        rell(cx, cy, 46, 30, sgn * 38, GOLD_L)

# muzzle: broad cream retriever snout
ellipse(420, 398, 604, 548, CREAM, OUT, 5)
ellipse(452, 412, 572, 500, (255, 242, 210, 255))
# nose: big, black, polished, entirely innocent
ellipse(466, 414, 558, 482, (48, 36, 34, 255), OUT, 4)
ellipse(484, 424, 528, 450, (120, 104, 100, 255))
circle(496, 436, 8, (255, 252, 246, 255))
line([(512, 482), (512, 508)], OUT, 6)
# the mouth: a flat, closed line with the tiniest smug lift on one side
arc(452, 486, 512, 540, 8, 92, OUT, 7)
arc(512, 480, 578, 534, 88, 168, OUT, 7)
# faint guilty blush
circle(414, 470, 26, (240, 150, 110, 90))
circle(610, 470, 26, (240, 150, 110, 90))

# eyes: wide, dark, looking pointedly away from the evidence (up-left)
for ex in (446, 578):
    ellipse(ex - 40, 322, ex + 40, 398, (255, 252, 244, 255), OUT, 5)
    circle(ex - 13, 350, 25, (58, 38, 28, 255))
    circle(ex - 13, 350, 13, (24, 16, 14, 255))
    circle(ex - 22, 340, 8, (255, 255, 255, 255))
    circle(ex - 4, 362, 4, (255, 255, 255, 220))
    arc(ex - 42, 310, ex + 42, 386, 196, 344, OUT, 8)   # upper lid
# brows raised high: who, me?
arc(398, 282, 496, 338, 198, 332, GOLD_D, 13)
arc(528, 276, 626, 332, 208, 342, GOLD_D, 13)
arc(398, 282, 496, 338, 198, 332, OUT, 4)
arc(528, 276, 626, 332, 208, 342, OUT, 4)

# evidence worn as a hat: one tuft of stuffing on the head, one on a paw
fluff(512, 206, 46, 6)
fluff(452, 792, 34, 5)
circle(606, 452, 13, (255, 253, 248, 255))           # speck on the cheek
circle(420, 300, 10, (255, 253, 248, 255))

# ------------------------------------------------------- fluff, everywhere
# drifts on the sofa arms and intact cushions
fluff(136, 540, 52, 7)
fluff(888, 540, 52, 7)
fluff(300, 648, 46, 6)
fluff(724, 648, 46, 6)
fluff(212, 452, 34, 5)
fluff(812, 452, 34, 5)
# torn-off cushion corner on the floor, still leaking stuffing
poly([(150, 884), (268, 852), (300, 928), (196, 962), (142, 934)],
     TEAL_L, OUT, 5)
poly([(176, 892), (252, 870), (272, 916), (200, 938)],
     (140, 206, 196, 255))
fluff(238, 904, 40, 6)
fluff(330, 936, 44, 6)
# floor drifts and a stuffing trail toward the viewer
for cx, cy, r in [(512, 928, 68), (412, 962, 52), (620, 962, 52),
                  (512, 990, 56), (150, 792, 48), (880, 792, 48),
                  (96, 960, 54), (928, 960, 54)]:
    fluff(cx, cy, r, 7)
# airborne fluff still settling after the explosion
for _ in range(120):
    px, py = rnd(30, 994), rnd(40, 860)
    if 356 < px < 668 and 208 < py < 560:
        continue                                     # keep the face clear
    pr = rnd(3, 13)
    circle(px, py + pr * 0.3, pr, (210, 220, 230, 200))
    circle(px, py, pr, (255, 253, 248, 235))
for _ in range(60):
    circle(rnd(30, 994), rnd(60, 980), rnd(1.5, 4),
           (255, 255, 255, int(rnd(120, 240))))

# --------------------------------------------------------------------- output
def downsample():
    """Box-average the 2x buffer down to 1024x1024 RGB bytes."""
    out = bytearray(LW * LH * 3)
    stride = W * 3
    for y in range(LH):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * LW * 3
        for x in range(LW):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] +
                          buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] +
                          buf[i1 + 2] + buf[i1 + 5]) >> 2
            o += 3
    return bytes(out)


def encode_png(rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    stride = LW * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride]
                   for y in range(LH))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", LW, LH, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) +
            chunk(b"IEND", b""))


def main():
    rgb = downsample()
    png = encode_png(rgb)
    step = 8
    while len(png) > 1024 * 1024 and step <= 32:   # stay under 1 MiB
        table = bytes((v // step) * step + step // 2 for v in range(256))
        png = encode_png(rgb.translate(table))
        step *= 2
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    with open(out, "wb") as fh:
        fh.write(png)
    print("wrote %s: %dx%d, %d bytes" % (out, LW, LH, len(png)))


if __name__ == "__main__":
    main()
