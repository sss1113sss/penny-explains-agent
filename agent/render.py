"""Turns a timed script into an animated doodle video (landscape 1920x1080 or Shorts 1080x1920)."""
import math
import os
import re
import subprocess

import cairocffi as cairo

import anim
import cartoon
import doodle as d

FPS = int(os.environ.get("FPS", "24"))


# ------------------------------------------------------------------ easing

def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_back(x):
    x = clamp(x)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease_in_out(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def pop(t, t0, dur=0.38):
    """Scale factor for an element that pops in at t0 (None = not visible yet)."""
    if t < t0:
        return None
    return max(0.0, ease_out_back((t - t0) / dur))


# ------------------------------------------------------------------ layout

class Layout:
    def __init__(self, vertical):
        self.v = vertical
        self.W, self.H = (1080, 1920) if vertical else (1920, 1080)
        if vertical:
            self.cx, self.cy = 540, 810          # main stage centre
            self.stage_w, self.stage_h = 980, 860
            self.sub_y = 1440                    # above Shorts bottom title/buttons overlay (starts ~1530)
            self.sub_size = 86
            self.cap_y = 290                     # below Shorts top controls
            self.cap_size = 92
            self.penny = (175, 1180, 95)
        else:
            self.cx, self.cy = 960, 520
            self.stage_w, self.stage_h = 1500, 700
            self.sub_y = 1012
            self.sub_size = 44
            self.cap_y = 105
            self.cap_size = 66
            self.penny = (150, 880, 85)
        self.u = self.stage_h / 700.0           # unit scale


# ------------------------------------------------------------------ cue timing

def _norm(w):
    return re.sub(r"[^a-z0-9$%]", "", w.lower())


def cue_times(scene, keys):
    """For each key phrase, the time its first word is spoken in this scene (else spread evenly)."""
    words = scene.get("words") or []
    n = len(keys)
    out = []
    start, dur = scene["start"], scene["dur"]
    is_first = scene.get("_i") == 0
    used = -1
    for i, k in enumerate(keys):
        if is_first and i == 0:
            out.append(start)                    # hook scene shows its first visual on frame 0
            continue
        tk = None
        kw = [_norm(x) for x in str(k or "").split() if _norm(x)]
        if kw:
            for j, w in enumerate(words):
                if j <= used:
                    continue
                if _norm(w[0]) == kw[0] or (len(kw[0]) > 4 and _norm(w[0]).startswith(kw[0][:5])):
                    tk, used = w[1], j
                    break
        if tk is None:
            tk = start + 0.15 + dur * 0.7 * (i / max(1, n))
        out.append(max(start + 0.1, tk - 0.1))
    # keep them in order and inside the scene
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] + 0.25)
    return [min(x, start + dur - 0.3) for x in out]


# ------------------------------------------------------------------ number count-up

NUM_RE = re.compile(r"^(.*?)(\d[\d,]*(?:\.\d+)?)(.*)$")


def count_up(text, x):
    m = NUM_RE.match(text or "")
    if not m:
        return text
    pre, num, suf = m.groups()
    val = float(num.replace(",", ""))
    decimals = len(num.split(".")[1]) if "." in num else 0
    cur = val * ease_in_out(x)
    if decimals:
        s = f"{cur:,.{decimals}f}" if "," in num else f"{cur:.{decimals}f}"
    else:
        s = f"{int(round(cur)):,}" if "," in num else str(int(round(cur)))
    return pre + s + suf


# ------------------------------------------------------------------ scene drawers
# each gets (ctx, L, sc, t, boil) where t is absolute time

def _label(ctx, text, x, y, size, max_w, color=d.INK):
    size = d.fit_text(ctx, text, max_w, size)
    d.draw_text(ctx, text, x, y, size, color)


def _scaled(ctx, x, y, s, fn):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.translate(-x, -y)
    fn()
    ctx.restore()


