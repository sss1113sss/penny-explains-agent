"""Flat cartoon art (cairo): characters and rooms, the same style as the StoryPulse agent.

Everything is drawn by code, so:
  * a character looks the same in every scene;
  * no image API, no limits, no cost.
"""
import math
import random
from functools import lru_cache

import cairocffi as cairo

OUTLINE = (0.17, 0.17, 0.17)

NAMED = {
    "black": "#2b2b2b", "dark_brown": "#4a2f1d", "brown": "#7a4b2a", "light_brown": "#a8754a",
    "blonde": "#e8c46a", "ginger": "#e0662c", "red": "#c8352e", "orange": "#ef8a2b",
    "gray": "#9a9a9a", "grey": "#9a9a9a", "white": "#f2f2f2", "silver": "#c9c9c9",
    "blue": "#2f5fa8", "navy": "#24365e", "light_blue": "#7fb2e5", "green": "#4f8a3c",
    "dark_green": "#2e5a35", "olive": "#6b7036", "purple": "#6a46a0", "pink": "#e88aa8",
    "yellow": "#f0c93a", "beige": "#d9c4a0", "maroon": "#7a2a33", "teal": "#2a8a8a",
    "khaki": "#a69a6a", "denim": "#3b5b8a", "charcoal": "#3a3d42",
}

SKIN = {"light": "#f3cfae", "fair": "#f6d9bf", "tan": "#d9a77c", "olive": "#c89a6e",
        "brown": "#9c6a45", "dark": "#6e4a32"}


def hex_rgb(c, default="#888888"):
    if not c:
        c = default
    c = str(c).strip().lower().replace(" ", "_")
    c = NAMED.get(c, c)
    if not c.startswith("#") or len(c) != 7:
        rnd = random.Random(c)
        return (rnd.uniform(0.2, 0.8), rnd.uniform(0.2, 0.8), rnd.uniform(0.2, 0.8))
    return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))


def shade(rgb, k):
    return tuple(max(0, min(1, v * k)) for v in rgb)


def surface_to_pil(surf):
    from PIL import Image          # only for quick checks; the video path stays on cairo
    surf.flush()
    w, h = surf.get_width(), surf.get_height()
    return Image.frombuffer("RGBA", (w, h), bytes(surf.get_data()), "raw", "BGRa", surf.get_stride(), 1)


def rrect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def fill_stroke(cr, rgb, lw):
    cr.set_source_rgb(*rgb)
    cr.fill_preserve()
    cr.set_source_rgb(*OUTLINE)
    cr.set_line_width(lw)
    cr.stroke()


# --------------------------------------------------------------------------- персонажи

AGE_PROPS = {
    # высота в px, радиус головы (доля высоты), верх торса, низ торса, ширина торса
    "kid":   dict(h=400, head=0.150, torso_top=0.37, torso_bot=0.64, torso_w=0.25),
    "teen":  dict(h=470, head=0.125, torso_top=0.31, torso_bot=0.61, torso_w=0.25),
    "adult": dict(h=530, head=0.108, torso_top=0.265, torso_bot=0.585, torso_w=0.27),
    "old":   dict(h=510, head=0.110, torso_top=0.27, torso_bot=0.59, torso_w=0.28),
}


def _hair(cr, style, cx, cy, r, col, lw, back):
    """back=True рисует заднюю часть (длинные волосы), иначе переднюю."""
    if style == "bald":
        if not back:
            for s in (-1, 1):
                cr.arc(cx + s * 0.92 * r, cy - 0.1 * r, 0.22 * r, 0, 2 * math.pi)
                fill_stroke(cr, col, lw)
        return
    if back:
        if style in ("long", "curly_long"):
            rrect(cr, cx - 1.12 * r, cy - 0.5 * r, 2.24 * r, 1.95 * r, 0.6 * r)
            fill_stroke(cr, col, lw)
        if style == "ponytail":
            cr.arc(cx + 1.05 * r, cy + 0.05 * r, 0.38 * r, 0, 2 * math.pi)
            fill_stroke(cr, col, lw)
        if style == "bun":
            cr.arc(cx, cy - 1.12 * r, 0.42 * r, 0, 2 * math.pi)
            fill_stroke(cr, col, lw)
        return
    # верхняя «шапка» волос с чёлкой
    R = 1.07 * r
    cr.new_path()
    cr.arc(cx, cy, R, math.pi * 0.98, math.pi * 2.02)
    fringe_y = cy - 0.22 * r
    n = 5
    x_right, x_left = cx + R, cx - R
    cr.line_to(x_right, cy + (0.25 * r if style in ("long", "curly_long") else 0.0))
    for i in range(n, -1, -1):
        x = x_left + (x_right - x_left) * i / n
        y = fringe_y + (0.12 * r if i % 2 else -0.02 * r)
        cr.line_to(x, y)
    cr.line_to(x_left, cy + (0.25 * r if style in ("long", "curly_long") else 0.0))
    cr.close_path()
    fill_stroke(cr, col, lw)
    if style == "spiky":
        for i in range(5):
            a = math.pi * (1.15 + 0.17 * i)
            bx, by = cx + R * math.cos(a), cy + R * math.sin(a)
            tx, ty = cx + 1.45 * r * math.cos(a + 0.05), cy + 1.45 * r * math.sin(a + 0.05)
            cr.move_to(bx - 0.22 * r * math.sin(a), by + 0.22 * r * math.cos(a))
            cr.line_to(tx, ty)
            cr.line_to(bx + 0.22 * r * math.sin(a), by - 0.22 * r * math.cos(a))
            cr.close_path()
            fill_stroke(cr, col, lw)
    if style in ("curly", "curly_long"):
        for i in range(7):
            a = math.pi * (1.05 + 0.15 * i)
            cr.arc(cx + R * math.cos(a), cy + R * math.sin(a), 0.28 * r, 0, 2 * math.pi)
            fill_stroke(cr, col, lw)


