"""YouTube thumbnail 1280x720: the cartoon look of the videos (make_thumb_cartoon) or the old doodle layouts (make_thumb)."""
import math

import cairocffi as cairo

import doodle as d

W, H = 1280, 720


def _bg(ctx, color):
    ctx.set_source_surface(d.paper(W, H))
    ctx.paint()
    if color:
        ctx.set_source_rgba(*color, 0.55)       # was 0.18: too pale, thumbnails blended into the white feed
        ctx.paint()


def _big_text(ctx, text, x, y, max_w, size=150, anchor="left", lines_max=2):
    text = text.upper()
    lines = d.wrap(ctx, text, max_w, size, d.BOLD)
    while (len(lines) > lines_max or max(d.text_size(ctx, ln, size, d.BOLD)[0] for ln in lines) > max_w) and size > 50:
        size *= 0.92
        lines = d.wrap(ctx, text, max_w, size, d.BOLD)
    total = len(lines) * size * 1.0
    y0 = y - total / 2 + size / 2
    for i, ln in enumerate(lines):
        tw = d.text_size(ctx, ln, size, d.BOLD)[0]
        hx = x + tw / 2 if anchor == "left" else x
        if i == len(lines) - 1:
            d.highlight(ctx, hx, y0 + i * size + 8, tw + 40, size * 0.8, seed=7 + i)
        d.draw_text(ctx, ln, x, y0 + i * size, size, d.INK, d.BOLD, anchor=anchor, outline=d.WHITE, ow=10)


def make_thumb(path, text, icon="money_bag", variant=0, number=None):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surf)
    v = variant % 3
    if v == 0:   # text left, giant icon right, shocked Penny
        _bg(ctx, d.YELLOW)
        d.icon(ctx, icon, 960, 330, 250, seed=3)
        d.penny(ctx, 1110, 560, 120, t=0.5, emotion="shocked", pose="shock", seed=4)
        _big_text(ctx, text, 60, 330, 640, 160)
        p = d.Pen(ctx, 0, 0, 1, 9, lw=16)
        p.wob = 300
        p.line([(700, 520), (760, 470), (800, 420)], color=d.RED)
        p.poly([(800, 400), (770, 440), (825, 440)], fill=d.RED, stroke=False)
    elif v == 1:  # icon centre in a red circle, text on top, Penny pointing
        _bg(ctx, d.SKY)
        p = d.Pen(ctx, 640, 430, 230, 11, lw=16)
        import math
        p._path([(math.cos(a / 20 * 6.283), math.sin(a / 20 * 6.283)) for a in range(20)], closed=True, steps=1)
        p._finish(d.WHITE, True, 16, d.RED)
        d.icon(ctx, icon, 640, 430, 170, seed=5)
        d.penny(ctx, 170, 520, 130, t=0.2, emotion="smug", pose="point", seed=6)
        _big_text(ctx, text, 640, 110, 1180, 130, anchor="center", lines_max=1)
    else:        # big number / text right, stick person left
        _bg(ctx, d.GREEN)
        d.person(ctx, 250, 400, 230, t=0.3, emotion="shocked", pose="shock", hat="top_hat", color=d.INK, seed=7)
        if number:
            n = d.fit_text(ctx, number, 700, 220, d.BOLD)
            tw = d.text_size(ctx, number, n, d.BOLD)[0]
            d.highlight(ctx, 860, 250, tw + 50, n * 0.8, seed=8)
            d.draw_text(ctx, number, 860, 240, n, d.INK, d.BOLD, outline=d.WHITE, ow=10)
            _big_text(ctx, text, 860, 500, 700, 110, anchor="center", lines_max=2)
        else:
            d.icon(ctx, icon, 1080, 520, 140, seed=9)
            _big_text(ctx, text, 520, 300, 700, 150, lines_max=2)
    # thin dark frame for contrast in the feed
    ctx.set_source_rgb(*d.INK)
    ctx.set_line_width(10)
    ctx.rectangle(5, 5, W - 10, H - 10)
    ctx.stroke()
    surf.write_to_png(path)
    return path


# ------------------------------------------------------------------ cartoon thumbnail (VISUAL_STYLE=cartoon)

def _rays(ctx, cx, cy, color, alpha, n=18):
    R = 2000
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n * 0.9
        ctx.move_to(cx, cy)
        ctx.line_to(cx + R * math.cos(a0), cy + R * math.sin(a0))
        ctx.line_to(cx + R * math.cos(a1), cy + R * math.sin(a1))
        ctx.close_path()
    ctx.set_source_rgba(*color, alpha)
    ctx.fill()
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, 380)
    g.add_color_stop_rgba(0, 1, 1, 0.9, 0.55)
    g.add_color_stop_rgba(1, 1, 1, 0.9, 0)
    ctx.set_source(g)
    ctx.paint()


