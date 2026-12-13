#!/usr/bin/env python3
"""Renderer for "The Cat Is Innocent" -- flat-vector poster, Pillow only.

Scene: a tipped paint can has bled a vivid teal puddle across the floor; a
trail of pawprints walks out of the puddle in a clean arc and stops directly
under a cat that is sitting bolt upright, paws tucked, eyes serenely closed --
with both front paws dipped bright teal.

Everything is deterministic: no randomness, no system time, no font metrics
that vary by machine. Rendered at SS x supersampling and box-filtered down so
the flat shapes get crisp anti-aliased edges.

Usage:  python3 tools/render.py [out.png]
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------- constants

W = H = 1024          # final image size
SS = 3                # supersample factor
S = W * SS            # working canvas size

# Palette: warm cream room, charcoal cat, one screaming accent.
CREAM_TOP = (247, 236, 215)
CREAM_BOT = (236, 220, 193)
FLOOR = (203, 170, 134)
FLOOR_DARK = (184, 150, 115)
SKIRT = (224, 205, 180)
RUG = (248, 244, 236)
RUG_EDGE = (226, 217, 202)

TEAL = (0, 186, 196)
TEAL_DARK = (0, 154, 166)
TEAL_LIGHT = (122, 226, 231)

CAT = (45, 48, 58)
CAT_LIGHT = (66, 70, 84)
CAT_BELLY = (238, 232, 222)
INK = (28, 30, 38)
CAN_BODY = (232, 232, 236)
CAN_DARK = (198, 199, 206)
CAN_SHADE = (176, 177, 186)

SHADOW = (0, 0, 0, 38)


def px(v: float) -> int:
    """Scale a 0..1024 design coordinate onto the supersampled canvas."""
    return int(round(v * SS))


def xy(pts):
    return [(px(x), px(y)) for x, y in pts]


# ---------------------------------------------------------------- helpers

def ellipse(d: ImageDraw.ImageDraw, cx, cy, rx, ry, fill, outline=None, width=0):
    d.ellipse([px(cx - rx), px(cy - ry), px(cx + rx), px(cy + ry)],
              fill=fill, outline=outline, width=px(width) if width else 0)


def polygon(d: ImageDraw.ImageDraw, pts, fill, outline=None, width=0):
    d.polygon(xy(pts), fill=fill, outline=outline,
              width=px(width) if width else 0)


def line(d: ImageDraw.ImageDraw, pts, fill, width, joint="curve"):
    d.line(xy(pts), fill=fill, width=px(width), joint=joint)


def smooth(pts, iters=3):
    """Chaikin corner-cutting: turns a rough polyline into a soft curve."""
    for _ in range(iters):
        out = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            out.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
            out.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
        out.append(pts[-1])
        pts = out
    return pts


def taper(d: ImageDraw.ImageDraw, pts, w0, w1, fill):
    """A stroke that narrows along its length -- Pillow's lines cannot."""
    path = smooth(list(pts))
    n = len(path) - 1
    for i, (x, y) in enumerate(path):
        r = (w0 + (w1 - w0) * (i / n)) / 2.0
        ellipse(d, x, y, r, r, fill)


def blob(d: ImageDraw.ImageDraw, cx, cy, radii, fill, rot=0.0):
    """A closed organic blob from per-angle radii (smooth, deterministic)."""
    n = len(radii)
    pts = []
    steps = 160
    for i in range(steps):
        t = i / steps * n
        i0 = int(math.floor(t)) % n
        f = t - math.floor(t)
        # Catmull-Rom-ish smoothing between the control radii.
        r0 = radii[(i0 - 1) % n]
        r1 = radii[i0]
        r2 = radii[(i0 + 1) % n]
        r3 = radii[(i0 + 2) % n]
        f2, f3 = f * f, f * f * f
        r = 0.5 * ((2 * r1) + (-r0 + r2) * f +
                   (2 * r0 - 5 * r1 + 4 * r2 - r3) * f2 +
                   (-r0 + 3 * r1 - 3 * r2 + r3) * f3)
        a = rot + i / steps * math.tau
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r * 0.62))
    d.polygon(xy(pts), fill=fill)


SQUASH = 0.84   # floor foreshortening for anything lying flat


def pawprint(d: ImageDraw.ImageDraw, cx, cy, scale, fill, angle=0.0):
    """One pawprint in the shape every viewer already knows: a big heel pad
    with four toes fanned above it. Tilted by `angle` to suggest the walk and
    squashed a little for the floor-level view. The icon reading is what has
    to survive to 300px, so it beats a physically-correct foot angle."""
    ca, sa = math.cos(angle), math.sin(angle)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale * SQUASH)

    # heel pad
    ellipse(d, *place(0, 4.8), 6.8 * scale, 5.8 * scale * SQUASH, fill)
    # four toes, close enough to read as one paw, clear of the pad
    for dx, dy, r in ((-6.8, -3.6, 3.0), (-2.4, -6.6, 3.2),
                      (2.4, -6.6, 3.2), (6.8, -3.6, 3.0)):
        ellipse(d, *place(dx, dy), r * scale, r * scale * SQUASH, fill)