def _face(cr, cx, cy, r, emotion, mouth_open, blink, lw, gaze=0):
    ex = 0.36 * r
    ey = cy - 0.02 * r
    er = 0.19 * r
    for s in (-1, 1):
        x = cx + s * ex
        if blink:
            cr.move_to(x - er, ey)
            cr.line_to(x + er, ey)
            cr.set_source_rgb(*OUTLINE)
            cr.set_line_width(lw * 1.2)
            cr.stroke()
        else:
            cr.save()
            cr.translate(x, ey)
            cr.scale(1, 1.15)
            cr.arc(0, 0, er, 0, 2 * math.pi)
            cr.restore()
            fill_stroke(cr, (1, 1, 1), lw * 0.8)
            pr = 0.09 * r if emotion != "scared" else 0.06 * r
            cr.arc(x + 0.02 * r + gaze * 0.07 * r, ey + 0.03 * r, pr, 0, 2 * math.pi)
            cr.set_source_rgb(0.12, 0.12, 0.12)
            cr.fill()
            cr.arc(x + 0.05 * r + gaze * 0.07 * r, ey - 0.01 * r, pr * 0.35, 0, 2 * math.pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill()
        # брови
        by = ey - 0.33 * r
        inner, outer = cx + s * 0.16 * r, cx + s * 0.52 * r
        dy_in, dy_out = 0, 0
        if emotion == "happy":
            dy_in, dy_out = -0.03 * r, 0.02 * r
        elif emotion == "sad":
            dy_in, dy_out = -0.10 * r, 0.06 * r
        elif emotion == "angry":
            dy_in, dy_out = 0.10 * r, -0.06 * r
        elif emotion in ("scared", "surprised"):
            dy_in, dy_out = -0.12 * r, -0.10 * r
        cr.move_to(inner, by + dy_in)
        cr.line_to(outer, by + dy_out)
        cr.set_source_rgb(*OUTLINE)
        cr.set_line_width(lw * 1.5)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.stroke()
    # рот
    my = cy + 0.48 * r
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if mouth_open:
        cr.save()
        cr.translate(cx, my + 0.02 * r)
        h = 0.17 * r if emotion not in ("scared", "surprised") else 0.22 * r
        cr.scale(0.2 * r, h)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        fill_stroke(cr, (0.45, 0.12, 0.12), lw * 0.8)
        return
    cr.set_source_rgb(*OUTLINE)
    cr.set_line_width(lw * 1.3)
    if emotion == "happy":
        cr.arc(cx, my - 0.12 * r, 0.22 * r, 0.2 * math.pi, 0.8 * math.pi)
        cr.stroke()
    elif emotion in ("sad", "angry"):
        cr.arc_negative(cx, my + 0.16 * r, 0.18 * r, -0.2 * math.pi, -0.8 * math.pi)
        cr.stroke()
    elif emotion in ("scared", "surprised"):
        cr.arc(cx, my, 0.08 * r, 0, 2 * math.pi)
        fill_stroke(cr, (0.45, 0.12, 0.12), lw * 0.8)
    else:
        cr.move_to(cx - 0.13 * r, my)
        cr.line_to(cx + 0.13 * r, my)
        cr.stroke()


@lru_cache(maxsize=2048)
def _character_cached(key, emotion, mouth_open, blink, pose="down", gaze=0, v2=False, hpx=530):
    spec = dict(key)
    age = spec.get("age", "adult")
    if age not in AGE_PROPS:
        age = "adult"
    P = AGE_PROPS[age]
    H = max(60, int(hpx * P["h"] / 530))
    W = int(H * (0.98 if v2 else 0.62))
    pad = int(H * 0.16) if v2 else 0          # место над головой для поднятых рук
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H + 6 + pad)
    cr = cairo.Context(surf)
    cr.translate(0, pad)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    lw = max(2.0, H * 0.008)
    cx = W / 2
    female = spec.get("gender") == "female"
    skin = hex_rgb(SKIN.get(spec.get("skin", "light"), spec.get("skin")), SKIN["light"])
    hair = hex_rgb(spec.get("hair_color"), "#4a2f1d")
    shirt = hex_rgb(spec.get("shirt_color"), "#2f5fa8")
    pants = hex_rgb(spec.get("pants_color"), "#3a3d42")
    outfit = spec.get("outfit", "hoodie")
    style = spec.get("hair_style") or ("long" if female else "short")

    r = P["head"] * H
    cy = r * 1.18 + 4
    t_top, t_bot = P["torso_top"] * H, P["torso_bot"] * H
    tw = P["torso_w"] * H * (0.9 if female else 1.0)
    feet = H - 2

    _hair(cr, style, cx, cy, r, hair, lw, back=True)

    # ноги
    leg_w = tw * 0.36
    for s in (-1, 1):
        lx = cx + s * tw * 0.22 - leg_w / 2
        rrect(cr, lx, t_bot - 10, leg_w, feet - t_bot - H * 0.03, leg_w * 0.25)
        fill_stroke(cr, pants, lw)
        # обувь
        rrect(cr, lx - (leg_w * 0.15 if s < 0 else 0), feet - H * 0.05, leg_w * 1.15, H * 0.05, H * 0.02)
        fill_stroke(cr, (0.85, 0.85, 0.85) if age in ("kid", "teen") else (0.2, 0.18, 0.17), lw)

    # платье
    if outfit == "dress":
        cr.move_to(cx - tw * 0.42, t_top + (t_bot - t_top) * 0.45)
        cr.line_to(cx + tw * 0.42, t_top + (t_bot - t_top) * 0.45)
        cr.line_to(cx + tw * 0.72, t_bot + (feet - t_bot) * 0.35)
        cr.line_to(cx - tw * 0.72, t_bot + (feet - t_bot) * 0.35)
        cr.close_path()
        fill_stroke(cr, shirt, lw)

    # руки
    arm_w = tw * 0.24
    arm_col = shirt if outfit != "tshirt" else skin
    if v2:
        _arms_v2(cr, pose, cx, tw, t_top, t_bot, arm_w, shirt, skin, outfit, lw)
    else:
        for s in (-1, 1):
            ax = cx + s * (tw / 2 + arm_w * 0.35) - arm_w / 2
            if outfit == "tshirt":
                rrect(cr, ax, t_top + 4, arm_w, (t_bot - t_top) * 0.35, arm_w * 0.4)
                fill_stroke(cr, shirt, lw)
                rrect(cr, ax + 2, t_top + (t_bot - t_top) * 0.3, arm_w - 4, (t_bot - t_top) * 0.62, arm_w * 0.4)
                fill_stroke(cr, skin, lw)
            else:
                rrect(cr, ax, t_top + 4, arm_w, (t_bot - t_top) * 0.9, arm_w * 0.45)
                fill_stroke(cr, arm_col if outfit != "suit" else shade(shirt, 1.0), lw)
            cr.arc(ax + arm_w / 2, t_top + (t_bot - t_top) * 0.92 + arm_w * 0.2, arm_w * 0.5, 0, 2 * math.pi)
            fill_stroke(cr, skin, lw)

    # торс
    rrect(cr, cx - tw / 2, t_top, tw, t_bot - t_top, tw * 0.18)
    fill_stroke(cr, shirt, lw)
    if outfit == "hoodie":
        rrect(cr, cx - tw * 0.28, t_top + (t_bot - t_top) * 0.55, tw * 0.56, (t_bot - t_top) * 0.28, 6)
        cr.set_source_rgb(*shade(shirt, 0.85))
        cr.fill_preserve()
        cr.set_source_rgb(*OUTLINE)
        cr.set_line_width(lw * 0.7)
        cr.stroke()
        for s in (-1, 1):
            cr.move_to(cx + s * tw * 0.1, t_top + 6)
            cr.line_to(cx + s * tw * 0.12, t_top + (t_bot - t_top) * 0.3)
            cr.set_source_rgb(0.95, 0.95, 0.95)
            cr.set_line_width(lw * 0.9)
            cr.stroke()
    elif outfit in ("suit", "coat"):
        cr.move_to(cx - tw * 0.18, t_top)
        cr.line_to(cx, t_top + (t_bot - t_top) * 0.45)
        cr.line_to(cx + tw * 0.18, t_top)
        cr.close_path()
        fill_stroke(cr, (0.96, 0.96, 0.96), lw * 0.8)
        if outfit == "suit":
            cr.move_to(cx, t_top + 6)
            cr.line_to(cx - tw * 0.05, t_top + (t_bot - t_top) * 0.35)
            cr.line_to(cx, t_top + (t_bot - t_top) * 0.42)
            cr.line_to(cx + tw * 0.05, t_top + (t_bot - t_top) * 0.35)
            cr.close_path()
            fill_stroke(cr, (0.7, 0.15, 0.15), lw * 0.6)
    elif outfit == "uniform":
        for i in range(3):
            cr.arc(cx, t_top + (t_bot - t_top) * (0.25 + 0.22 * i), tw * 0.035, 0, 2 * math.pi)
            cr.set_source_rgb(0.95, 0.85, 0.3)
            cr.fill()

    if v2:
        _shadow(cr, lambda: rrect(cr, cx - tw / 2, t_top, tw, t_bot - t_top, tw * 0.18),
                cx - tw * 0.25, t_top + (t_bot - t_top) * 0.3, tw * 0.85)

    # шея и голова
    rrect(cr, cx - r * 0.28, cy + r * 0.7, r * 0.56, t_top - cy - r * 0.6, 4)
    fill_stroke(cr, shade(skin, 0.92), lw)
    for s in (-1, 1):
        cr.arc(cx + s * r * 0.98, cy + 0.08 * r, r * 0.2, 0, 2 * math.pi)
        fill_stroke(cr, skin, lw)
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    fill_stroke(cr, skin, lw)
    if v2:
        _shadow(cr, lambda: cr.arc(cx, cy, r, 0, 2 * math.pi), cx - 0.22 * r, cy - 0.18 * r, r * 1.02)
    # румянец
    for s in (-1, 1):
        cr.arc(cx + s * 0.55 * r, cy + 0.3 * r, 0.12 * r, 0, 2 * math.pi)
        cr.set_source_rgba(0.95, 0.5, 0.5, 0.35)
        cr.fill()

    if spec.get("beard"):
        cr.new_path()
        cr.arc(cx, cy + 0.15 * r, 0.95 * r, 0.05 * math.pi, 0.95 * math.pi)
        cr.arc_negative(cx, cy + 0.42 * r, 0.32 * r, 0.9 * math.pi, 0.1 * math.pi)
        cr.close_path()
        fill_stroke(cr, hair, lw)

    _face(cr, cx, cy, r, emotion, mouth_open, blink, lw, gaze)
    _hair(cr, style, cx, cy, r, hair, lw, back=False)
    if v2 and style != "bald":
        cr.new_path()
        cr.arc(cx - 0.1 * r, cy - 0.15 * r, r * 0.78, math.pi * 1.25, math.pi * 1.45)
        cr.set_source_rgba(1, 1, 1, 0.28)
        cr.set_line_width(lw * 1.6)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.stroke()

    if spec.get("glasses"):
        for s in (-1, 1):
            cr.arc(cx + s * 0.36 * r, cy - 0.02 * r, 0.27 * r, 0, 2 * math.pi)
            cr.set_source_rgb(*OUTLINE)
            cr.set_line_width(lw * 1.1)
            cr.stroke()
        cr.move_to(cx - 0.09 * r, cy - 0.04 * r)
        cr.line_to(cx + 0.09 * r, cy - 0.04 * r)
        cr.stroke()
    surf.flush()
    return surf, (cx, cy + pad, r)


