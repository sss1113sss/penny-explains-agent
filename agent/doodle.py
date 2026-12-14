"""Doodle-style drawing kit (cairo): wobbly hand-drawn lines, the Penny mascot, stick people and icons.

Every element is drawn in a local box from -1 to 1 (size = half-width in pixels).
"Boil" = the lines re-jitter a few times per second, like hand-drawn animation.
"""
import math
import random

import cairocffi as cairo

PAPER = (0.984, 0.969, 0.933)
INK = (0.13, 0.13, 0.15)
YELLOW = (1.0, 0.82, 0.25)
GOLD = (0.98, 0.74, 0.18)
GREEN = (0.36, 0.72, 0.36)
RED = (0.90, 0.28, 0.30)
BLUE = (0.25, 0.48, 0.98)
GRAY = (0.72, 0.72, 0.74)
WHITE = (1, 1, 1)
SKY = (0.62, 0.80, 0.98)
BROWN = (0.62, 0.42, 0.25)
PURPLE = (0.55, 0.38, 0.85)

HAND = "Patrick Hand"
BOLD = "Bangers"


class Pen:
    """Draws wobbly shapes inside a local box. x,y in [-1,1]."""

    def __init__(self, ctx, cx, cy, size, seed=0, boil=0, lw=None, wob=1.0):
        self.ctx, self.cx, self.cy, self.s = ctx, cx, cy, size
        self.rng = random.Random(seed * 7919 + boil * 31)
        self.lw = lw if lw is not None else max(2.5, size * 0.045)
        self.wob = wob

    def P(self, x, y):
        return self.cx + x * self.s, self.cy + y * self.s

    def _j(self):
        return self.rng.uniform(-1, 1) * self.s * 0.012 * self.wob

    def _path(self, pts, closed=False, steps=3):
        ctx = self.ctx
        dense = []
        n = len(pts)
        rng = range(n if closed else n - 1)
        for i in rng:
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            for k in range(steps):
                t = k / steps
                dense.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
        if not closed:
            dense.append(pts[-1])
        q = [(self.P(x, y)[0] + self._j(), self.P(x, y)[1] + self._j()) for x, y in dense]
        ctx.move_to(*q[0])
        if len(q) > 2:
            for i in range(1, len(q) - 1):
                mx, my = (q[i][0] + q[i + 1][0]) / 2, (q[i][1] + q[i + 1][1]) / 2
                ctx.curve_to(q[i][0], q[i][1], q[i][0], q[i][1], mx, my)
            ctx.line_to(*q[-1])
        else:
            ctx.line_to(*q[-1])
        if closed:
            ctx.close_path()

    def _finish(self, fill, stroke=True, lw=None, color=INK):
        ctx = self.ctx
        if fill is not None:
            ctx.set_source_rgb(*fill)
            ctx.fill_preserve() if stroke else ctx.fill()
        if stroke:
            ctx.set_source_rgb(*color)
            ctx.set_line_width(lw or self.lw)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke()
        else:
            ctx.new_path()

    def line(self, pts, lw=None, color=INK):
        self._path(pts, closed=False)
        self._finish(None, True, lw, color)

    def poly(self, pts, fill=None, lw=None, stroke=True):
        self._path(pts, closed=True, steps=2)
        self._finish(fill, stroke, lw)

    def circle(self, x, y, r, fill=None, lw=None, stroke=True, seg=20):
        pts = [(x + r * math.cos(2 * math.pi * i / seg), y + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        self._path(pts, closed=True, steps=1)
        self._finish(fill, stroke, lw)

    def ellipse(self, x, y, rx, ry, fill=None, lw=None, seg=20):
        pts = [(x + rx * math.cos(2 * math.pi * i / seg), y + ry * math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        self._path(pts, closed=True, steps=1)
        self._finish(fill, True, lw)

    def rect(self, x, y, w, h, fill=None, lw=None, stroke=True):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill, lw, stroke)

    def text(self, s, x, y, size, color=INK, font=HAND, center=True, bold=False):
        ctx = self.ctx
        ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(size * self.s)
        xb, yb, tw, th, _, _ = ctx.text_extents(s)
        px, py = self.P(x, y)
        if center:
            px -= tw / 2 + xb
            py -= th / 2 + yb
        ctx.move_to(px, py)
        ctx.set_source_rgb(*color)
        ctx.show_text(s)


# ------------------------------------------------------------------ text helpers (absolute pixels)

def text_size(ctx, s, size, font=HAND):
    ctx.select_font_face(font)
    ctx.set_font_size(size)
    xb, yb, tw, th, xa, _ = ctx.text_extents(s)
    return tw, th, xb, yb, xa


def fit_text(ctx, s, max_w, size, font=HAND, min_size=10):
    while size > min_size and text_size(ctx, s, size, font)[0] > max_w:
        size *= 0.93
    return size


def wrap(ctx, s, max_w, size, font=HAND):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_size(ctx, t, size, font)[0] <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_text(ctx, s, x, y, size, color=INK, font=HAND, anchor="center", outline=None, ow=0):
    ctx.select_font_face(font)
    ctx.set_font_size(size)
    xb, yb, tw, th, _, _ = ctx.text_extents(s)
    if anchor == "center":
        px, py = x - tw / 2 - xb, y - th / 2 - yb
    elif anchor == "left":
        px, py = x - xb, y - th / 2 - yb
    else:
        px, py = x - tw - xb, y - th / 2 - yb
    ctx.move_to(px, py)
    ctx.text_path(s)
    if outline:
        ctx.set_source_rgb(*outline)
        ctx.set_line_width(ow)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke_preserve()
    ctx.set_source_rgb(*color)
    ctx.fill()
    return tw


# ------------------------------------------------------------------ Penny, the mascot (a coin with arms)

def penny(ctx, cx, cy, size, t=0.0, emotion="happy", pose="idle", seed=1, boil=0):
    """The channel mascot: a gold coin with a face, stick arms and legs and a little green bow tie."""
    bob = math.sin(t * 3.0) * 0.03
    p = Pen(ctx, cx, cy + bob * size, size, seed, boil)
    # legs
    p.line([(-0.22, 0.55), (-0.30, 0.95), (-0.42, 0.97)])
    p.line([(0.22, 0.55), (0.30, 0.95), (0.42, 0.97)])
    # arms by pose
    wave = math.sin(t * 6) * 0.08
    arms = {
        "idle": ([(-0.6, 0.1), (-0.85, 0.35), (-0.95, 0.30)], [(0.6, 0.1), (0.85, 0.35), (0.95, 0.30)]),
        "point": ([(-0.6, 0.1), (-0.85, 0.35), (-0.95, 0.30)], [(0.6, 0.0), (0.95, -0.15), (1.2, -0.25 + wave)]),
        "shrug": ([(-0.6, 0.05), (-0.95, -0.15), (-1.05, -0.35)], [(0.6, 0.05), (0.95, -0.15), (1.05, -0.35)]),
        "cheer": ([(-0.55, -0.1), (-0.8, -0.6), (-0.85, -0.9 + wave)], [(0.55, -0.1), (0.8, -0.6), (0.85, -0.9 - wave)]),
        "shock": ([(-0.6, 0.0), (-0.85, -0.4), (-0.55, -0.75)], [(0.6, 0.0), (0.85, -0.4), (0.55, -0.75)]),
        "think": ([(-0.6, 0.1), (-0.85, 0.35), (-0.95, 0.30)], [(0.6, 0.15), (0.55, 0.45), (0.25, 0.42)]),
    }
    la, ra = arms.get(pose, arms["idle"])
    p.line(la)
    p.line(ra)
    # coin body: rim + face
    p.circle(0.04, 0.04, 0.62, fill=(0.85, 0.6, 0.1), stroke=False)
    p.circle(0, 0, 0.62, fill=GOLD)
    p.circle(0, 0, 0.50, fill=None, lw=p.lw * 0.5)
    # cent sign shine
    p.line([(-0.38, -0.32), (-0.30, -0.40)], lw=p.lw * 0.6, color=WHITE)
    face(p, 0, -0.02, 0.62, emotion, t)
    # bow tie
    p.poly([(0, 0.52), (-0.16, 0.44), (-0.16, 0.62)], fill=GREEN, lw=p.lw * 0.6)
    p.poly([(0, 0.52), (0.16, 0.44), (0.16, 0.62)], fill=GREEN, lw=p.lw * 0.6)


def face(p, x, y, r, emotion="happy", t=0.0):
    blink = (t % 3.3) < 0.12
    ex, ey = 0.34 * r, -0.12 * r
    if blink:
        p.line([(x - ex - 0.07 * r, y + ey), (x - ex + 0.07 * r, y + ey)])
        p.line([(x + ex - 0.07 * r, y + ey), (x + ex + 0.07 * r, y + ey)])
    elif emotion == "shocked":
        p.circle(x - ex, y + ey, 0.13 * r, fill=WHITE, lw=p.lw * 0.6)
        p.circle(x + ex, y + ey, 0.13 * r, fill=WHITE, lw=p.lw * 0.6)
        p.circle(x - ex, y + ey, 0.045 * r, fill=INK, stroke=False)
        p.circle(x + ex, y + ey, 0.045 * r, fill=INK, stroke=False)
    else:
        p.circle(x - ex, y + ey, 0.06 * r, fill=INK, stroke=False)
        p.circle(x + ex, y + ey, 0.06 * r, fill=INK, stroke=False)
    if emotion == "angry":
        p.line([(x - ex - 0.12 * r, y + ey - 0.2 * r), (x - ex + 0.1 * r, y + ey - 0.1 * r)])
        p.line([(x + ex + 0.12 * r, y + ey - 0.2 * r), (x + ex - 0.1 * r, y + ey - 0.1 * r)])
    my = y + 0.32 * r
    if emotion in ("happy", "smug"):
        p.line([(x - 0.25 * r, my - 0.05 * r), (x, my + 0.12 * r), (x + 0.25 * r, my - 0.05 * r)])
    elif emotion == "sad":
        p.line([(x - 0.22 * r, my + 0.1 * r), (x, my - 0.04 * r), (x + 0.22 * r, my + 0.1 * r)])
    elif emotion == "shocked":
        p.ellipse(x, my + 0.04 * r, 0.11 * r, 0.15 * r, fill=INK)
    elif emotion == "angry":
        p.line([(x - 0.2 * r, my + 0.05 * r), (x + 0.2 * r, my + 0.05 * r)])
    else:
        p.line([(x - 0.18 * r, my), (x + 0.18 * r, my)])


# ------------------------------------------------------------------ stick people

def person(ctx, cx, cy, size, t=0.0, emotion="neutral", pose="idle", hat=None, color=BLUE,
           hair=None, glasses=False, seed=3, boil=0):
    """Stick person, standing in a box -1..1 (feet at y=1). hat: top_hat|cap|crown|none."""
    p = Pen(ctx, cx, cy, size, seed, boil)
    hy = -0.55
    # body shirt (filled triangle-ish) for color identity
    p.poly([(-0.18, -0.22), (0.18, -0.22), (0.24, 0.32), (-0.24, 0.32)], fill=color)
    # legs
    p.line([(-0.12, 0.32), (-0.2, 0.98)])
    p.line([(0.12, 0.32), (0.2, 0.98)])
    w = math.sin(t * 6) * 0.07
    arms = {
        "idle": ([(-0.18, -0.15), (-0.35, 0.15), (-0.38, 0.35)], [(0.18, -0.15), (0.35, 0.15), (0.38, 0.35)]),
        "point": ([(-0.18, -0.15), (-0.35, 0.15), (-0.38, 0.35)], [(0.18, -0.15), (0.5, -0.25), (0.75, -0.3 + w)]),
        "cheer": ([(-0.18, -0.15), (-0.38, -0.5), (-0.42, -0.8 + w)], [(0.18, -0.15), (0.38, -0.5), (0.42, -0.8 - w)]),
        "shock": ([(-0.18, -0.15), (-0.42, -0.4), (-0.25, -0.62)], [(0.18, -0.15), (0.42, -0.4), (0.25, -0.62)]),
        "shrug": ([(-0.18, -0.15), (-0.45, -0.1), (-0.55, -0.3)], [(0.18, -0.15), (0.45, -0.1), (0.55, -0.3)]),
        "sad": ([(-0.18, -0.15), (-0.25, 0.2), (-0.22, 0.45)], [(0.18, -0.15), (0.25, 0.2), (0.22, 0.45)]),
        "hold": ([(-0.18, -0.15), (-0.4, 0.05), (-0.55, -0.05)], [(0.18, -0.15), (0.4, 0.05), (0.55, -0.05)]),
    }
    la, ra = arms.get(pose, arms["idle"])
    p.line(la)
    p.line(ra)
    # head
    p.circle(0, hy, 0.3, fill=WHITE)
    if hair == "long":
        p.poly([(-0.3, hy - 0.05), (-0.36, hy + 0.35), (-0.18, hy + 0.2), (-0.2, hy - 0.2)], fill=BROWN, lw=p.lw * 0.7)
        p.poly([(0.3, hy - 0.05), (0.36, hy + 0.35), (0.18, hy + 0.2), (0.2, hy - 0.2)], fill=BROWN, lw=p.lw * 0.7)
        p.poly([(-0.3, hy - 0.08), (-0.2, hy - 0.3), (0.1, hy - 0.32), (0.3, hy - 0.1), (0, hy - 0.18)], fill=BROWN, lw=p.lw * 0.7)
    elif hair == "short":
        p.poly([(-0.29, hy - 0.08), (-0.22, hy - 0.28), (0.05, hy - 0.33), (0.28, hy - 0.15), (0.29, hy - 0.06), (0, hy - 0.16)],
               fill=INK, lw=p.lw * 0.6)
    face(p, 0, hy + 0.02, 0.3, emotion, t)
    if glasses:
        p.circle(-0.1, hy - 0.02, 0.07, lw=p.lw * 0.5)
        p.circle(0.1, hy - 0.02, 0.07, lw=p.lw * 0.5)
    if hat == "top_hat":
        p.rect(-0.33, hy - 0.3, 0.66, 0.06, fill=INK)
        p.rect(-0.2, hy - 0.7, 0.4, 0.42, fill=INK)
        p.rect(-0.2, hy - 0.4, 0.4, 0.07, fill=RED, lw=p.lw * 0.5)
    elif hat == "cap":
        p.poly([(-0.3, hy - 0.12), (-0.25, hy - 0.32), (0.25, hy - 0.32), (0.3, hy - 0.12)], fill=RED)
        p.poly([(0.25, hy - 0.14), (0.55, hy - 0.12), (0.3, hy - 0.2)], fill=RED)
    elif hat == "crown":
        p.poly([(-0.25, hy - 0.25), (-0.25, hy - 0.55), (-0.12, hy - 0.4), (0, hy - 0.6), (0.12, hy - 0.4),
                (0.25, hy - 0.55), (0.25, hy - 0.25)], fill=YELLOW)
    elif hat == "helmet":
        p.poly([(-0.32, hy - 0.05), (-0.28, hy - 0.3), (0, hy - 0.4), (0.28, hy - 0.3), (0.32, hy - 0.05)], fill=YELLOW)


# ------------------------------------------------------------------ icons

def _dollar(p, x, y, s, color=INK):
    p.text("$", x, y, s, color=color, font=BOLD)


def icon_money_bag(p):
    p.poly([(-0.55, 0.1), (-0.35, -0.3), (-0.15, -0.45), (0.15, -0.45), (0.35, -0.3), (0.55, 0.1), (0.5, 0.75), (-0.5, 0.75)], fill=(0.85, 0.75, 0.55))
    p.line([(-0.2, -0.5), (0.2, -0.5)], lw=p.lw * 1.3)
    p.poly([(-0.15, -0.5), (-0.3, -0.85), (0, -0.7), (0.3, -0.85), (0.15, -0.5)], fill=(0.85, 0.75, 0.55))
    _dollar(p, 0, 0.22, 0.8, GREEN)


def icon_cash(p):
    for i, dy in enumerate((0.25, 0.05, -0.15)):
        p.rect(-0.8, dy - 0.3, 1.6, 0.55, fill=(0.62, 0.86, 0.6))
    p.circle(0, -0.18, 0.17, fill=(0.85, 0.95, 0.82), lw=p.lw * 0.6)
    _dollar(p, 0, -0.18, 0.3, (0.2, 0.5, 0.2))


def icon_coin(p):
    p.circle(0.05, 0.05, 0.7, fill=(0.85, 0.6, 0.1), stroke=False)
    p.circle(0, 0, 0.7, fill=GOLD)
    p.circle(0, 0, 0.55)
    _dollar(p, 0, 0, 0.8, (0.6, 0.4, 0.05))


def icon_gold(p):
    for (x, y) in ((-0.45, 0.35), (0.45, 0.35), (0, -0.15)):
        p.poly([(x - 0.42, y + 0.3), (x - 0.3, y - 0.2), (x + 0.3, y - 0.2), (x + 0.42, y + 0.3)], fill=YELLOW)


def icon_bank(p):
    p.poly([(-0.85, -0.35), (0, -0.85), (0.85, -0.35)], fill=GRAY)
    for x in (-0.6, -0.2, 0.2, 0.6):
        p.rect(x - 0.08, -0.3, 0.16, 0.85, fill=WHITE)
    p.rect(-0.9, 0.55, 1.8, 0.18, fill=GRAY)
    _dollar(p, 0, -0.52, 0.35)


def icon_company(p):
    p.rect(-0.45, -0.9, 0.9, 1.7, fill=SKY)
    for r in range(5):
        for c in range(3):
            p.rect(-0.33 + c * 0.25, -0.75 + r * 0.28, 0.14, 0.16, fill=WHITE, lw=p.lw * 0.5)
    p.rect(-0.12, 0.5, 0.24, 0.3, fill=BROWN)


def icon_house(p):
    p.rect(-0.6, -0.1, 1.2, 0.85, fill=(0.98, 0.9, 0.75))
    p.poly([(-0.8, -0.05), (0, -0.75), (0.8, -0.05)], fill=RED)
    p.rect(-0.15, 0.3, 0.3, 0.45, fill=BROWN)
    p.rect(0.25, 0.05, 0.22, 0.2, fill=SKY, lw=p.lw * 0.6)


def icon_mansion(p):
    p.rect(-0.95, -0.2, 1.9, 0.95, fill=WHITE)
    p.poly([(-1.0, -0.15), (0, -0.8), (1.0, -0.15)], fill=GRAY)
    for x in (-0.7, -0.4, 0.4, 0.7):
        p.rect(x - 0.1, 0.0, 0.2, 0.25, fill=SKY, lw=p.lw * 0.5)
    p.rect(-0.15, 0.3, 0.3, 0.45, fill=BROWN)
    p.circle(0, -0.4, 0.1, fill=YELLOW, lw=p.lw * 0.5)


def icon_car(p):
    p.poly([(-0.9, 0.3), (-0.8, -0.05), (-0.4, -0.1), (-0.2, -0.45), (0.35, -0.45), (0.55, -0.1), (0.9, 0.0), (0.92, 0.3)], fill=RED)
    p.rect(-0.12, -0.38, 0.38, 0.25, fill=SKY, lw=p.lw * 0.5)
    p.circle(-0.5, 0.35, 0.18, fill=INK)
    p.circle(0.55, 0.35, 0.18, fill=INK)


def icon_yacht(p):
    p.poly([(-0.95, 0.1), (0.95, 0.1), (0.6, 0.5), (-0.7, 0.5)], fill=WHITE)
    p.poly([(-0.5, 0.1), (-0.4, -0.25), (0.45, -0.25), (0.6, 0.1)], fill=WHITE)
    p.line([(0, -0.25), (0, -0.85)])
    p.poly([(0, -0.82), (0.45, -0.45), (0, -0.4)], fill=YELLOW)
    p.line([(-1, 0.65), (-0.6, 0.58), (-0.2, 0.66), (0.2, 0.58), (0.6, 0.66), (1, 0.58)], color=BLUE)


def icon_plane(p):
    p.poly([(-0.9, 0.05), (0.7, -0.08), (0.95, 0.0), (0.7, 0.1), (-0.9, 0.12)], fill=WHITE)
    p.poly([(-0.1, 0.05), (0.15, -0.6), (0.3, -0.6), (0.2, 0.05)], fill=SKY)
    p.poly([(-0.1, 0.1), (0.15, 0.6), (0.3, 0.6), (0.2, 0.1)], fill=SKY)
    p.poly([(-0.85, 0.05), (-0.75, -0.35), (-0.6, -0.35), (-0.6, 0.05)], fill=RED)


def icon_phone(p):
    p.rect(-0.38, -0.85, 0.76, 1.7, fill=INK)
    p.rect(-0.3, -0.7, 0.6, 1.3, fill=SKY, lw=p.lw * 0.4)
    p.circle(0, 0.72, 0.06, fill=WHITE, stroke=False)


def icon_laptop(p):
    p.rect(-0.7, -0.6, 1.4, 0.95, fill=GRAY)
    p.rect(-0.6, -0.5, 1.2, 0.75, fill=SKY, lw=p.lw * 0.5)
    p.poly([(-0.85, 0.35), (0.85, 0.35), (1.0, 0.55), (-1.0, 0.55)], fill=GRAY)


def icon_chart_up(p):
    p.line([(-0.85, -0.85), (-0.85, 0.75), (0.9, 0.75)])
    p.line([(-0.7, 0.5), (-0.35, 0.2), (-0.05, 0.35), (0.3, -0.2), (0.75, -0.7)], lw=p.lw * 1.4, color=GREEN)
    p.poly([(0.75, -0.7), (0.5, -0.65), (0.7, -0.45)], fill=GREEN)


def icon_chart_down(p):
    p.line([(-0.85, -0.85), (-0.85, 0.75), (0.9, 0.75)])
    p.line([(-0.7, -0.6), (-0.35, -0.3), (-0.05, -0.45), (0.3, 0.1), (0.75, 0.55)], lw=p.lw * 1.4, color=RED)
    p.poly([(0.75, 0.55), (0.5, 0.52), (0.72, 0.32)], fill=RED)


def icon_crypto(p):
    p.circle(0, 0, 0.75, fill=(0.97, 0.6, 0.15))
    p.text("B", 0, 0.02, 0.9, color=WHITE, font=BOLD)
    p.line([(-0.08, -0.55), (-0.08, -0.4)], color=WHITE)
    p.line([(0.1, -0.55), (0.1, -0.4)], color=WHITE)


def icon_handcuffs(p):
    p.circle(-0.42, 0.1, 0.32, lw=p.lw * 1.5)
    p.circle(0.42, 0.1, 0.32, lw=p.lw * 1.5)
    p.line([(-0.12, 0.0), (0.0, -0.1), (0.12, 0.0)], lw=p.lw * 1.2)


def icon_prison(p):
    p.rect(-0.75, -0.75, 1.5, 1.5, fill=(0.85, 0.85, 0.87))
    for x in (-0.45, -0.15, 0.15, 0.45):
        p.line([(x, -0.75), (x, 0.75)], lw=p.lw * 1.4)
    p.line([(-0.75, -0.2), (0.75, -0.2)], lw=p.lw * 1.2)


def icon_gavel(p):
    p.rect(-0.8, 0.55, 0.9, 0.2, fill=BROWN)
    p.poly([(-0.05, -0.75), (0.5, -0.2), (0.32, -0.02), (-0.23, -0.57)], fill=BROWN)
    p.line([(0.2, -0.38), (0.85, 0.3)], lw=p.lw * 1.6)


def icon_scale(p):
    p.line([(0, -0.8), (0, 0.7)])
    p.line([(-0.3, 0.7), (0.3, 0.7)], lw=p.lw * 1.3)
    p.line([(-0.7, -0.55), (0.7, -0.55)])
    for x in (-0.7, 0.7):
        p.line([(x, -0.55), (x - 0.2, 0.0)])
        p.line([(x, -0.55), (x + 0.2, 0.0)])
        p.poly([(x - 0.28, 0.0), (x + 0.28, 0.0), (x + 0.15, 0.12), (x - 0.15, 0.12)], fill=YELLOW)


def icon_document(p):
    p.poly([(-0.55, -0.85), (0.3, -0.85), (0.55, -0.6), (0.55, 0.85), (-0.55, 0.85)], fill=WHITE)
    for y in (-0.45, -0.2, 0.05, 0.3):
        p.line([(-0.35, y), (0.35, y)], lw=p.lw * 0.6)
    p.line([(-0.35, 0.6), (-0.1, 0.5), (0.05, 0.65), (0.3, 0.55)], lw=p.lw * 0.7, color=BLUE)


def icon_calendar(p):
    p.rect(-0.7, -0.6, 1.4, 1.35, fill=WHITE)
    p.rect(-0.7, -0.6, 1.4, 0.35, fill=RED)
    for r in range(3):
        for c in range(4):
            p.rect(-0.55 + c * 0.3, -0.1 + r * 0.27, 0.15, 0.13, fill=GRAY, lw=p.lw * 0.4)


def icon_clock(p):
    p.circle(0, 0, 0.75, fill=WHITE)
    p.line([(0, 0), (0, -0.5)], lw=p.lw * 1.2)
    p.line([(0, 0), (0.35, 0.15)], lw=p.lw * 1.2)


def icon_fire(p):
    p.poly([(0, -0.9), (0.45, -0.25), (0.55, 0.3), (0.3, 0.75), (-0.3, 0.75), (-0.55, 0.3), (-0.35, -0.2), (-0.15, 0.05)], fill=(1, 0.55, 0.15))
    p.poly([(0, -0.2), (0.25, 0.25), (0.15, 0.7), (-0.15, 0.7), (-0.25, 0.3)], fill=YELLOW, stroke=False)


def icon_crown(p):
    p.poly([(-0.8, 0.5), (-0.8, -0.4), (-0.4, 0.0), (0, -0.7), (0.4, 0.0), (0.8, -0.4), (0.8, 0.5)], fill=YELLOW)
    p.circle(0, 0.2, 0.1, fill=RED, lw=p.lw * 0.5)


def icon_trophy(p):
    p.poly([(-0.5, -0.75), (0.5, -0.75), (0.4, -0.1), (0.1, 0.15), (-0.1, 0.15), (-0.4, -0.1)], fill=YELLOW)
    p.rect(-0.08, 0.15, 0.16, 0.35, fill=YELLOW)
    p.rect(-0.4, 0.5, 0.8, 0.22, fill=BROWN)


def icon_globe(p):
    p.circle(0, 0, 0.78, fill=SKY)
    p.poly([(-0.5, -0.4), (-0.1, -0.55), (0.0, -0.2), (-0.3, 0.1), (-0.55, -0.05)], fill=GREEN, lw=p.lw * 0.6)
    p.poly([(0.2, 0.1), (0.55, -0.05), (0.6, 0.35), (0.3, 0.55)], fill=GREEN, lw=p.lw * 0.6)


def icon_factory(p):
    p.poly([(-0.9, 0.75), (-0.9, -0.1), (-0.5, -0.4), (-0.5, -0.1), (-0.1, -0.4), (-0.1, -0.1), (0.3, -0.4), (0.3, 0.75)], fill=GRAY)
    p.rect(0.4, -0.85, 0.3, 1.6, fill=RED)
    p.circle(0.65, -1.0, 0.15, fill=WHITE, lw=p.lw * 0.5)


def icon_shop(p):
    p.rect(-0.75, -0.2, 1.5, 0.95, fill=WHITE)
    for i in range(5):
        p.poly([(-0.75 + i * 0.3, -0.5), (-0.45 + i * 0.3, -0.5), (-0.45 + i * 0.3, -0.2), (-0.75 + i * 0.3, -0.2)],
               fill=RED if i % 2 == 0 else WHITE, lw=p.lw * 0.6)
    p.rect(-0.5, 0.05, 0.45, 0.35, fill=SKY, lw=p.lw * 0.6)
    p.rect(0.15, 0.1, 0.35, 0.65, fill=BROWN, lw=p.lw * 0.6)


def icon_bottle(p):
    p.poly([(-0.1, -0.9), (0.1, -0.9), (0.1, -0.45), (0.32, -0.25), (0.32, 0.85), (-0.32, 0.85), (-0.32, -0.25), (-0.1, -0.45)], fill=(0.72, 0.42, 0.15))
    p.rect(-0.25, 0.0, 0.5, 0.45, fill=(0.98, 0.93, 0.8), lw=p.lw * 0.6)


def icon_glove(p):
    p.poly([(-0.5, -0.3), (-0.35, -0.75), (0.3, -0.8), (0.6, -0.4), (0.55, 0.3), (0.3, 0.45), (-0.45, 0.4)], fill=RED)
    p.rect(-0.45, 0.4, 0.75, 0.4, fill=WHITE)


def icon_bulb(p):
    p.circle(0, -0.2, 0.55, fill=YELLOW)
    p.rect(-0.22, 0.35, 0.44, 0.35, fill=GRAY)
    for a in range(5):
        ang = math.pi + a * math.pi / 4
        p.line([(0.75 * math.cos(ang), -0.2 + 0.75 * math.sin(ang)), (0.95 * math.cos(ang), -0.2 + 0.95 * math.sin(ang))])


def icon_question(p):
    p.text("?", 0, 0, 1.7, color=PURPLE, font=BOLD)


def icon_warning(p):
    p.poly([(0, -0.85), (0.85, 0.7), (-0.85, 0.7)], fill=YELLOW)
    p.text("!", 0, 0.15, 0.9, font=BOLD)


def icon_piggy(p):
    p.ellipse(0, 0.05, 0.75, 0.55, fill=(0.98, 0.7, 0.78))
    p.circle(0.7, 0.0, 0.18, fill=(0.98, 0.6, 0.7))
    p.poly([(-0.3, -0.45), (-0.15, -0.75), (0.0, -0.45)], fill=(0.98, 0.7, 0.78))
    p.line([(-0.2, -0.5), (0.2, -0.5)], lw=p.lw * 1.3)
    p.line([(-0.45, 0.55), (-0.45, 0.8)])
    p.line([(0.35, 0.55), (0.35, 0.8)])
    p.circle(0.35, -0.15, 0.05, fill=INK, stroke=False)


def icon_card(p):
    p.rect(-0.85, -0.5, 1.7, 1.05, fill=BLUE)
    p.rect(-0.85, -0.28, 1.7, 0.18, fill=INK, stroke=False)
    p.rect(-0.65, 0.05, 0.35, 0.25, fill=YELLOW, lw=p.lw * 0.5)


def icon_safe(p):
    p.rect(-0.75, -0.75, 1.5, 1.45, fill=GRAY)
    p.circle(0, -0.05, 0.38, fill=WHITE)
    p.line([(0, -0.05), (0.25, -0.25)])
    p.rect(-0.6, 0.7, 0.25, 0.12, fill=INK)
    p.rect(0.35, 0.7, 0.25, 0.12, fill=INK)


def icon_rocket(p):
    p.poly([(0, -0.95), (0.3, -0.45), (0.3, 0.45), (-0.3, 0.45), (-0.3, -0.45)], fill=WHITE)
    p.circle(0, -0.2, 0.13, fill=SKY, lw=p.lw * 0.6)
    p.poly([(-0.3, 0.1), (-0.6, 0.6), (-0.3, 0.45)], fill=RED)
    p.poly([(0.3, 0.1), (0.6, 0.6), (0.3, 0.45)], fill=RED)
    p.poly([(-0.18, 0.5), (0, 0.95), (0.18, 0.5)], fill=(1, 0.55, 0.15))


def icon_broken(p):
    p.poly([(-0.85, -0.6), (-0.05, -0.6), (0.1, -0.2), (-0.1, 0.1), (0.05, 0.6), (-0.85, 0.6)], fill=SKY)
    p.poly([(0.85, -0.6), (0.15, -0.6), (0.3, -0.2), (0.1, 0.1), (0.25, 0.6), (0.85, 0.6)], fill=SKY)


def icon_newspaper(p):
    p.rect(-0.85, -0.65, 1.7, 1.3, fill=WHITE)
    p.rect(-0.7, -0.5, 1.4, 0.25, fill=INK, stroke=False)
    p.rect(-0.7, -0.1, 0.6, 0.55, fill=GRAY, lw=p.lw * 0.5)
    for y in (-0.05, 0.15, 0.35):
        p.line([(0.05, y), (0.7, y)], lw=p.lw * 0.5)


def icon_group(p):
    for x, c in ((-0.55, BLUE), (0.55, GREEN), (0, RED)):
        y = 0.05 if x else -0.05
        p.circle(x, y - 0.35, 0.22, fill=WHITE)
        p.poly([(x - 0.3, y + 0.75), (x - 0.25, y - 0.05), (x + 0.25, y - 0.05), (x + 0.3, y + 0.75)], fill=c)


def icon_handshake(p):
    p.poly([(-0.95, -0.1), (-0.3, -0.2), (0.1, 0.05), (-0.1, 0.3), (-0.95, 0.3)], fill=BLUE)
    p.poly([(0.95, -0.1), (0.3, -0.2), (-0.1, 0.05), (0.1, 0.3), (0.95, 0.3)], fill=GREEN)
    p.ellipse(0, 0.05, 0.3, 0.2, fill=WHITE)


def icon_magnifier(p):
    p.circle(-0.15, -0.15, 0.5, fill=(0.88, 0.95, 1.0), lw=p.lw * 1.4)
    p.line([(0.22, 0.22), (0.75, 0.75)], lw=p.lw * 2.2)


def icon_lemonade(p):
    p.poly([(-0.4, -0.6), (0.4, -0.6), (0.3, 0.8), (-0.3, 0.8)], fill=(1, 0.95, 0.5))
    p.circle(0.35, -0.6, 0.22, fill=YELLOW)
    p.line([(0.1, -0.95), (0.0, -0.4)], color=RED, lw=p.lw * 1.2)


def icon_pizza(p):
    p.poly([(0, 0.85), (-0.7, -0.6), (0.7, -0.6)], fill=YELLOW)
    p.line([(-0.75, -0.65), (0.75, -0.65)], lw=p.lw * 2.2, color=BROWN)
    for x, y in ((-0.2, -0.3), (0.2, -0.25), (0, 0.15)):
        p.circle(x, y, 0.1, fill=RED, lw=p.lw * 0.5)


def icon_arrow(p):
    p.poly([(-0.8, -0.18), (0.3, -0.18), (0.3, -0.45), (0.85, 0.0), (0.3, 0.45), (0.3, 0.18), (-0.8, 0.18)], fill=YELLOW)


def icon_tv(p):
    p.rect(-0.85, -0.55, 1.7, 1.15, fill=INK)
    p.rect(-0.72, -0.43, 1.44, 0.9, fill=SKY, lw=p.lw * 0.4)
    p.line([(-0.3, 0.6), (-0.4, 0.85)])
    p.line([(0.3, 0.6), (0.4, 0.85)])


def icon_shield(p):
    p.poly([(0, -0.85), (0.7, -0.55), (0.6, 0.25), (0, 0.85), (-0.6, 0.25), (-0.7, -0.55)], fill=BLUE)
    p.line([(-0.3, 0.0), (-0.05, 0.25), (0.35, -0.25)], color=WHITE, lw=p.lw * 1.4)


def icon_check(p):
    p.circle(0, 0, 0.75, fill=GREEN)
    p.line([(-0.35, 0.0), (-0.08, 0.3), (0.38, -0.3)], color=WHITE, lw=p.lw * 1.8)


def icon_cross(p):
    p.circle(0, 0, 0.75, fill=RED)
    p.line([(-0.3, -0.3), (0.3, 0.3)], color=WHITE, lw=p.lw * 1.8)
    p.line([(0.3, -0.3), (-0.3, 0.3)], color=WHITE, lw=p.lw * 1.8)


ICONS = {
    "money_bag": icon_money_bag, "cash": icon_cash, "coin": icon_coin, "gold": icon_gold, "bank": icon_bank,
    "company": icon_company, "house": icon_house, "mansion": icon_mansion, "car": icon_car, "yacht": icon_yacht,
    "plane": icon_plane, "phone": icon_phone, "laptop": icon_laptop, "chart_up": icon_chart_up,
    "chart_down": icon_chart_down, "crypto": icon_crypto, "handcuffs": icon_handcuffs, "prison": icon_prison,
    "gavel": icon_gavel, "scale": icon_scale, "document": icon_document, "calendar": icon_calendar,
    "clock": icon_clock, "fire": icon_fire, "crown": icon_crown, "trophy": icon_trophy, "globe": icon_globe,
    "factory": icon_factory, "shop": icon_shop, "bottle": icon_bottle, "boxing_glove": icon_glove,
    "lightbulb": icon_bulb, "question": icon_question, "warning": icon_warning, "piggy_bank": icon_piggy,
    "credit_card": icon_card, "safe": icon_safe, "rocket": icon_rocket, "broken": icon_broken,
    "newspaper": icon_newspaper, "people": icon_group, "handshake": icon_handshake, "magnifier": icon_magnifier,
    "lemonade": icon_lemonade, "pizza": icon_pizza, "arrow": icon_arrow, "tv": icon_tv, "shield": icon_shield,
    "check": icon_check, "cross": icon_cross,
}


def icon(ctx, name, cx, cy, size, seed=5, boil=0):
    fn = ICONS.get(name) or icon_question
    fn(Pen(ctx, cx, cy, size, seed, boil))


# ------------------------------------------------------------------ backgrounds and widgets

_paper_cache = {}


def paper(w, h):
    """Off-white paper with faint grain and a soft vignette (drawn once, then reused)."""
    key = (w, h)
    if key in _paper_cache:
        return _paper_cache[key]
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(*PAPER)
    ctx.paint()
    rng = random.Random(9)
    for _ in range(int(w * h / 900)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a = rng.uniform(0.02, 0.06)
        ctx.set_source_rgba(0.4, 0.35, 0.25, a)
        ctx.rectangle(x, y, 1.6, 1.6)
        ctx.fill()
    g = cairo.RadialGradient(w / 2, h / 2, min(w, h) * 0.35, w / 2, h / 2, max(w, h) * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0.35, 0.28, 0.15, 0.16)
    ctx.set_source(g)
    ctx.paint()
    _paper_cache[key] = surf
    return surf


def bubble(ctx, x, y, w, h, tail_x, tail_y, seed=0, boil=0):
    p = Pen(ctx, x, y, 1, seed, boil, lw=4)
    hw, hh = w / 2, h / 2
    pts = [(-hw, -hh), (hw, -hh), (hw, hh), (tail_x - x + 30 if tail_x > x else -hw + 70, hh),
           (tail_x - x, tail_y - y), (tail_x - x - 10 if tail_x > x else -hw + 30, hh), (-hw, hh)]
    p.wob = 25
    p.poly(pts, fill=WHITE)


def highlight(ctx, x, y, w, h, color=YELLOW, seed=0, boil=0):
    p = Pen(ctx, x, y, 1, seed, boil, lw=0)
    p.wob = 20
    p.poly([(-w / 2, -h / 2 + 4), (w / 2, -h / 2), (w / 2 - 4, h / 2), (-w / 2 + 3, h / 2 - 3)], fill=color, stroke=False)