def draw_icons(ctx, L, sc, t, boil):
    items = (sc.get("icons") or ["question"])[:3]
    labels = (sc.get("labels") or []) + [""] * 3
    n = len(items)
    times = cue_times(sc, labels[:n] if any(labels[:n]) else items)
    if L.v:
        pos = [(L.cx, L.cy - 300 + i * 300) for i in range(n)] if n == 3 else \
              [(L.cx, L.cy - 180 + i * 360) for i in range(n)] if n == 2 else [(L.cx, L.cy)]
        size = 120 if n > 1 else 220
    else:
        gap = L.stage_w / n
        pos = [(L.cx - L.stage_w / 2 + gap * (i + 0.5), L.cy - 20) for i in range(n)]
        size = 150 if n > 1 else 220
    if L.v and n > 1:   # vertical: icon on the left, label on the right, rows
        pos = [(L.cx - 230, L.cy - (n - 1) * 140 + i * 280) for i in range(n)]
        size = 110
    for i, (name, (x, y)) in enumerate(zip(items, pos)):
        s = pop(t, times[i])
        if s is None:
            continue
        if sc.get("flow") and i > 0 and not L.v:
            ax = (pos[i - 1][0] + x) / 2
            _scaled(ctx, ax, y, s, lambda ax=ax, i=i: d.icon(ctx, "arrow", ax, y, 45, seed=90 + i, boil=boil))
        _scaled(ctx, x, y, s, lambda name=name, x=x, y=y, i=i: d.icon(ctx, name, x, y, size, seed=10 + i, boil=boil))
        if not labels[i]:
            continue
        if L.v and n > 1:
            _lab_left(ctx, labels[i], x + 140, y - 10, 52, 470)
        else:
            _label(ctx, labels[i], x, y + size + 45, 50, (L.stage_w / n - 30) if not L.v else 900)


def draw_big_number(ctx, L, sc, t, boil):
    num = str(sc.get("number") or "")
    is_first = sc.get("_i") == 0
    if is_first:
        t0, s, txt = sc["start"], 1.0, num       # show the real hook number on frame 0 (not $0/$1)
    else:
        t0 = cue_times(sc, [sc.get("number")])[0] - 0.2
        s = pop(t, t0, 0.28)
        if s is None:
            return
        txt = count_up(num, clamp((t - t0) / 0.7))
    max_w = L.stage_w * (0.92 if L.v else 0.90)
    size = d.fit_text(ctx, num, max_w, 210 if not L.v else 245, d.BOLD)
    ic = sc.get("icon")
    y = L.cy - (20 if ic else 0)
    tw = d.text_size(ctx, num, size, d.BOLD)[0]
    d.highlight(ctx, L.cx, y + 10, tw + 64, size * 0.78, color=_hi_color(sc), seed=3, boil=boil)
    _scaled(ctx, L.cx, y, s, lambda: d.draw_text(ctx, txt, L.cx, y, size, d.INK, d.BOLD, outline=d.WHITE, ow=10))
    lab = sc.get("label") or ""
    if lab and (is_first or t > t0 + 0.15):
        ls = d.fit_text(ctx, lab, max_w, 60 if not L.v else 62)
        d.draw_text(ctx, lab, L.cx, y + size * 0.78, ls, d.INK, outline=d.WHITE, ow=6)
    if ic:
        s2 = 1.0 if is_first else pop(t, t0 + 0.25)
        if s2:
            ix, iy = (L.cx, y - size * 0.98) if L.v else (L.cx + tw / 2 + 120, y - 90)
            if not L.v and ix > L.W - 140:
                ix, iy = L.cx, y - size * 0.98
            _scaled(ctx, ix, iy, s2, lambda: d.icon(ctx, ic, ix, iy, 92 if L.v else 85, seed=40, boil=boil))


def draw_versus(ctx, L, sc, t, boil):
    left, right = sc.get("left") or {}, sc.get("right") or {}
    times = cue_times(sc, [left.get("label"), right.get("label")])
    if L.v:
        spots = [(L.cx, L.cy - 330), (L.cx, L.cy + 240)]
        vs_xy = (L.cx, L.cy)
    else:
        spots = [(L.cx - 430, L.cy - 10), (L.cx + 430, L.cy - 10)]
        vs_xy = (L.cx, L.cy)
    for i, (side, (x, y)) in enumerate(zip((left, right), spots)):
        s = pop(t, times[i])
        if s is None:
            continue
        color = d.GREEN if i == 0 else d.RED
        if side.get("color") in ("green", "red", "blue", "yellow"):
            color = {"green": d.GREEN, "red": d.RED, "blue": d.BLUE, "yellow": d.YELLOW}[side["color"]]
        _scaled(ctx, x, y, s, lambda side=side, x=x, y=y, i=i: d.icon(ctx, side.get("icon") or "question", x, y - 30, 150, seed=50 + i, boil=boil))
        if side.get("label"):
            _label(ctx, side["label"], x, y + (175 if not L.v else 150), 54, 640 if not L.v else 760, color)
    if t > min(times) + 0.3:
        p = d.Pen(ctx, vs_xy[0], vs_xy[1], 70, 77, boil)
        p.circle(0, 0, 0.9, fill=d.YELLOW)
        d.draw_text(ctx, "VS", vs_xy[0], vs_xy[1] + 4, 64, d.INK, d.BOLD)