def _shadow(cr, shape, lx, ly, lr):
    """Мягкая «целевая» тень: всё, что вне светлого круга (lx, ly, lr), чуть темнее."""
    cr.save()
    shape()
    cr.clip()
    cr.new_path()
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.rectangle(-5000, -5000, 10000, 10000)
    cr.arc(lx, ly, lr, 0, 2 * math.pi)
    cr.set_source_rgba(0.25, 0.1, 0.2, 0.16)
    cr.fill()
    cr.restore()


# поза -> (плечо наружу°, сгиб локтя°) для левой и правой руки.
# 0 — рука вниз, 90 — в сторону, 180 — вверх; сгиб > 0 — предплечье к голове/телу.
POSES = {
    "down": ((8, 0), (8, 0)),
    "wave1": ((8, 0), (150, 0)),
    "wave2": ((8, 0), (125, 25)),
    "hands_up": ((135, 0), (135, 0)),
    "head": ((115, 120), (115, 120)),        # хватается за голову
    "fists": ((22, 0), (22, 0)),
    "point_r": ((8, 0), (92, 0)),
    "point_l": ((92, 0), (8, 0)),
    "shrug": ((55, 70), (55, 70)),
    "chin": ((8, 0), (20, 165)),             # задумался: рука у подбородка
    "cover": ((40, 150), (40, 150)),         # закрывает лицо (грусть/страх)
}


