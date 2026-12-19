"""Cartoon look for Penny Explains, in the same flat style as the StoryPulse agent.

Every scene happens in a drawn place (studio, office, bank, street...). Penny the coin
talks with a moving mouth, blinks and gestures; people from the story stand in the scene
with their own look, hat and emotion. Charts, numbers and Claude's animations are shown
on a big whiteboard in the scene. Everything is drawn by code: no image API, no cost.

VISUAL_STYLE=doodle switches back to the old whiteboard doodles.
"""
import hashlib
import math
import os
import random
from functools import lru_cache

import cairocffi as cairo

import cartoon_art as A
import doodle as d

EXPLAIN = {"icons", "big_number", "versus", "chart", "timeline", "headline", "list"}

PLACES = {
    "studio": "studio", "office": "office", "bank": "bank", "shop": "shop", "store": "shop",
    "mall": "shop", "supermarket": "shop", "street": "street", "city": "street", "town": "street",
    "park": "park", "home": "home_room", "house": "home_room", "living_room": "home_room",
    "home_room": "home_room", "kitchen": "kitchen", "classroom": "classroom", "school": "classroom",
    "hospital": "hospital", "factory": "garage", "garage": "garage", "workshop": "garage",
    "gym": "gym", "basement": "basement",
}
DEFAULT_PLACES = ["studio", "office", "bank", "street", "home_room", "shop", "park", "kitchen"]

EMO = {"happy": "happy", "sad": "sad", "shocked": "surprised", "surprised": "surprised", "angry": "angry",
       "smug": "happy", "neutral": "neutral", "scared": "scared"}
PERSON_POSE = {"idle": "down", "point": "point", "shrug": "shrug", "cheer": "wave", "shock": "head",
               "think": "chin", "sad": "cover", "hold": "down"}
MARKS = {"shocked": "!", "surprised": "!", "sad": "tear", "angry": "anger", "scared": "sweat",
         "smug": "sparkle", "happy": "sparkle"}

HAIR = {"short", "spiky", "curly", "long", "curly_long", "ponytail", "bun", "bald"}
OUTFITS = {"hoodie", "tshirt", "suit", "dress", "coat", "uniform"}
AGES = set(A.AGE_PROPS)
HAIR_COLORS = ["black", "dark_brown", "brown", "blonde", "ginger", "gray"]
SHIRTS = ["blue", "red", "green", "purple", "teal", "orange", "navy", "maroon", "yellow"]


def enabled():
    return os.environ.get("VISUAL_STYLE", "cartoon").strip().lower() != "doodle"


