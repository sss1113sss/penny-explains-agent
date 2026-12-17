"""YouTube thumbnail 1280x720 in the doodle style. Three layouts, picked by the video number, so they don't all look the same."""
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