def _arm(cr, sx, sy, angle, bend, side, length, w, sleeve, skin, outfit, lw, fist=False):
    """Рука из плеча и предплечья. angle — поворот плеча, bend — сгиб в локте."""
    up = length * 0.52
    fore = length * 0.5
    cr.save()
    cr.translate(sx, sy)
    cr.rotate(math.radians(angle))
    col_up = sleeve
    col_fore = skin if outfit == "tshirt" else sleeve
    rrect(cr, -w / 2, -w * 0.3, w, up + w * 0.5, w * 0.45)
    fill_stroke(cr, col_up, lw)
    cr.translate(0, up)
    cr.rotate(math.radians(-bend * side))
    rrect(cr, -w / 2 + (2 if outfit == "tshirt" else 0), -w * 0.4, w - (4 if outfit == "tshirt" else 0),
          fore + w * 0.4, w * 0.42)
    fill_stroke(cr, col_fore, lw)
    if outfit == "tshirt":                      # рукав футболки поверх плеча
        cr.rotate(math.radians(bend * side))
        cr.translate(0, -up)
        rrect(cr, -w / 2 - 1, -w * 0.3, w + 2, up * 0.6, w * 0.45)
        fill_stroke(cr, sleeve, lw)
        cr.translate(0, up)
        cr.rotate(math.radians(-bend * side))
    cr.arc(0, fore + w * 0.1, w * (0.62 if fist else 0.5), 0, 2 * math.pi)
    fill_stroke(cr, shade(skin, 0.95) if fist else skin, lw)
    cr.restore()


def _arms_v2(cr, pose, cx, tw, t_top, t_bot, w, shirt, skin, outfit, lw):
    left, right = POSES.get(pose, POSES["down"])
    length = (t_bot - t_top) * 0.95
    for side, (ang, bend) in ((-1, left), (1, right)):
        sx = cx + side * (tw / 2 - w * 0.15)
        sy = t_top + w * 0.45
        # side=-1 (левая): поворот +ang уводит руку влево; правая — наоборот
        _arm(cr, sx, sy, -side * ang, bend, side, length, w, shirt, skin, outfit, lw, fist=(pose == "fists"))


def character_sprite(spec, emotion="neutral", mouth_open=False, blink=False, pose="down", gaze=0, v2=False, hpx=530):
    """Returns (cairo surface, (head_x, head_y, head_r)) for a character about hpx pixels tall."""
    keys = ("age", "gender", "skin", "hair_color", "hair_style", "shirt_color", "pants_color",
            "outfit", "glasses", "beard")
    key = tuple((k, spec.get(k)) for k in keys)
    if emotion not in ("neutral", "happy", "sad", "angry", "scared", "surprised"):
        emotion = "neutral"
    return _character_cached(key, emotion, bool(mouth_open), bool(blink), pose if v2 else "down",
                             int(gaze) if v2 else 0, bool(v2), int(hpx))