# ---------------------------------------------------------------- scene

def draw_room(d: ImageDraw.ImageDraw, img: Image.Image) -> None:
    horizon = 300.0
    # wall gradient (cheap vertical ramp, drawn as bands)
    bands = 90
    for i in range(bands):
        t = i / (bands - 1)
        c = tuple(int(round(CREAM_TOP[k] + (CREAM_BOT[k] - CREAM_TOP[k]) * t))
                  for k in range(3))
        y0 = horizon * i / bands
        y1 = horizon * (i + 1) / bands + 0.6
        d.rectangle([0, px(y0), S, px(y1)], fill=c)
    # floor
    d.rectangle([0, px(horizon), S, S], fill=FLOOR)
    # skirting board
    d.rectangle([0, px(horizon - 26), S, px(horizon)], fill=SKIRT)
    d.rectangle([0, px(horizon - 3), S, px(horizon + 3)], fill=FLOOR_DARK)
    # a few floorboard seams, fading with distance
    for y in (356, 440, 560, 730, 950):
        d.rectangle([0, px(y), S, px(y + 2.6)], fill=FLOOR_DARK)
    # pale rug that the whole crime happens on: lifts the teal off the floor
    rug = [(-70, 1030), (96, 410), (986, 410), (1130, 1030)]
    polygon(d, rug, RUG)
    polygon(d, [(-70, 1030), (96, 410), (114, 410), (-38, 1030)], RUG_EDGE)
    polygon(d, [(968, 410), (986, 410), (1130, 1030), (1096, 1030)], RUG_EDGE)
    d.rectangle([px(96), px(410), px(986), px(422)], fill=RUG_EDGE)


def draw_can(d: ImageDraw.ImageDraw) -> None:
    """A paint can lying on its side, mouth to the right, still bleeding."""
    cx, cy, k = 196.0, 568.0, 1.52
    def p(dx, dy):
        return (cx + dx * k, cy + dy * k)

    # cast shadow under the fallen can
    ellipse(d, cx + 6, cy + 58 * k, 104 * k, 17 * k, (222, 214, 200))
    # body (a tipped cylinder, hand-built so the edges stay crisp)
    polygon(d, [p(-96, -52), p(52, -62), p(56, 58), p(-92, 48)], CAN_BODY)
    # shaded underside
    polygon(d, [p(-92, 20), p(54, 28), p(56, 58), p(-92, 48)], CAN_DARK)
    # rim / open mouth facing the puddle, still brim-full of paint
    ellipse(d, *p(52, -2), 19 * k, 62 * k, CAN_SHADE)
    ellipse(d, *p(56, -2), 14 * k, 55 * k, TEAL_DARK)
    ellipse(d, *p(58, 6), 10 * k, 46 * k, TEAL)
    # paint slopping over the lower rim and away down the stream
    ellipse(d, *p(54, 34), 15 * k, 28 * k, TEAL)
    ellipse(d, *p(60, 46), 13 * k, 18 * k, TEAL)
    # label band
    polygon(d, [p(-56, -57), p(-20, -59), p(-16, 52), p(-52, 50)], TEAL)
    # base cap
    polygon(d, [p(-96, -52), p(-82, -53), p(-78, 47), p(-92, 48)], CAN_DARK)
    # wire handle, both ends anchored on the can's rim
    d.arc([px(cx - 78 * k), px(cy - 128 * k), px(cx + 44 * k), px(cy + 8 * k)],
          start=192, end=352, fill=CAN_SHADE, width=px(9))



def draw_spill(d: ImageDraw.ImageDraw) -> None:
    """The puddle: one big confident teal shape with a lighter sheen."""
    # the pour: a tapered stream from the can's mouth down into the puddle
    line(d, [(254, 600), (318, 640), (386, 674)], TEAL, 82)
    blob(d, 382, 678, (170, 192, 208, 182, 138, 126, 148, 186), TEAL)
    # splashes creeping toward the viewer, kept clear of the print trail
    ellipse(d, 176, 752, 25, 12, TEAL)
    ellipse(d, 232, 806, 20, 10, TEAL)
    # one restrained sheen, kept clear of the can so it cannot read as spill
    ellipse(d, 452, 646, 46, 17, TEAL_LIGHT)
    ellipse(d, 520, 684, 22, 9, TEAL_LIGHT)


PAW_TRAIL = [
    # (x, y, scale, angle) -- walking out of the puddle, across clear rug,
    # straight to the cat's feet. This is the clue, so it is drawn big
    # enough that the toes stay separate from the pad at thumbnail size.
    (322, 848, 5.3, -0.14),
    (448, 872, 5.6, 0.10),
    (570, 898, 5.9, -0.06),
]


def draw_trail(d: ImageDraw.ImageDraw) -> None:
    for x, y, sc, a in PAW_TRAIL:
        pawprint(d, x, y, sc, TEAL, a)