TRENDS = {
    "up": [0.1, 0.18, 0.15, 0.35, 0.45, 0.62, 0.7, 0.92],
    "down": [0.92, 0.85, 0.88, 0.6, 0.5, 0.32, 0.2, 0.06],
    "up_down": [0.1, 0.3, 0.5, 0.75, 0.95, 0.6, 0.25, 0.08],
    "down_up": [0.85, 0.6, 0.35, 0.12, 0.2, 0.45, 0.7, 0.95],
    "flat": [0.5, 0.52, 0.48, 0.5, 0.53, 0.49, 0.51, 0.5],
}


def draw_chart(ctx, L, sc, t, boil):
    vals = TRENDS.get(sc.get("trend"), TRENDS["up"])
    t0 = sc["start"] + 0.2
    w, h = (L.stage_w * 0.8, L.stage_h * 0.62) if not L.v else (760, 600)
    x0, y0 = L.cx - w / 2, L.cy + h / 2 - 30
    p = d.Pen(ctx, 0, 0, 1, 61, boil, lw=6)
    p.wob = 200
    p.line([(x0, y0 - h - 20), (x0, y0), (x0 + w + 20, y0)])
    prog = clamp((t - t0) / max(1.2, sc["dur"] * 0.55))
    n = len(vals) - 1
    pts = [(x0 + 30 + (w - 60) * i / n, y0 - 20 - (h - 40) * v) for i, v in enumerate(vals)]
    k = prog * n
    shown = pts[:int(k) + 1]
    if int(k) < n:
        a, b = pts[int(k)], pts[int(k) + 1]
        f = k - int(k)
        shown = shown + [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)]
    end_up = vals[-1] >= vals[0]
    color = d.GREEN if end_up else d.RED
    if len(shown) >= 2:
        q = d.Pen(ctx, 0, 0, 1, 62, boil, lw=11)
        q.wob = 150
        q.line(shown, color=color)
        hx, hy = shown[-1]
        q.circle(hx, hy, 13, fill=color)
    lab = sc.get("label")
    if lab:
        _label(ctx, lab, L.cx, y0 - h - 50 if not L.v else y0 - h - 60, 58, w)
    for key, i in (("start_label", 0), ("end_label", n)):
        txt = sc.get(key)
        if txt and prog * n >= i:
            px, py = pts[i]
            yy = py - 55 if vals[i] < 0.8 else py + 55
            _label(ctx, txt, min(max(px, x0 + 120), x0 + w - 100), yy, 46, 300)