# --------------------------------------------------------------------------- локации

SW, SH = 1080, 608        # размер «экрана» со сценой (16:9)
FLOOR_Y = 470             # где начинается пол


def _wall_floor(cr, wall, floor, floor_y=FLOOR_Y):
    cr.rectangle(0, 0, SW, floor_y)
    cr.set_source_rgb(*hex_rgb(wall))
    cr.fill()
    cr.rectangle(0, floor_y, SW, SH - floor_y)
    cr.set_source_rgb(*hex_rgb(floor))
    cr.fill()
    cr.move_to(0, floor_y)
    cr.line_to(SW, floor_y)
    cr.set_source_rgb(*shade(hex_rgb(wall), 0.6))
    cr.set_line_width(6)
    cr.stroke()


def _box(cr, x, y, w, h, col, r=6, lw=4):
    rrect(cr, x, y, w, h, r)
    fill_stroke(cr, hex_rgb(col), lw)


def _window(cr, x, y, w, h, night=False):
    _box(cr, x, y, w, h, "#2c3e63" if night else "#a9d3f0", 4)
    cr.move_to(x + w / 2, y)
    cr.line_to(x + w / 2, y + h)
    cr.move_to(x, y + h / 2)
    cr.line_to(x + w, y + h / 2)
    cr.set_source_rgb(*OUTLINE)
    cr.set_line_width(5)
    cr.stroke()
    if night:
        cr.arc(x + w * 0.75, y + h * 0.25, h * 0.1, 0, 2 * math.pi)
        cr.set_source_rgb(0.97, 0.95, 0.8)
        cr.fill()


def _door(cr, x, col="#8a5a3a"):
    _box(cr, x, FLOOR_Y - 300, 150, 300, col, 4)
    cr.arc(x + 125, FLOOR_Y - 150, 8, 0, 2 * math.pi)
    cr.set_source_rgb(0.9, 0.8, 0.3)
    cr.fill()


def _table(cr, x, w, y=FLOOR_Y - 110, col="#7a5236"):
    _box(cr, x, y, w, 22, col, 4)
    for lx in (x + 15, x + w - 35):
        _box(cr, lx, y + 22, 20, FLOOR_Y + 30 - y - 22, col, 3)


def _laptop(cr, x, y):
    _box(cr, x, y - 80, 120, 80, "#2b2b2b", 6)
    cr.rectangle(x + 10, y - 70, 100, 60)
    cr.set_source_rgb(0.1, 0.2, 0.15)
    cr.fill()
    for i in range(4):
        cr.move_to(x + 20, y - 58 + i * 13)
        cr.line_to(x + 20 + (70 - i * 12), y - 58 + i * 13)
    cr.set_source_rgb(0.5, 0.9, 0.5)
    cr.set_line_width(4)
    cr.stroke()
    _box(cr, x - 15, y, 150, 10, "#9a9a9a", 3)


def _light(cr, x, y, rad, alpha=0.35, col=(1, 0.95, 0.75)):
    g = cairo.RadialGradient(x, y, 0, x, y, rad)
    g.add_color_stop_rgba(0, *col, alpha)
    g.add_color_stop_rgba(1, *col, 0)
    cr.set_source(g)
    cr.paint()


def _vignette(cr, strength=0.55):
    g = cairo.RadialGradient(SW / 2, SH / 2, SH * 0.35, SW / 2, SH / 2, SW * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, strength)
    cr.set_source(g)
    cr.paint()


def loc_home_room(cr, night):
    _wall_floor(cr, "#c9b49a", "#8a6748")
    _window(cr, 120, 90, 230, 190, night)
    _box(cr, 700, FLOOR_Y - 130, 330, 130, "#5b7fb5", 10)        # кровать
    _box(cr, 700, FLOOR_Y - 165, 90, 50, "#f0f0f0", 14)
    _box(cr, 460, 100, 120, 160, "#e0664a", 4)                   # постер
    cr.arc(520, 170, 35, 0, 2 * math.pi)
    cr.set_source_rgb(0.98, 0.85, 0.3)
    cr.fill()


def loc_kitchen(cr, night):
    _wall_floor(cr, "#e2d6b8", "#b9a27a")
    for i in range(5):
        _box(cr, 60 + i * 120, 80, 110, 120, "#d9e2e6", 4)
    _box(cr, 60, FLOOR_Y - 150, 590, 150, "#9fb7c2", 4)
    _box(cr, 60, FLOOR_Y - 165, 590, 18, "#e8e8e8", 3)
    _box(cr, 850, FLOOR_Y - 330, 170, 330, "#eef1f3", 10)       # холодильник
    cr.move_to(855, FLOOR_Y - 200)
    cr.line_to(1015, FLOOR_Y - 200)
    cr.set_source_rgb(*OUTLINE)
    cr.set_line_width(4)
    cr.stroke()
    _window(cr, 690, 90, 130, 130, night)