def ease_out(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


# ------------------------------------------------------------------ cast and places

def look_for(person, cast):
    """Same name -> same look in the whole video. Uses the script's "look" when it gave one."""
    name = str(person.get("name") or "").strip().lower() or "someone"
    if name in cast:
        return cast[name]
    lk = person.get("look") if isinstance(person.get("look"), dict) else {}
    rnd = random.Random(hashlib.md5(name.encode()).hexdigest())

    def pick(key, allowed, fallback):
        v = str(lk.get(key) or "").strip().lower()
        return v if v in allowed else fallback

    hat = str(person.get("hat") or lk.get("hat") or "none").lower()
    hair = pick("hair_style", HAIR, None)
    if not hair:
        h = str(person.get("hair") or "").lower()
        hair = "bald" if h == "none" else ("long" if h == "long" else None)
    spec = {
        "gender": pick("gender", {"male", "female"}, rnd.choice(["male", "female"])),
        "age": pick("age", AGES, "adult"),
        "skin": pick("skin", set(A.SKIN), rnd.choice(list(A.SKIN))),
        "hair_color": str(lk.get("hair_color") or rnd.choice(HAIR_COLORS)),
        "hair_style": hair,
        "outfit": pick("outfit", OUTFITS, "suit" if hat in ("top_hat", "crown") else
                       rnd.choice(["hoodie", "tshirt", "coat", "suit"])),
        "shirt_color": str(lk.get("shirt_color") or lk.get("color") or person.get("color") or rnd.choice(SHIRTS)),
        "pants_color": str(lk.get("pants_color") or "charcoal"),
        "glasses": bool(lk.get("glasses", person.get("glasses"))),
        "beard": bool(lk.get("beard")),
        "hat": hat if hat in ("top_hat", "cap", "crown", "helmet") else None,
    }
    cast[name] = spec
    return spec


def prepare(scenes):
    """Works out place, mode, people and entrances for every scene once per video."""
    cast, last_person, last_seen = {}, None, -99
    first = str(scenes[0].get("narration", "")) if scenes else ""
    seed = sum(ord(c) for c in first) % len(DEFAULT_PLACES)
    prev = None
    for i, sc in enumerate(scenes):
        place = PLACES.get(str(sc.get("place") or "").strip().lower().replace(" ", "_"))
        if not place:
            place = prev["place"] if prev and i % 3 else DEFAULT_PLACES[(i // 3 + seed) % len(DEFAULT_PLACES)]
        if sc.get("anim") or sc.get("type") in EXPLAIN:
            mode = "board"
        elif sc.get("type") == "person":
            mode = "person"
        else:
            mode = "narrator"
        who = None
        if isinstance(sc.get("person"), dict):
            who = look_for(sc["person"], cast)
            last_person, last_seen = sc["person"], i
        elif mode == "board" and last_person is not None and i - last_seen <= 4:
            who = look_for(last_person, cast)
        info = {"place": place, "mode": mode, "who": who, "night": bool(sc.get("night"))}
        info["enter"] = i > 0 and bool(prev) and (prev["mode"], prev["place"], id(prev["who"])) != (
            mode, place, id(who))
        sc["_cart"] = info
        prev = info


# ------------------------------------------------------------------ background

def world(L):
    """How the 1080x608 cartoon world sits in the frame: scale, x offset, y offset."""
    if L.v:
        k = 1.25
        return k, -(A.SW * k - L.W) / 2, 1200 - A.FLOOR_Y * k
    k = L.W / A.SW
    return k, 0.0, 0.0


@lru_cache(maxsize=32)
def _bg(place, night, W, H, k, ox, oy):
    ww, wh = int(math.ceil(A.SW * k)), int(math.ceil(A.SH * k))
    ws = cairo.ImageSurface(cairo.FORMAT_ARGB32, ww, wh)
    cr = cairo.Context(ws)
    cr.scale(k, k)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    A.LOCATIONS.get(place, A.loc_studio)(cr, night)
    if night:
        cr.rectangle(0, 0, A.SW, A.SH)
        cr.set_source_rgba(0.05, 0.08, 0.25, 0.45)
        cr.fill()
    else:
        A._light(cr, A.SW / 2, -60, 650, 0.22)
    ws.flush()
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(out)
    cr.set_source_surface(ws, ox, oy)
    cr.get_source().set_extend(cairo.EXTEND_PAD)      # tall Shorts frame: continue wall up and floor down
    cr.paint()
    g = cairo.RadialGradient(W / 2, H / 2, min(W, H) * 0.35, W / 2, H / 2, max(W, H) * 0.72)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.45)
    cr.set_source(g)
    cr.paint()
    out.flush()
    return out


def draw_background(ctx, L, sc):
    info = sc["_cart"]
    k, ox, oy = world(L)
    ctx.set_source_surface(_bg(info["place"], info["night"], L.W, L.H, k, ox, oy), 0, 0)
    ctx.paint()


# ------------------------------------------------------------------ Penny in flat style

PENNY_ARMS = {
    # (elbow, hand) in coin radii from the coin centre, for the left and the right arm
    "idle": (((-1.25, 0.55), (-1.3, 1.0)), ((1.25, 0.55), (1.3, 1.0))),
    "point": (((-1.25, 0.55), (-1.3, 1.0)), ((1.55, 0.0), (2.05, -0.3))),
    "point_l": (((-1.55, 0.0), (-2.05, -0.3)), ((1.25, 0.55), (1.3, 1.0))),
    "shrug": (((-1.45, 0.3), (-1.8, -0.2)), ((1.45, 0.3), (1.8, -0.2))),
    "cheer": (((-1.35, -0.5), (-1.55, -1.2)), ((1.35, -0.5), (1.55, -1.2))),
    "shock": (((-1.5, -0.25), (-1.0, -1.05)), ((1.5, -0.25), (1.0, -1.05))),
    "think": (((-1.25, 0.55), (-1.3, 1.0)), ((1.3, 0.75), (0.6, 0.62))),
}
GOLD = (0.98, 0.78, 0.2)
RIM = (0.86, 0.6, 0.12)


@lru_cache(maxsize=1024)
def penny_sprite(hpx, emotion="happy", mouth_open=False, blink=False, pose="idle", wave=0):
    """Returns (surface, (head_x, head_y, head_r), feet_y). hpx is the full height in pixels."""
    R = hpx * 0.34
    W = int(R * 5.2)
    pad = int(R * 1.4)
    Hs = int(pad + R * 2 + hpx * 0.32 + 8)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, Hs)
    cr = cairo.Context(surf)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    lw = max(2.0, hpx * 0.012)
    cx, cy = W / 2, pad + R
    feet = Hs - 6
    # legs and shoes
    for s in (-1, 1):
        cr.move_to(cx + s * 0.32 * R, cy + 0.85 * R)
        cr.line_to(cx + s * 0.42 * R, feet - R * 0.12)
        cr.set_source_rgb(*A.OUTLINE)
        cr.set_line_width(R * 0.16)
        cr.stroke()
        cr.save()
        cr.translate(cx + s * 0.52 * R, feet - R * 0.1)
        cr.scale(R * 0.26, R * 0.12)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        A.fill_stroke(cr, (0.22, 0.2, 0.2), lw)
    # coin: rim, face, inner ring, shine
    cr.arc(cx + 0.06 * R, cy + 0.07 * R, R, 0, 2 * math.pi)
    A.fill_stroke(cr, RIM, lw)
    cr.arc(cx, cy, R, 0, 2 * math.pi)
    A.fill_stroke(cr, GOLD, lw)
    cr.arc(cx, cy, R * 0.84, 0, 2 * math.pi)
    cr.set_source_rgba(0.75, 0.5, 0.05, 0.55)
    cr.set_line_width(lw * 0.8)
    cr.stroke()
    cr.new_path()
    cr.arc(cx - 0.05 * R, cy - 0.05 * R, R * 0.7, math.pi * 1.15, math.pi * 1.45)
    cr.set_source_rgba(1, 1, 1, 0.6)
    cr.set_line_width(lw * 1.6)
    cr.stroke()
    fr = R * 0.78
    fy = cy - 0.05 * R
    if mouth_open and emotion in ("happy", "neutral"):
        # Penny talks with an open smile (a "D" mouth), which reads friendlier than an "o"
        A._face(cr, cx, fy, fr, "happy", False, blink, lw, 0)
        my = fy + 0.42 * fr
        cr.new_path()
        cr.arc(cx, my, 0.26 * fr, 0, math.pi)
        cr.close_path()
        A.fill_stroke(cr, (0.45, 0.12, 0.12), lw * 0.8)
        cr.new_path()
        cr.arc(cx, my + 0.17 * fr, 0.11 * fr, math.pi * 1.1, math.pi * 1.9)
        cr.close_path()
        cr.set_source_rgb(0.9, 0.45, 0.45)
        cr.fill()
    else:
        A._face(cr, cx, fy, fr, emotion, mouth_open, blink, lw, 0)
    # bow tie
    for s in (-1, 1):
        cr.move_to(cx, cy + 0.88 * R)
        cr.line_to(cx + s * 0.28 * R, cy + 0.74 * R)
        cr.line_to(cx + s * 0.28 * R, cy + 1.04 * R)
        cr.close_path()
        A.fill_stroke(cr, (0.31, 0.62, 0.3), lw * 0.8)
    cr.arc(cx, cy + 0.89 * R, 0.08 * R, 0, 2 * math.pi)
    A.fill_stroke(cr, (0.25, 0.5, 0.25), lw * 0.6)
    # arms with white cartoon gloves
    left, right = PENNY_ARMS.get(pose, PENNY_ARMS["idle"])
    for s, (elbow, hand) in ((-1, left), (1, right)):
        sx, sy = cx + s * 0.95 * R, cy + 0.15 * R
        ex, ey = cx + elbow[0] * R, cy + elbow[1] * R
        hx, hy = cx + hand[0] * R, cy + (hand[1] + (0.12 * wave * s if pose == "cheer" else 0)) * R
        cr.move_to(sx, sy)
        cr.line_to(ex, ey)
        cr.line_to(hx, hy)
        cr.set_source_rgb(*A.OUTLINE)
        cr.set_line_width(R * 0.15)
        cr.stroke()
        cr.arc(hx, hy, R * 0.17, 0, 2 * math.pi)
        A.fill_stroke(cr, (0.98, 0.98, 0.98), lw)
    surf.flush()
    return surf, (cx, cy, R), feet


# ------------------------------------------------------------------ hats, bubbles, marks

def draw_hat(ctx, hat, hx, hy, hr):
    lw = max(2.0, hr * 0.06)
    if hat == "top_hat":
        A.rrect(ctx, hx - hr * 0.62, hy - hr * 2.2, hr * 1.24, hr * 1.45, hr * 0.08)
        A.fill_stroke(ctx, (0.13, 0.13, 0.14), lw)
        ctx.rectangle(hx - hr * 0.62, hy - hr * 1.05, hr * 1.24, hr * 0.22)
        ctx.set_source_rgb(0.75, 0.15, 0.15)
        ctx.fill()
        A.rrect(ctx, hx - hr * 1.05, hy - hr * 0.86, hr * 2.1, hr * 0.2, hr * 0.1)
        A.fill_stroke(ctx, (0.13, 0.13, 0.14), lw)
    elif hat == "crown":
        y0 = hy - hr * 0.8
        ctx.move_to(hx - hr * 0.7, y0)
        for k in range(5):
            ctx.line_to(hx - hr * 0.7 + hr * 0.35 * k + hr * 0.175, y0 - hr * (0.75 if k % 2 == 0 else 0.4))
            ctx.line_to(hx - hr * 0.7 + hr * 0.35 * (k + 1), y0 - hr * 0.2)
        ctx.line_to(hx + hr * 0.7, y0)
        ctx.close_path()
        A.fill_stroke(ctx, (0.98, 0.8, 0.2), lw)
        for k in (0, 2, 4):
            ctx.arc(hx - hr * 0.525 + hr * 0.35 * k * 0.98, y0 - hr * 0.22, hr * 0.07, 0, 2 * math.pi)
            ctx.set_source_rgb(0.85, 0.2, 0.25)
            ctx.fill()
    elif hat in ("cap", "helmet"):
        col = (0.95, 0.78, 0.15) if hat == "helmet" else (0.2, 0.4, 0.75)
        ctx.new_path()
        ctx.arc(hx, hy - hr * 0.25, hr * 0.98, math.pi, 2 * math.pi)
        ctx.close_path()
        A.fill_stroke(ctx, col, lw)
        if hat == "cap":
            A.rrect(ctx, hx, hy - hr * 0.35, hr * 1.25, hr * 0.2, hr * 0.1)
        else:
            A.rrect(ctx, hx - hr * 1.15, hy - hr * 0.35, hr * 2.3, hr * 0.2, hr * 0.1)
        A.fill_stroke(ctx, A.shade(col, 0.85), lw)


def draw_bubble(ctx, text, x, y, w, size, tail):
    """Speech bubble centred at (x, y), tail pointing to (tail_x, tail_y)."""
    lines = d.wrap(ctx, text, w - size * 1.2, size)
    lh = size * 1.15
    h = lh * len(lines) + size * 1.0
    ctx.move_to(x - w * 0.12, y + h / 2 - 2)
    ctx.line_to(tail[0], tail[1])
    ctx.line_to(x + w * 0.05, y + h / 2 - 2)
    ctx.close_path()
    A.fill_stroke(ctx, (1, 1, 1), 4)
    A.rrect(ctx, x - w / 2, y - h / 2, w, h, size * 0.8)
    A.fill_stroke(ctx, (1, 1, 1), 4)
    ctx.rectangle(x - w * 0.12 + 4, y + h / 2 - 8, w * 0.17 - 8, 10)
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill()
    for k, ln in enumerate(lines):
        d.draw_text(ctx, ln, x, y - h / 2 + size * 0.5 + lh * (k + 0.5), size, d.INK)


def draw_mark(ctx, kind, x, y, size, age):
    if age < 0 or age > 1.5:
        return
    m = A.emotion_mark(kind, 90)
    k = min(1.0, age / 0.15) * (1 + 0.15 * math.sin(min(age, 0.3) / 0.3 * math.pi)) * size / 90
    if k < 0.05:
        return
    ctx.save()
    ctx.translate(x, y - age * 10)
    ctx.scale(k, k)
    ctx.set_source_surface(m, -m.get_width() / 2, -m.get_height() / 2)
    ctx.paint()
    ctx.restore()


def blit(ctx, surf, x, y, scale=1.0):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)
    ctx.set_source_surface(surf, 0, 0)
    ctx.paint()
    ctx.restore()