def draw_person(ctx, L, sc, t, boil):
    pr = sc.get("person") or {}
    t0 = sc["start"] + 0.05
    s = 1.0 if sc.get("_i") == 0 else pop(t, t0, 0.32)
    if s is None:
        return
    color = {"green": d.GREEN, "red": d.RED, "blue": d.BLUE, "black": d.INK, "purple": d.PURPLE,
             "yellow": d.YELLOW, "gray": d.GRAY}.get(pr.get("color"), d.BLUE)
    if L.v:
        px, py, size = L.cx - 150, L.cy + 200, 250
    else:
        px, py, size = L.cx - 330, L.cy + 85, 255
    _scaled(ctx, px, py + size, s, lambda: d.person(
        ctx, px, py, size, t=t, emotion=pr.get("emotion", "neutral"), pose=pr.get("pose", "idle"),
        hat=pr.get("hat"), color=color, hair=pr.get("hair"), glasses=bool(pr.get("glasses")), seed=21, boil=boil))
    name = pr.get("name")
    ny = py - size * 1.42 if pr.get("hat") in ("top_hat", "crown") else py - size * 1.05
    if name:
        ny = py - size * 1.42 if pr.get("hat") in ("top_hat", "crown") else py - size * 1.05
        tw = d.text_size(ctx, name, 52)[0]
        d.highlight(ctx, px, ny, tw + 40, 62, seed=22, boil=boil)
        d.draw_text(ctx, name, px, ny, 52)
    ic = sc.get("icon")
    times = cue_times(sc, [sc.get("icon_cue") or ic, sc.get("bubble")])
    if ic:
        s2 = pop(t, times[0])
        if s2:
            ix, iy = (px + 290, py - 20) if L.v else (px + 420, py - 20)
            _scaled(ctx, ix, iy, s2, lambda: d.icon(ctx, ic, ix, iy, 140 if not L.v else 120, seed=23, boil=boil))
    bub = sc.get("bubble")
    if bub and t >= times[1]:
        size_b = 46
        maxw = 520 if not L.v else 600
        lines = d.wrap(ctx, bub, maxw, size_b)[:3]
        bw = max(d.text_size(ctx, ln, size_b)[0] for ln in lines) + 70
        bh = len(lines) * size_b * 1.15 + 50
        if L.v:
            bx, by = L.cx, ny - (45 if name else 0) - bh / 2
        else:
            bx = px + 520 if ic else px + bw / 2 + 60
            by = py - size * 1.05 if ic else py - size * 0.75
            bx = min(bx, L.W - bw / 2 - 30)
        d.bubble(ctx, bx, by, bw, bh, px + 60, py - size * 0.6, seed=24, boil=boil)
        for i, ln in enumerate(lines):
            d.draw_text(ctx, ln, bx, by - bh / 2 + 25 + size_b * 0.6 + i * size_b * 1.15, size_b)


def draw_timeline(ctx, L, sc, t, boil):
    pts = (sc.get("points") or [])[:4]
    if not pts:
        return
    n = len(pts)
    times = cue_times(sc, [p.get("year") for p in pts])
    p = d.Pen(ctx, 0, 0, 1, 70, boil, lw=7)
    p.wob = 200
    if L.v:
        x0, y_top, y_bot = L.cx - 250, L.cy - 330, L.cy + 330
        p.line([(x0, y_top - 40), (x0, y_bot + 40)])
        for i, pt in enumerate(pts):
            s = pop(t, times[i])
            if s is None:
                continue
            y = y_top + (y_bot - y_top) * (i / max(1, n - 1))
            q = d.Pen(ctx, x0, y, 26 * s, 71 + i, boil)
            q.circle(0, 0, 0.9, fill=d.YELLOW)
            d.draw_text(ctx, str(pt.get("year", "")), x0 + 60, y - 30, 62, d.INK, d.BOLD, anchor="left")
            _lab_left(ctx, pt.get("label", ""), x0 + 60, y + 35, 44, 520)
    else:
        y = L.cy + 20
        x0, x1 = L.cx - L.stage_w * 0.42, L.cx + L.stage_w * 0.42
        p.line([(x0 - 40, y), (x1 + 40, y)])
        for i, pt in enumerate(pts):
            s = pop(t, times[i])
            if s is None:
                continue
            x = x0 + (x1 - x0) * (i / max(1, n - 1)) if n > 1 else L.cx
            q = d.Pen(ctx, x, y, 28 * s, 71 + i, boil)
            q.circle(0, 0, 0.9, fill=d.YELLOW)
            d.draw_text(ctx, str(pt.get("year", "")), x, y - 85, 70, d.INK, d.BOLD)
            lines = d.wrap(ctx, pt.get("label", ""), (x1 - x0) / max(1, n - 1) - 30 if n > 1 else 600, 44)[:3]
            for k, ln in enumerate(lines):
                d.draw_text(ctx, ln, x, y + 80 + k * 50, 44)
        if sc.get("icon"):
            pass


def _lab_left(ctx, text, x, y, size, max_w):
    lines = d.wrap(ctx, text, max_w, size)[:2]
    for k, ln in enumerate(lines):
        d.draw_text(ctx, ln, x, y + k * size * 1.1, size, anchor="left")