def loc_classroom(cr, night):
    _wall_floor(cr, "#d8cfa8", "#9c7a52")
    _box(cr, 180, 70, 720, 230, "#2f5a3e", 6)                   # доска
    cr.set_source_rgb(0.92, 0.92, 0.92)
    cr.set_line_width(4)
    cr.move_to(240, 140)
    cr.curve_to(300, 110, 360, 170, 420, 130)
    cr.move_to(240, 200)
    cr.line_to(520, 200)
    cr.move_to(600, 150)
    cr.line_to(800, 150)
    cr.stroke()
    _box(cr, 170, 300, 740, 14, "#7a5236", 3)
    for x in (40, 860):
        _table(cr, x, 180, FLOOR_Y - 90)


def loc_school_corridor(cr, night):
    _wall_floor(cr, "#b9c7cf", "#7f8a8f")
    for i in range(9):
        _box(cr, 30 + i * 115, 110, 105, FLOOR_Y - 110, "#4f7fae" if i % 2 else "#4a77a3", 4)
        for j in range(3):
            cr.move_to(55 + i * 115, 135 + j * 12)
            cr.line_to(110 + i * 115, 135 + j * 12)
        cr.set_source_rgb(*OUTLINE)
        cr.set_line_width(3)
        cr.stroke()
    for x in (270, 810):
        _light(cr, x, 20, 260, 0.3)


def loc_garage(cr, night):
    _wall_floor(cr, "#8f8778", "#5e5850")
    for y in (150, 240):
        _box(cr, 40, y, 260, 14, "#7a5236", 3)
    _box(cr, 70, 110, 60, 40, "#c8352e", 3)
    _box(cr, 160, 200, 90, 40, "#2f5fa8", 3)
    _box(cr, 840, 150, 180, 140, "#6e6e6e", 4)                  # перфорированная панель
    for i in range(6):
        for j in range(5):
            cr.new_sub_path()
            cr.arc(865 + i * 27, 172 + j * 25, 4, 0, 2 * math.pi)
    cr.set_source_rgb(0.2, 0.2, 0.2)
    cr.fill()
    _table(cr, 620, 380, FLOOR_Y - 120, "#7a5236")
    _laptop(cr, 730, FLOOR_Y - 120)
    _light(cr, SW / 2, 0, 420, 0.45)


def loc_office(cr, night):
    _wall_floor(cr, "#d3d8dc", "#8c939a")
    _window(cr, 760, 70, 260, 220, night)
    _table(cr, 80, 420, FLOOR_Y - 115, "#b08a5e")
    _laptop(cr, 220, FLOOR_Y - 115)
    _box(cr, 560, 110, 120, 170, "#f2f2f2", 4)
    for i in range(4):
        _box(cr, 575, 135 + i * 35, 90, 18, ["#e0664a", "#4f8a3c", "#2f5fa8", "#f0c93a"][i], 2, 2)


def loc_hospital(cr, night):
    _wall_floor(cr, "#cfe3dc", "#a9b5b2")
    _box(cr, 560, FLOOR_Y - 120, 420, 90, "#f2f2f2", 10)
    _box(cr, 560, FLOOR_Y - 150, 100, 40, "#ffffff", 12)
    _box(cr, 120, 80, 200, 330, "#9fd0c8", 4)                   # штора
    _box(cr, 380, 120, 120, 90, "#2b2b2b", 6)                   # монитор
    cr.move_to(395, 170)
    for k in range(8):
        cr.line_to(395 + k * 12, 170 + (-25 if k % 3 == 1 else 0))
    cr.set_source_rgb(0.3, 0.95, 0.4)
    cr.set_line_width(3)
    cr.stroke()


def _sky(cr, night, horizon):
    g = cairo.LinearGradient(0, 0, 0, horizon)
    if night:
        g.add_color_stop_rgb(0, 0.05, 0.07, 0.18)
        g.add_color_stop_rgb(1, 0.15, 0.17, 0.32)
    else:
        g.add_color_stop_rgb(0, 0.45, 0.7, 0.92)
        g.add_color_stop_rgb(1, 0.8, 0.9, 0.97)
    cr.rectangle(0, 0, SW, horizon)
    cr.set_source(g)
    cr.fill()


def loc_street(cr, night):
    _sky(cr, night, FLOOR_Y)
    rnd = random.Random(7)
    x = -20
    while x < SW:
        w = rnd.randint(140, 220)
        h = rnd.randint(180, 360)
        col = rnd.choice(["#b98b6e", "#a7a9ad", "#c9b48a", "#8d9cae", "#b57863"])
        _box(cr, x, FLOOR_Y - h, w, h + 5, col, 3)
        for wy in range(FLOOR_Y - h + 25, FLOOR_Y - 40, 55):
            for wx in range(x + 20, x + w - 30, 50):
                _box(cr, wx, wy, 28, 32, "#f3d77a" if night and rnd.random() < .6 else "#9cc3e0", 2, 2)
        x += w + 6
    cr.rectangle(0, FLOOR_Y, SW, SH - FLOOR_Y)
    cr.set_source_rgb(0.33, 0.33, 0.35)
    cr.fill()
    for i in range(0, SW, 140):
        cr.rectangle(i + 20, FLOOR_Y + 70, 70, 10)
    cr.set_source_rgb(0.95, 0.95, 0.9)
    cr.fill()


def loc_park(cr, night):
    _sky(cr, night, FLOOR_Y - 40)
    cr.rectangle(0, FLOOR_Y - 40, SW, SH)
    cr.set_source_rgb(0.42, 0.66, 0.33)
    cr.fill()
    for x, s in ((120, 1.0), (930, 1.2), (560, 0.8)):
        _box(cr, x - 15 * s, FLOOR_Y - 190 * s, 30 * s, 190 * s, "#7a5236", 4)
        for dx, dy in ((-50, -200), (50, -200), (0, -260)):
            cr.arc(x + dx * s, FLOOR_Y + dy * s, 75 * s, 0, 2 * math.pi)
            fill_stroke(cr, (0.3, 0.55, 0.25), 4)
    _box(cr, 640, FLOOR_Y - 60, 220, 20, "#8a5a3a", 4)          # скамейка