# ------------------------------------------------------------------ whiteboard

def board_rect(L):
    return (40, 360, 1000, 920) if L.v else (400, 130, 1120, 670)


def draw_board(ctx, L, sc, content):
    x, y, w, h = board_rect(L)
    A.rrect(ctx, x - 4, y + 16, w + 28, h + 28, 30)
    ctx.set_source_rgba(0, 0, 0, 0.22)
    ctx.fill()
    A.rrect(ctx, x - 14, y - 14, w + 28, h + 28, 30)
    A.fill_stroke(ctx, (0.33, 0.36, 0.44), 5)
    A.rrect(ctx, x, y, w, h, 18)
    A.fill_stroke(ctx, (0.995, 0.985, 0.96), 4)
    tint = sc.get("_tint")
    if tint:
        A.rrect(ctx, x, y, w, h, 18)
        ctx.set_source_rgba(*tint, 0.22)
        ctx.fill()
    ctx.save()
    A.rrect(ctx, x, y, w, h, 18)
    ctx.clip()
    # landscape graphics are laid out for a 1500x700 stage with room around them: zoom in a little more there
    sw, sh = (L.stage_w * 1.04, L.stage_h * 1.06) if L.v else (L.stage_w * 1.03, L.stage_h * 1.02)
    s = min(w / sw, h / sh)
    ctx.translate(x + w / 2, y + h / 2)
    ctx.scale(s, s)
    ctx.translate(-L.cx, -L.cy)
    content()
    ctx.restore()
    if not L.v:          # marker tray
        A.rrect(ctx, x + w * 0.3, y + h + 6, w * 0.4, 16, 6)
        A.fill_stroke(ctx, (0.45, 0.48, 0.56), 3)
        for k, col in enumerate(((0.85, 0.2, 0.2), (0.2, 0.45, 0.85), (0.2, 0.6, 0.3))):
            A.rrect(ctx, x + w * 0.36 + k * 70, y + h - 4, 54, 12, 5)
            A.fill_stroke(ctx, col, 2)