def draw_headline(ctx, L, sc, t, boil):
    t0 = sc["start"] + 0.1
    s = 1.0 if sc.get("_i") == 0 else pop(t, t0, 0.28)
    if s is None:
        return
    w, h = (1250, 560) if not L.v else (800, 760)
    ctx.save()
    ctx.translate(L.cx, L.cy)
    ctx.rotate(math.radians(-2.5))
    ctx.scale(s, s)
    p = d.Pen(ctx, 0, 0, 1, 80, boil, lw=6)
    p.wob = 200
    p.rect(-w / 2, -h / 2, w, h, fill=d.WHITE)
    paper_name = (sc.get("source") or "THE DAILY NEWS").upper()[:28]
    d.draw_text(ctx, paper_name, 0, -h / 2 + 60, 50, d.INK, d.BOLD)
    p.line([(-w / 2 + 40, -h / 2 + 105), (w / 2 - 40, -h / 2 + 105)], lw=4)
    head = (sc.get("headline") or "").upper()
    size = 92 if not L.v else 84
    lines = d.wrap(ctx, head, w - 100, size, d.BOLD)
    while len(lines) > 3 and size > 40:
        size *= 0.9
        lines = d.wrap(ctx, head, w - 100, size, d.BOLD)
    for i, ln in enumerate(lines[:4]):
        d.draw_text(ctx, ln, 0, -h / 2 + 175 + i * size * 1.05, size, d.INK, d.BOLD)
    yb = -h / 2 + 175 + len(lines[:4]) * size * 1.05
    for k in range(3):
        yy = yb + 20 + k * 34
        if yy < h / 2 - 30:
            p.line([(-w / 2 + 60, yy), (w / 2 - 60 - k * 120, yy)], lw=3, color=d.GRAY)
    ctx.restore()


def draw_list(ctx, L, sc, t, boil):
    items = (sc.get("items") or [])[:4]
    title = sc.get("title") or ""
    times = cue_times(sc, items)
    size = 56 if not L.v else 54
    y = L.cy - (len(items) * 110) / 2 + 40
    x = L.cx - (L.stage_w * 0.4 if not L.v else 340)
    if title:
        _label(ctx, title, L.cx, y - 90, 66, L.stage_w)
    for i, it in enumerate(items):
        s = pop(t, times[i])
        if s is None:
            continue
        mark = sc.get("mark", "check")
        _scaled(ctx, x, y + i * 110, s, lambda i=i: d.icon(ctx, mark if mark in ("check", "cross") else "check",
                                                         x, y + i * 110, 34, seed=90 + i, boil=boil))
        lines = d.wrap(ctx, it, (L.stage_w * 0.78 if not L.v else 640), size)[:2]
        for k, ln in enumerate(lines):
            d.draw_text(ctx, ln, x + 70, y + i * 110 + k * size * 1.0 - (len(lines) - 1) * size * 0.5, size, anchor="left")


def draw_narrator(ctx, L, sc, t, boil):
    pn = sc.get("penny") or {}
    ic = sc.get("icon")
    t0 = sc["start"]
    s = 1.0 if sc.get("_i") == 0 else (pop(t, t0, 0.3) or 0)
    if L.v:
        px, py, size = (L.cx, L.cy + 60, 260) if not ic else (L.cx - 110, L.cy + 170, 190)
    else:
        px, py, size = (L.cx, L.cy + 20, 240) if not ic else (L.cx - 300, L.cy + 30, 230)
    _scaled(ctx, px, py, s, lambda: d.penny(ctx, px, py, size, t=t, emotion=pn.get("emotion", "happy"),
                                            pose=pn.get("pose", "point" if ic else "idle"), seed=1, boil=boil))
    if ic:
        tc = cue_times(sc, [sc.get("icon_cue") or ic])[0]
        s2 = 1.0 if sc.get("_i") == 0 else pop(t, tc)
        if s2:
            ix, iy = (L.cx + 170, L.cy - 200) if L.v else (L.cx + 330, L.cy - 10)
            _scaled(ctx, ix, iy, s2, lambda: d.icon(ctx, ic, ix, iy, 180 if not L.v else 150, seed=31, boil=boil))


DRAWERS = {"icons": draw_icons, "big_number": draw_big_number, "versus": draw_versus, "chart": draw_chart,
           "person": draw_person, "timeline": draw_timeline, "headline": draw_headline, "list": draw_list,
           "narrator": draw_narrator}