def loc_shop(cr, night):
    _wall_floor(cr, "#efe4cc", "#c8b896")
    for row in range(3):
        _box(cr, 60, 90 + row * 120, 560, 16, "#9a7b55", 3)
        for i in range(9):
            _box(cr, 75 + i * 60, 40 + row * 120, 45, 50,
                 ["#e0664a", "#f0c93a", "#4f8a3c", "#2f5fa8"][(i + row) % 4], 3, 3)
    _box(cr, 700, FLOOR_Y - 140, 330, 140, "#8a5a3a", 4)        # касса
    _box(cr, 880, FLOOR_Y - 200, 90, 60, "#2b2b2b", 4)


def loc_gym(cr, night):
    _wall_floor(cr, "#c4c9cf", "#a8783e")
    for i in range(4):
        _window(cr, 60 + i * 250, 50, 180, 110, night)
    _box(cr, 900, 200, 110, 70, "#f2f2f2", 3)                   # кольцо
    cr.arc(955, 290, 32, 0, math.pi)
    cr.set_source_rgb(0.9, 0.4, 0.15)
    cr.set_line_width(6)
    cr.stroke()
    cr.arc(180, FLOOR_Y + 60, 40, 0, 2 * math.pi)
    fill_stroke(cr, (0.9, 0.45, 0.15), 4)


def loc_bedroom_night(cr, night):
    loc_home_room(cr, True)