# ------------------------------------------------------------------ one scene

def _talking(sc, t):
    for w in sc.get("words") or []:
        if w[1] <= t < w[2]:
            return int(t * 12) % 3 != 2
    return False


def _place(L, mode, has_icon):
    """Positions in frame pixels: penny (x, feet, height), person (x, feet, height), icon (x, y, size)."""
    if L.v:
        feet = 1390      # the whole picture sits lower: Shorts only cover the frame below ~1530
        if mode == "narrator":
            return ((380, feet, 700) if has_icon else (540, feet, 780)), None, (790, 740, 240)
        if mode == "person":
            return (175, feet, 300), (690, feet, 940), (880, 600, 170)
        return (170, 1420, 300), None, None
    feet = 1010
    if mode == "narrator":
        return ((700, feet, 680) if has_icon else (960, feet, 720)), None, (1350, 440, 290)
    if mode == "person":
        return (360, feet, 400), (1230, feet, 840), (1650, 380, 220)
    return (235, feet, 440), (1730, feet, 600), None


def draw_scene(ctx, L, sc, t, boil, board_content):
    """Draws the whole cartoon scene (background, board, characters). Caption and subtitles are drawn by render."""
    info = sc["_cart"]
    mode = info["mode"]
    local = t - sc["start"]
    first = sc.get("_i", 0) == 0
    pn = sc.get("penny") or {}
    p_emo = str(pn.get("emotion") or "happy")
    p_pose = str(pn.get("pose") or "idle")
    person = sc.get("person") if isinstance(sc.get("person"), dict) else {}
    who = info["who"]
    if mode == "board" and L.v:
        who = None
    ic = sc.get("icon") if mode in ("narrator", "person") else None
    pp, qp, ip = _place(L, mode, bool(ic))
    if mode == "board":
        draw_board(ctx, L, sc, board_content)
    enter = info["enter"] and not first
    slide = (1 - ease_out(local / 0.35)) if enter and local < 0.35 else 0.0
    f = int(t * 24)
    talk = _talking(sc, t)

    # the person from the story
    head_q = None
    if who and qp:
        qx, qfeet, qh = qp
        emo = EMO.get(str(person.get("emotion") if person else p_emo).lower(), "neutral")
        pose = PERSON_POSE.get(str(person.get("pose") or "idle").lower(), "down") if person else "down"
        if pose == "point":
            pose = "point_l"
        if pose == "wave":
            pose = "wave1" if (f // 6) % 2 == 0 else "wave2"
        ph = int(hashlib.md5(str(person.get("name", "")).encode()).hexdigest(), 16) % 100
        spr, (hx, hy, hr) = A.character_sprite(who, emo, False, (f + ph) % 110 < 4, pose=pose, gaze=-1,
                                               v2=True, hpx=qh)
        bob = math.sin(t * 2 + 1) * 2
        if 0 <= local < 0.25 and not first:
            bob -= math.sin(local / 0.25 * math.pi) * qh * 0.03
        x = qx - spr.get_width() / 2 + slide * 900
        y = qfeet - spr.get_height() + bob
        blit(ctx, spr, x, y)
        head_q = (x + hx, y + hy, hr)
        if who.get("hat"):
            draw_hat(ctx, who["hat"], *head_q)
        bubble = sc.get("bubble") or person.get("bubble")
        if bubble and mode == "person":
            bx, by, bw, bs = ((330, 500, 610, 54) if L.v else (760, 250, 620, 40))
            a = 1.0 if first else min(1.0, max(0.0, (local - 0.25) / 0.2))
            if a > 0:
                ctx.push_group()
                draw_bubble(ctx, str(bubble), bx, by, bw, bs,
                            (head_q[0] - hr * 0.9, head_q[1] - hr * 0.2))
                ctx.pop_group_to_source()
                ctx.paint_with_alpha(a)

    # Penny
    px, pfeet, phh = pp
    pose = p_pose if p_pose in PENNY_ARMS else "idle"
    if mode in ("person", "board") or (mode == "narrator" and ic):
        if pose in ("idle",):
            pose = "point"
    emo = EMO.get(p_emo.lower(), "happy")
    spr, (hx, hy, hr), feet = penny_sprite(phh, emo, talk, (f + 50) % 97 < 4, pose, int(t * 6) % 2)
    bob = math.sin(t * 3.0) * phh * 0.008
    if talk:
        bob -= abs(math.sin(t * 2 * math.pi * 1.7)) * phh * 0.01
    pop_k = 1.0
    if enter and local < 0.3:
        pop_k = max(0.01, A_ease_back(local / 0.3))
    x = px - spr.get_width() / 2 - slide * 700
    y = pfeet - feet + bob
    if pop_k != 1.0:
        ctx.save()
        ctx.translate(px, pfeet)
        ctx.scale(pop_k, pop_k)
        ctx.translate(-px, -pfeet)
        blit(ctx, spr, x, y)
        ctx.restore()
    else:
        blit(ctx, spr, x, y)
    head_p = (x + hx, y + hy, hr)

    # icon in a thought bubble
    if ic and ip:
        ix, iy, isz = ip
        k = 1.0 if first else max(0.0, A_ease_back((local - 0.2) / 0.35))
        if k > 0.01:
            ctx.save()
            ctx.translate(ix, iy)
            ctx.scale(k, k)
            ctx.arc(0, 0, isz * 0.72, 0, 2 * math.pi)
            A.fill_stroke(ctx, (1, 1, 1), 5)
            ctx.restore()
            if mode == "narrator":
                for j, r in enumerate((isz * 0.12, isz * 0.08)):
                    tx = ix + (head_p[0] - ix) * (0.55 + 0.2 * j)
                    ty = iy + (head_p[1] - head_p[2] - iy) * (0.55 + 0.2 * j)
                    ctx.arc(tx, ty, r * k, 0, 2 * math.pi)
                    A.fill_stroke(ctx, (1, 1, 1), 4)
            ctx.save()
            ctx.translate(ix, iy)
            ctx.scale(k, k)
            ctx.translate(-ix, -iy)
            d.icon(ctx, ic, ix, iy, isz, seed=31, boil=boil)
            ctx.restore()

    # emotion mark over whoever feels it most
    i = sc.get("_i", 0)
    kind = MARKS.get(str(person.get("emotion") if (person and head_q) else p_emo).lower())
    if kind and (kind != "sparkle" or i % 3 == 0):
        hx_, hy_, hr_ = head_q if (person and head_q) else head_p
        draw_mark(ctx, kind, hx_ + hr_ * 0.9, hy_ - hr_ * 1.3, max(60, hr_ * 0.75), local - (0 if first else 0.15))


def A_ease_back(x):
    x = max(0.0, min(1.0, x))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2