# ------------------------------------------------------------------ caption, subtitles, Penny corner

def draw_caption(ctx, L, sc, t, boil):
    cap = (sc.get("caption") or "").upper()
    if not cap:
        return
    s = 1.0 if sc.get("_i") == 0 else pop(t, sc["start"] + 0.05, 0.28)
    if s is None:
        return
    size = d.fit_text(ctx, cap, L.W - 140, L.cap_size, d.BOLD)
    tw = d.text_size(ctx, cap, size, d.BOLD)[0]

    def f():
        d.highlight(ctx, L.W / 2, L.cap_y + 4, tw + 54, size * 0.96, color=_hi_color(sc), seed=97, boil=boil)
        d.draw_text(ctx, cap, L.W / 2, L.cap_y, size, d.INK, d.BOLD, outline=d.WHITE, ow=8)
    _scaled(ctx, L.W / 2, L.cap_y, s, f)


def build_chunks(words, max_words=6):
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.!?,;:]$", w[0]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return [(c[0][1], c[-1][2], c) for c in chunks]


def draw_subs(ctx, L, chunks, t, ci):
    """Subtitles: bold outlined uppercase for Shorts (readable on mute), clean strip for landscape."""
    while ci < len(chunks) - 1 and t >= chunks[ci + 1][0]:
        ci += 1
    st, en, ws = chunks[ci]
    if t < st - 0.05 or t > en + 0.6:
        return ci
    if L.v:
        texts = [w[0].upper() for w in ws]
        line = " ".join(texts)
        size = d.fit_text(ctx, line, L.W - 140, L.sub_size, d.BOLD)
        ctx.select_font_face(d.BOLD)
        ctx.set_font_size(size)
        space = max(ctx.text_extents(" ")[4] * 1.6, size * 0.34)
        widths = [ctx.text_extents(tx)[4] for tx in texts]
        total = sum(widths) + space * (len(texts) - 1)
        x = L.W / 2 - total / 2
        for w, tx, wd in zip(ws, texts, widths):
            active = w[1] <= t < w[2] + 0.08
            col = d.YELLOW if active else d.WHITE
            ws_sz = size * (1.08 if active else 1.0)
            d.draw_text(ctx, tx, x + wd / 2, L.sub_y, ws_sz, col, d.BOLD, anchor="center", outline=d.INK, ow=11)
            x += wd + space
        return ci
    size = L.sub_size
    texts = [w[0] for w in ws]
    line = " ".join(texts)
    size = d.fit_text(ctx, line, L.W - 160, size)
    ctx.select_font_face(d.HAND)
    ctx.set_font_size(size)
    space = ctx.text_extents(" ")[4]
    widths = [ctx.text_extents(x)[4] for x in texts]
    total = sum(widths) + space * (len(texts) - 1)
    x = L.W / 2 - total / 2
    # soft paper strip behind the line so it stays readable over drawings
    ctx.set_source_rgba(*d.PAPER, 0.85)
    r = size * 0.35
    bx, by, bw, bh = x - 24, L.sub_y - size * 0.75, total + 48, size * 1.45
    ctx.new_sub_path()
    ctx.arc(bx + bw - r, by + r, r, -math.pi / 2, 0)
    ctx.arc(bx + bw - r, by + bh - r, r, 0, math.pi / 2)
    ctx.arc(bx + r, by + bh - r, r, math.pi / 2, math.pi)
    ctx.arc(bx + r, by + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()
    ctx.fill()
    base = L.sub_y + size * 0.3
    for w, wd in zip(ws, widths):
        active = w[1] <= t < w[2] + 0.05
        if active:
            ctx.set_source_rgba(*d.YELLOW, 0.9)
            ctx.rectangle(x - 4, base - size * 0.12, wd + 8, size * 0.28)
            ctx.fill()
        ctx.move_to(x, base)
        ctx.set_source_rgb(*d.INK)
        ctx.show_text(w[0])
        x += wd + space
    return ci


def draw_penny_corner(ctx, L, sc, t, boil):
    if sc.get("type") == "narrator" or sc.get("hide_penny") or L.v:
        return
    pn = sc.get("penny") or {}
    x, y, s = L.penny
    d.penny(ctx, x, y, s, t=t, emotion=pn.get("emotion", "happy"), pose=pn.get("pose", "point"), seed=2, boil=boil)


# ------------------------------------------------------------------ frame + video

BG = [
    (0.52, 0.76, 1.0),   # crisp sky blue
    (1.0, 0.62, 0.68),   # coral pink
    (0.48, 0.86, 0.66),  # fresh mint
    (0.74, 0.64, 1.0),   # lavender
    (1.0, 0.72, 0.46),   # warm peach
    (1.0, 0.84, 0.32),   # sunny yellow
]


def _bg_color(sc):
    return BG[(sc.get("_i", 0) + sc.get("_bg", 0)) % len(BG)]


def _hi_color(sc):
    """Avoid yellow-on-yellow highlight strips when a scene uses the sunny yellow wash."""
    r, g, _ = _bg_color(sc)
    return d.WHITE if (r > 0.95 and g > 0.78) else d.YELLOW


def _bg_offset(scenes):
    """Deterministic per-video palette shift (keeps scene 0 on one of the 4 sharpest non-yellow tints)."""
    seed_txt = str((scenes[0].get("narration") if scenes else "") or "")
    return sum((i + 1) * ord(ch) for i, ch in enumerate(seed_txt)) % 4


def draw_background(ctx, L, sc, boil):
    """Every scene gets its own colour wash and a soft light blob, so cuts pop and highlights stay legible."""
    i = sc.get("_i", 0)
    col = _bg_color(sc)
    ctx.set_source_rgba(*col, 0.50)
    ctx.paint()
    p = d.Pen(ctx, L.cx, L.cy, min(L.W, L.H) * 0.42, 500 + i, boil // 2)
    p.wob = 3
    blob = tuple(c + (1.0 - c) * 0.48 for c in col)
    p.circle(0, 0, 1.0, fill=blob, stroke=False, seg=28)
    # a few doodle sparkles in the corners
    for k, (x, y) in enumerate(((0.08, 0.16), (0.92, 0.2), (0.9, 0.78), (0.1, 0.7))):
        q = d.Pen(ctx, L.W * x, L.H * y, 18, 600 + i * 7 + k, boil)
        q.line([(-1, 0), (1, 0)], lw=4, color=d.WHITE)
        q.line([(0, -1), (0, 1)], lw=4, color=d.WHITE)


def draw_board_content(ctx, L, sc, t, boil):
    if sc.get("anim"):
        ctx.save()
        try:
            anim.draw_scene(ctx, L, sc, t, boil)
        except Exception as e:          # a broken custom animation never stops the video
            print("Анимация сцены", sc.get("_i"), "сломалась, рисую обычную:", repr(e)[:120])
            sc.pop("anim", None)
        ctx.restore()
    if not sc.get("anim"):
        DRAWERS.get(sc.get("type"), draw_narrator)(ctx, L, sc, t, boil)


def draw_frame_cartoon(ctx, L, sc, t, chunks, ci, boil):
    """Cartoon look (like StoryPulse): a drawn place, Penny and people with faces, a whiteboard for the graphics."""
    local = t - sc["start"]
    k = clamp(local / max(sc["dur"], 0.1))
    zoom = 1.0 + 0.05 * k if sc.get("_i", 0) % 2 == 0 else 1.05 - 0.05 * k
    shake = 0
    if sc.get("type") == "big_number" and (0.04 < local < 0.28 if sc.get("_i", 0) == 0 else 0.12 < local < 0.40):
        shake = math.sin(local * 90) * 6
    sc["_tint"] = _bg_color(sc)
    ctx.save()
    ctx.translate(L.W / 2 + shake, L.H / 2)
    ctx.scale(zoom, zoom)
    ctx.translate(-L.W / 2, -L.H / 2)
    cartoon.draw_background(ctx, L, sc)
    cartoon.draw_scene(ctx, L, sc, t, boil, lambda: draw_board_content(ctx, L, sc, t, boil))
    ctx.restore()
    draw_caption(ctx, L, sc, t, boil)
    return draw_subs(ctx, L, chunks, t, ci)


def draw_frame(ctx, L, sc, t, chunks, ci, boil):
    if sc.get("_cart"):
        return draw_frame_cartoon(ctx, L, sc, t, chunks, ci, boil)
    ctx.set_source_surface(d.paper(L.W, L.H))
    ctx.paint()
    draw_background(ctx, L, sc, boil)
    local = t - sc["start"]
    is_first = sc.get("_i", 0) == 0
    # no slide-in on scene 0 so frame 0 is centered and never clipped off the edge
    slide = 0 if is_first else ((1 - ease_in_out(local / 0.20)) * (L.W * 0.08) if local < 0.20 else 0)
    k = clamp(local / max(sc["dur"], 0.1))
    zoom = 1.0 + 0.07 * k if sc.get("_i", 0) % 2 == 0 else 1.07 - 0.07 * k
    shake = 0
    if sc.get("type") == "big_number" and (0.04 < local < 0.28 if is_first else 0.12 < local < 0.40):
        shake = math.sin(local * 90) * 7
    ctx.save()
    ctx.translate(L.W / 2 + slide + shake, L.H / 2)
    ctx.scale(zoom, zoom)
    ctx.translate(-L.W / 2, -L.H / 2)
    s = 1.12 if L.v else 1.14          # fill the frame without clipping wide elements during zoom
    ctx.translate(L.cx, L.cy)
    ctx.scale(s, s)
    ctx.translate(-L.cx, -L.cy)
    draw_board_content(ctx, L, sc, t, boil)
    ctx.restore()
    draw_caption(ctx, L, sc, t, boil)
    draw_penny_corner(ctx, L, sc, t, boil)
    return draw_subs(ctx, L, chunks, t, ci)


def render_video(scenes, audio_path, out_path, vertical=False, fps=FPS, watermark=None):
    """scenes: list with start, dur, type... and words [(text, start, end)] in absolute time."""
    L = Layout(vertical)
    off = _bg_offset(scenes)
    from script import TEXT_KEYS, _flat_text
    for i, sc in enumerate(scenes):
        sc["_i"] = i
        sc["_bg"] = off
        for k in TEXT_KEYS:  # last guard: a text field Gemini returned as an object must not crash the render
            if k in sc and not isinstance(sc[k], (str, int, float, type(None))):
                sc[k] = _flat_text(sc[k])
    anim.check_scenes(scenes, L)
    if cartoon.enabled():
        cartoon.prepare(scenes)
    total = scenes[-1]["start"] + scenes[-1]["dur"]
    words = [w for sc in scenes for w in (sc.get("words") or [])]
    chunks = build_chunks(words, 3 if vertical else 7) or [(0, 0, [("", 0, 0)])]
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, L.W, L.H)
    ctx = cairo.Context(surf)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{L.W}x{L.H}",
           "-r", str(fps), "-i", "-", "-i", audio_path, "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-ar", "44100", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(math.ceil(total * fps))
    si, ci = 0, 0
    for f in range(n):
        t = f / fps
        while si < len(scenes) - 1 and t >= scenes[si + 1]["start"]:
            si += 1
        boil = int(t * 8)
        ci = draw_frame(ctx, L, scenes[si], t, chunks, ci, boil)
        if watermark:
            ctx.set_source_rgba(*d.INK, 0.35)
            d.draw_text(ctx, watermark, L.W - 30, 40, 30, d.INK, anchor="right")
        surf.flush()
        proc.stdin.write(bytes(surf.get_data()))
        if f % (fps * 30) == 0:
            print(f"  кадр {f}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return out_path


def still(scenes, t, path, vertical=False):
    """One frame as PNG (for checks)."""
    L = Layout(vertical)
    off = _bg_offset(scenes)
    for i, sc in enumerate(scenes):
        sc["_i"] = i
        sc["_bg"] = off
    if cartoon.enabled():
        cartoon.prepare(scenes)
    words = [w for sc in scenes for w in (sc.get("words") or [])]
    chunks = build_chunks(words, 3 if vertical else 7) or [(0, 0, [("", 0, 0)])]
    si = 0
    while si < len(scenes) - 1 and t >= scenes[si + 1]["start"]:
        si += 1
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, L.W, L.H)
    ctx = cairo.Context(surf)
    draw_frame(ctx, L, scenes[si], t, chunks, 0, int(t * 8))
    surf.write_to_png(path)