def loc_basement(cr, night):
    _wall_floor(cr, "#5a5650", "#3e3a35")
    for y in range(0, FLOOR_Y, 45):
        off = 0 if (y // 45) % 2 else 40
        for x in range(-40 + off, SW, 80):
            cr.rectangle(x, y, 80, 45)
    cr.set_source_rgb(0.3, 0.28, 0.26)
    cr.set_line_width(2)
    cr.stroke()
    for x in (150, 300):
        _box(cr, x, FLOOR_Y - 110, 110, 110, "#8a6a42", 3)
    _light(cr, 700, 40, 300, 0.4)


def loc_bank(cr, night):
    _wall_floor(cr, "#e9e2d2", "#b9ad94")
    for x in (70, 330, 750, 1010):                    # marble columns
        _box(cr, x - 30, 40, 60, FLOOR_Y - 40, "#f4f0e6", 4)
        _box(cr, x - 42, 30, 84, 22, "#ddd5c2", 3)
        _box(cr, x - 42, FLOOR_Y - 22, 84, 22, "#ddd5c2", 3)
    _box(cr, 410, 40, 260, 70, "#2f5f4a", 6)           # sign
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(46)
    xb, _, tw, _, _, _ = cr.text_extents("BANK")
    cr.move_to(540 - tw / 2 - xb, 92)
    cr.set_source_rgb(0.97, 0.88, 0.45)
    cr.show_text("BANK")
    cr.arc(540, 250, 105, 0, 2 * math.pi)              # vault door
    fill_stroke(cr, hex_rgb("#9aa3ab"), 5)
    cr.arc(540, 250, 70, 0, 2 * math.pi)
    fill_stroke(cr, hex_rgb("#c2c9cf"), 4)
    for a in range(6):
        ang = a * math.pi / 3
        cr.move_to(540, 250)
        cr.line_to(540 + math.cos(ang) * 60, 250 + math.sin(ang) * 60)
    cr.set_source_rgb(*OUTLINE)
    cr.set_line_width(5)
    cr.stroke()
    _box(cr, 380, FLOOR_Y - 120, 320, 120, "#7a5236", 4)  # counter
    _box(cr, 370, FLOOR_Y - 132, 340, 18, "#9b6c47", 3)


def loc_studio(cr, night):
    g = cairo.LinearGradient(0, 0, SW, FLOOR_Y)
    g.add_color_stop_rgb(0, 0.36, 0.30, 0.62)
    g.add_color_stop_rgb(1, 0.20, 0.52, 0.66)
    cr.rectangle(0, 0, SW, FLOOR_Y)
    cr.set_source(g)
    cr.fill()
    rnd = random.Random(11)
    for _ in range(14):                                # soft bokeh dots
        x, y, r = rnd.uniform(0, SW), rnd.uniform(0, FLOOR_Y - 60), rnd.uniform(14, 40)
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source_rgba(1, 1, 1, rnd.uniform(0.05, 0.14))
        cr.fill()
    for x in (60, 1020):                               # shelves with coins and plants
        _box(cr, x - 50, 150, 100, 14, "#f2f2f2", 3)
        _box(cr, x - 50, 290, 100, 14, "#f2f2f2", 3)
        for k in range(3):
            cr.arc(x - 25 + k * 25, 136, 12, 0, 2 * math.pi)
            fill_stroke(cr, hex_rgb("#f0c93a"), 3)
        _box(cr, x - 18, 245, 36, 45, "#c86b4a", 4)
        cr.arc(x, 232, 26, 0, 2 * math.pi)
        fill_stroke(cr, hex_rgb("#4f8a3c"), 3)
    cr.rectangle(0, FLOOR_Y, SW, SH - FLOOR_Y)
    cr.set_source_rgb(0.24, 0.22, 0.34)
    cr.fill()
    cr.move_to(0, FLOOR_Y)
    cr.line_to(SW, FLOOR_Y)
    cr.set_source_rgb(0.14, 0.13, 0.2)
    cr.set_line_width(6)
    cr.stroke()
    for x in (270, 810):                               # spotlights on the floor
        cr.save()
        cr.translate(x, FLOOR_Y + 70)
        cr.scale(1, 0.25)
        cr.arc(0, 0, 220, 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgba(1, 0.95, 0.7, 0.10)
        cr.fill()


LOCATIONS = {
    "home_room": loc_home_room, "kitchen": loc_kitchen, "classroom": loc_classroom,
    "school_corridor": loc_school_corridor, "garage": loc_garage, "office": loc_office,
    "hospital": loc_hospital, "street": loc_street, "park": loc_park, "shop": loc_shop,
    "gym": loc_gym, "basement": loc_basement,
    "bank": loc_bank, "studio": loc_studio,
}


@lru_cache(maxsize=64)
def background(location, night=False):
    fn = LOCATIONS.get(location, loc_home_room)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, SW, SH)
    cr = cairo.Context(surf)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    fn(cr, night)
    if night:
        cr.rectangle(0, 0, SW, SH)
        cr.set_source_rgba(0.05, 0.08, 0.25, 0.45)
        cr.fill()
    else:
        _light(cr, SW / 2, -60, 650, 0.22)
    _vignette(cr)
    return surface_to_pil(surf).convert("RGB")


# --------------------------------------------------------------------------- значки эмоций над головой

@lru_cache(maxsize=64)
def emotion_mark(kind, size=90):
    """«!», «?», капля пота, злость, слеза, искры — рисуются над головой героя."""
    S = int(size * 1.4)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    cr = cairo.Context(surf)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    c = S / 2
    lw = size * 0.06
    if kind in ("!", "!!"):
        xs = [c] if kind == "!" else [c - size * 0.22, c + size * 0.22]
        for x in xs:
            cr.move_to(x - size * 0.12, c - size * 0.5)
            cr.line_to(x + size * 0.12, c - size * 0.5)
            cr.line_to(x + size * 0.06, c + size * 0.15)
            cr.line_to(x - size * 0.06, c + size * 0.15)
            cr.close_path()
            fill_stroke(cr, (0.98, 0.82, 0.2), lw)
            cr.arc(x, c + size * 0.36, size * 0.1, 0, 2 * math.pi)
            fill_stroke(cr, (0.98, 0.82, 0.2), lw)
    elif kind == "?":
        cr.set_line_width(size * 0.16)
        cr.arc(c, c - size * 0.18, size * 0.24, math.pi * 1.05, math.pi * 2.3)
        cr.line_to(c, c + size * 0.15)
        cr.set_source_rgb(*OUTLINE)
        cr.set_line_width(size * 0.16 + lw * 2)
        cr.stroke_preserve()
        cr.set_source_rgb(0.98, 0.82, 0.2)
        cr.set_line_width(size * 0.16)
        cr.stroke()
        cr.arc(c, c + size * 0.38, size * 0.1, 0, 2 * math.pi)
        fill_stroke(cr, (0.98, 0.82, 0.2), lw)
    elif kind in ("sweat", "tear"):
        col = (0.55, 0.8, 1.0)
        cr.move_to(c, c - size * 0.4)
        cr.curve_to(c + size * 0.05, c - size * 0.15, c + size * 0.3, c + size * 0.05, c + size * 0.25, c + size * 0.25)
        cr.curve_to(c + size * 0.2, c + size * 0.45, c - size * 0.2, c + size * 0.45, c - size * 0.25, c + size * 0.25)
        cr.curve_to(c - size * 0.3, c + size * 0.05, c - size * 0.05, c - size * 0.15, c, c - size * 0.4)
        cr.close_path()
        fill_stroke(cr, col, lw)
        cr.arc(c - size * 0.08, c + size * 0.15, size * 0.06, 0, 2 * math.pi)
        cr.set_source_rgba(1, 1, 1, 0.8)
        cr.fill()
    elif kind == "anger":
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            ox, oy = c + sx * size * 0.34, c + sy * size * 0.34
            ang = math.atan2(-sy, -sx)
            cr.new_sub_path()
            cr.arc(ox, oy, size * 0.24, ang - 0.75, ang + 0.75)
        cr.set_source_rgb(*OUTLINE)
        cr.set_line_width(size * 0.12 + lw * 2)
        cr.stroke_preserve()
        cr.set_source_rgb(0.9, 0.15, 0.15)
        cr.set_line_width(size * 0.12)
        cr.stroke()
    elif kind == "sparkle":
        for (dx, dy, k) in ((0, 0, 0.42), (0.32, -0.28, 0.2), (-0.3, 0.3, 0.16)):
            x, y, s_ = c + dx * size, c + dy * size, k * size
            cr.move_to(x, y - s_)
            for a in range(1, 8):
                rr = s_ if a % 2 == 0 else s_ * 0.3
                ang = -math.pi / 2 + a * math.pi / 4
                cr.line_to(x + math.cos(ang) * rr, y + math.sin(ang) * rr)
            cr.close_path()
            fill_stroke(cr, (1.0, 0.92, 0.45), lw * 0.7)
    surf.flush()
    return surf