def _text_lines(ctx, words, max_w, max_h, font):
    """Biggest size and line split (up to 3 lines) that fits the box."""
    n = len(words)
    splits = [[words]]
    splits += [[words[:k], words[k:]] for k in range(1, n)]
    splits += [[words[:i], words[i:j], words[j:]] for i in range(1, n - 1) for j in range(i + 1, n)]
    best = (60, [words])
    for lines in splits:
        texts = [" ".join(x) for x in lines]
        size = 260
        while size > 60 and (max(d.text_size(ctx, t, size, font)[0] for t in texts) > max_w
                             or size * 0.95 * len(texts) > max_h):
            size -= 6
        if size > best[0]:
            best = (size, lines)
    return best


def make_thumb_cartoon(path, text, icon="money_bag", place="studio", night=False, number=None):
    """Same flat cartoon as the videos: shocked Penny huge on the right, the topic's icon (or the big
    number) next to her, 1-3 giant words on the left, last word yellow, "PENNY EXPLAINS" badge."""
    import cartoon as C
    import cartoon_art as A
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    ctx = cairo.Context(surf)
    k = max(W / A.SW, H / A.SH)
    ctx.set_source_surface(C._bg(place if place in A.LOCATIONS else "studio", bool(night), W, H, k,
                                 -(A.SW * k - W) / 2, -(A.SH * k - H) / 2), 0, 0)
    ctx.paint()
    ctx.set_source_rgba(0.04, 0.03, 0.1, 0.5)
    ctx.paint()
    head = (1010, 345)
    _rays(ctx, head[0], head[1], d.YELLOW, 0.28)
    g = cairo.LinearGradient(0, 0, 700, 0)                  # darker on the left, where the words go
    g.add_color_stop_rgba(0, 0.03, 0.02, 0.08, 0.75)
    g.add_color_stop_rgba(1, 0.03, 0.02, 0.08, 0)
    ctx.set_source(g)
    ctx.paint()

    # topic icon (or the big number) in a white circle, between the words and Penny
    ix, iy = 735, 500
    ctx.arc(ix, iy, 128, 0, 2 * math.pi)
    ctx.set_source_rgb(*d.WHITE)
    ctx.fill_preserve()
    ctx.set_source_rgb(*d.INK)
    ctx.set_line_width(9)
    ctx.stroke()
    if number:
        size = d.fit_text(ctx, str(number), 210, 120, d.BOLD)
        d.draw_text(ctx, str(number), ix, iy, size, d.RED, d.BOLD, outline=d.WHITE, ow=6)
    else:
        d.icon(ctx, icon or "money_bag", ix, iy, 118, seed=3)

    # Penny: huge, shocked, hands up
    spr, (hx, hy, hr), _ = C.penny_sprite(470, "surprised", True, False, "shock", 0)
    C.blit(ctx, spr, head[0] - hx, head[1] - hy)
    m = A.emotion_mark("!", 150)
    my = max(m.get_height() / 2 + 20, head[1] - hr * 1.5)
    ctx.set_source_surface(m, head[0] - hr * 2.05 - m.get_width() / 2, my - m.get_height() / 2)
    ctx.paint()

    # words
    words = text.upper().replace('"', "").split()[:3] or ["EXPLAINED"]
    size, lines = _text_lines(ctx, words, 555, 440, d.BOLD)
    lh = size * 0.95
    y0 = 140 + (480 - lh * len(lines)) / 2 + lh / 2
    for i, ln in enumerate(lines):
        t = " ".join(ln)
        col = d.YELLOW if i == len(lines) - 1 else d.WHITE
        d.draw_text(ctx, t, 54, y0 + i * lh, size, col, d.BOLD, anchor="left", outline=d.INK, ow=max(12, size / 9))

    # channel badge
    label = "PENNY EXPLAINS"
    bs = 44
    tw = d.text_size(ctx, label, bs, d.BOLD)[0]
    x0, y0b, bw, bh = 34, 30, tw + 48, 66
    ctx.new_path()
    r = bh / 2
    ctx.arc(x0 + r, y0b + r, r, math.pi / 2, 3 * math.pi / 2)
    ctx.arc(x0 + bw - r, y0b + r, r, -math.pi / 2, math.pi / 2)
    ctx.close_path()
    ctx.set_source_rgb(*d.INK)
    ctx.fill_preserve()
    ctx.set_source_rgb(*d.YELLOW)
    ctx.set_line_width(4)
    ctx.stroke()
    d.draw_text(ctx, label, x0 + 24, y0b + bh / 2 + 2, bs, d.YELLOW, d.BOLD, anchor="left")

    ctx.set_source_rgb(*d.INK)
    ctx.set_line_width(10)
    ctx.rectangle(5, 5, W - 10, H - 10)
    ctx.stroke()
    surf.write_to_png(path)
    return path