def draw_cat(d: ImageDraw.ImageDraw) -> None:
    """Sitting cat, front-on, eyes closed, paws primly together."""
    cx = 752.0
    base = 946.0          # where the paws meet the floor
    k = 1.76              # overall cat scale

    def p(dx, dy):
        return (cx + dx * k, base + dy * k)

    def e(dx, dy, rx, ry, fill):
        ellipse(d, cx + dx * k, base + dy * k, rx * k, ry * k, fill)

    # soft cast shadow
    e(2, 10, 132, 23, (226, 219, 206))
    e(0, 6, 112, 18, (212, 203, 188))

    # body: a tall calm wedge
    polygon(d, [p(-74, -20), p(-58, -150), p(-30, -214), p(30, -214),
                p(58, -150), p(74, -20)], CAT)
    e(0, -104, 78, 84, CAT)
    # chest fluff
    e(0, -66, 28, 52, CAT_BELLY)

    # tail laid out along the floor and curling up at the tip: no enclosed
    # gap, so it never reads as a wire hoop
    taper(d, [p(54, -34), p(98, -4), p(128, 10), p(142, -14), p(138, -40)],
          34 * k, 15 * k, CAT)
    # one more tell for anyone who looks twice: the tail tip got dipped too
    e(138, -42, 9, 9, TEAL)

    # --- the giveaway: front paws dipped to the ankle in the paint
    for dx in (-32, 32):
        e(dx, -16, 27, 24, CAT)
        e(dx, 0, 27, 12, TEAL)
        # a wet teal smear on the rug right under each paw
        e(dx, 9, 29, 7, TEAL_DARK)

    # --- head
    hy = -252
    # ears
    polygon(d, [p(-84, hy - 26), p(-62, hy - 96), p(-24, hy - 44)], CAT)
    polygon(d, [p(84, hy - 26), p(62, hy - 96), p(24, hy - 44)], CAT)
    polygon(d, [p(-72, hy - 36), p(-61, hy - 76), p(-42, hy - 46)],
            (122, 94, 106))
    polygon(d, [p(72, hy - 36), p(61, hy - 76), p(42, hy - 46)],
            (122, 94, 106))
    # skull
    e(0, hy, 92, 78, CAT)
    # muzzle: one clean shape, no mask-like cheek discs
    e(-16, hy + 34, 25, 18, CAT_BELLY)
    e(16, hy + 34, 25, 18, CAT_BELLY)
    e(0, hy + 26, 26, 18, CAT_BELLY)

    # serene closed eyes: two downward arcs
    for dx in (-41, 41):
        x0, y0 = p(dx - 27, hy - 20)
        x1, y1 = p(dx + 27, hy + 24)
        d.arc([px(x0), px(y0), px(x1), px(y1)],
              start=200, end=340, fill=CAT_BELLY, width=px(8))
    # nose + tiny content mouth
    polygon(d, [p(-11, hy + 18), p(11, hy + 18), p(0, hy + 31)],
            (238, 160, 172))
    ax0, ay0 = p(-25, hy + 28)
    ax1, ay1 = p(1, hy + 50)
    d.arc([px(ax0), px(ay0), px(ax1), px(ay1)], start=0, end=110,
          fill=INK, width=px(5))
    bx0, by0 = p(-1, hy + 28)
    bx1, by1 = p(25, hy + 50)
    d.arc([px(bx0), px(by0), px(bx1), px(by1)], start=70, end=180,
          fill=INK, width=px(5))

    # whiskers
    for sgn in (-1, 1):
        for dy, dy2 in ((-4, -18), (6, 2), (16, 24)):
            line(d, [p(sgn * 26, hy + 26 + dy), p(sgn * 98, hy + 24 + dy2)],
                 CAT_BELLY, 3.2)


def render() -> Image.Image:
    img = Image.new("RGB", (S, S), CREAM_TOP)
    d = ImageDraw.Draw(img, "RGBA")

    draw_room(d, img)
    draw_spill(d)
    draw_can(d)
    draw_trail(d)
    draw_cat(d)

    img = img.resize((W, H), Image.LANCZOS)

    # gentle vignette: pulls the eye onto the crime scene without tinting it
    g = Image.new("L", (64, 64), 0)
    gd = ImageDraw.Draw(g)
    for i in range(32, 0, -1):
        gd.ellipse([32 - i * 1.55, 32 - i * 1.55, 32 + i * 1.55, 32 + i * 1.55],
                   fill=int(34 * (i / 32.0) ** 1.6))
    mask = Image.new("L", (64, 64), 34)
    mask.paste(g, (0, 0))
    mask = mask.filter(ImageFilter.GaussianBlur(3)).resize((W, H),
                                                           Image.BICUBIC)
    img = Image.composite(Image.new("RGB", (W, H), (40, 28, 16)), img, mask)
    return img


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("entry.png")
    img = render()
    img.save(out, "PNG", optimize=True)
    prev = out.parent / "preview_300.png"
    img.resize((300, 300), Image.LANCZOS).save(prev, "PNG", optimize=True)
    print(f"{out} {out.stat().st_size} bytes {img.size}")
    print(f"{prev}")


if __name__ == "__main__":
    main()
