"""Custom animated scenes designed by an AI "animation director" for each script.

One model call per video looks at the script and, for the key scenes (always the hook), writes a small
animation plan in a safe JSON format: shapes, icons, words, arrows, bars, coin rain... each with its own
entrance and motion. This module checks the plan and draws it frame by frame with the same doodle style
as the rest of the video. The model never writes code that we run: it only fills in JSON, so a bad answer
can at worst fall back to the normal doodle scene.

Engine (env ANIM_ENGINE):
  auto   (default) Claude if ANTHROPIC_API_KEY is set, otherwise Gemini (free, uses the same GEMINI_API_KEY)
  claude only Claude
  gemini only Gemini
  off    no custom animations
ANIM_SCENES: how many scenes get custom animation in a long video (default 14); Shorts get ANIM_SCENES_SHORT (8).
"""
import json
import math
import os
import random
import re

import doodle as d

# ------------------------------------------------------------------ the plan format the model fills in

COLORS = {
    "ink": d.INK, "black": d.INK, "yellow": d.YELLOW, "gold": d.GOLD, "green": d.GREEN, "red": d.RED,
    "blue": d.BLUE, "gray": d.GRAY, "grey": d.GRAY, "white": d.WHITE, "sky": d.SKY, "brown": d.BROWN,
    "purple": d.PURPLE, "pink": (1.0, 0.55, 0.65), "orange": (1.0, 0.6, 0.2),
}
KINDS = ["icon", "text", "number", "shape", "arrow", "line", "bar", "pie", "rain", "stack", "person", "penny",
         "cross", "check", "burst", "path_dot"]
ENTER = ["pop", "draw", "fade", "slide_left", "slide_right", "slide_up", "slide_down", "grow", "drop", "spin"]
LOOP = ["none", "pulse", "float", "shake", "wobble", "spin", "blink"]

DOC = """You are the motion designer for "Penny Explains", a doodle-animated YouTube channel that explains money
stories like you're 5. Hand-drawn style: thick black outlines, bright flat colours, playful motion.
Design custom animations for the scenes listed below, so each one SHOWS what the narration says
(a visual metaphor, not just the words). The first scene is the hook: it must grab attention in the
first second (something already moving on frame 0, a big surprising number, a dramatic action).

COORDINATES: x and y are 0-100 inside the stage box (0,0 = top-left, 100,100 = bottom-right).
Sizes ("size", "w", "h", "r") are in the same units (percent of the stage height for size/r).
Keep the top 8% and bottom 8% fairly empty (captions and subtitles go there).
{extra}
TIMING: "at" = when the element appears, as a fraction of the scene (0 = scene start, 0.9 = near the end).
Instead of "at" you can give "cue": one word from that scene's narration; the element appears when it is spoken.
Optional "out": fraction when it disappears. Optional "to": [x, y] with "move_at": [start, end] fractions
to move the element along the way (e.g. money flying from one person to another).
Stagger elements so the scene builds up while Penny talks. 3-7 elements per scene is ideal.

ELEMENT KINDS (all fields optional except kind):
- icon: {{"kind":"icon","name": one of [{icons}],"x","y","size" (8-40)}}
- text: {{"kind":"text","text":"max 4 words","x","y","size" (5-14),"color","font":"hand"|"bold","highlight": colour name or null}}
- number: like text, but the digits count up from 0 (e.g. "$36 BILLION", "48 hours")
- shape: {{"kind":"shape","shape":"circle"|"rect"|"rounded"|"star"|"cloud","x","y","w","h","color","fill": true}}
- arrow: {{"kind":"arrow","from":[x,y],"to_point":[x,y],"color","curve": -1..1}} (drawn on like a marker)
- line: {{"kind":"line","points":[[x,y],...],"color","width": 1-4}} (drawn on; good for a price graph: use 4-8 points)
- bar: {{"kind":"bar","x","y" (bottom of the bar),"w","h" (full height),"value": 0-1,"color","label"}} (grows up)
- pie: {{"kind":"pie","x","y","r","value": 0-1,"color","label"}} (slice sweeps open)
- rain: {{"kind":"rain","name": icon name,"count": 6-20}} (icons fall across the whole stage)
- stack: {{"kind":"stack","name": icon name,"x","y" (bottom),"count": 2-10,"size"}} (a pile that builds up)
- person: {{"kind":"person","x","y","size" (25-60),"emotion":"happy"|"sad"|"angry"|"shocked"|"neutral","pose":"idle"|"point"|"cheer"|"shrug"|"think"|"shock","hat": null|"top"|"cap"|"crown","color"}}
- penny: {{"kind":"penny","x","y","size","emotion","pose"}} (the channel's coin mascot)
- cross: {{"kind":"cross","x","y","size","color"}} (big X slashes across something)
- check: {{"kind":"check","x","y","size"}}
- burst: {{"kind":"burst","x","y","size","color"}} (comic "boom" star behind something)
- path_dot: {{"kind":"path_dot","points":[[x,y],...],"name": icon name,"size"}} (an icon travelling along a path)

Every element can also have:
"enter": one of [{enter}] (how it appears; "draw" suits arrows/lines),
"loop": one of [{loop}] (motion while visible), "color": one of [{colors}].

Return JSON only: {{"scenes": [{{"i": scene index, "elements": [ ... ]}}]}}
Animate exactly these scene indexes: {pick}. Never write anything except that JSON.

SCENES (index: narration | what the normal doodle would show):
{scenes}"""


def _engine():
    want = os.environ.get("ANIM_ENGINE", "auto").strip().lower()
    if want == "off":
        return None
    if want == "auto":
        return "claude" if os.environ.get("ANTHROPIC_API_KEY") else "gemini"
    return want


def _screen(sc):
    bits = [sc.get("type", "")]
    for k in ("caption", "number", "label", "headline", "icon"):
        if sc.get(k):
            bits.append(f"{k}={sc[k]}")
    if sc.get("icons"):
        bits.append("icons=" + ",".join(sc["icons"]))
    return " ".join(str(b) for b in bits)[:160]


def pick_scenes(scenes, n):
    """The hook plus the most visual-hungry scenes (bare narrator, numbers, comparisons), spread across the video."""
    if not scenes or n <= 0:
        return []
    n = min(n, len(scenes))
    pref = {"narrator": 3, "big_number": 2, "versus": 2, "icons": 1, "chart": 1, "person": 1}
    story = os.environ.get("VIDEO_FORMAT", "v2") != "v1"
    if story:
        # v2 Shorts tell a story with people: the board animation only replaces number/object scenes,
        # never the people in the story or Penny talking
        # nor the big hook number (its own drawing is bigger than any animation plan)
        pref = {"versus": 2, "icons": 1, "chart": 1}
    ok = [i for i in range(len(scenes)) if not story or scenes[i].get("type") in pref]
    chosen = [0] if (not story or 0 in ok) else []
    rest = [i for i in ok if i > 0]
    # walk through the video in equal parts, taking the most "boring" scene of each part
    parts = max(1, n - 1)
    size = len(rest) / parts if rest else 1
    for p in range(parts):
        chunk = rest[int(p * size): int((p + 1) * size)] or []
        if not chunk:
            continue
        best = max(chunk, key=lambda i: (pref.get(scenes[i].get("type"), 0), len(scenes[i].get("narration", ""))))
        if best not in chosen:
            chosen.append(best)
    return sorted(chosen)[:n]


def build_prompt(scenes, pick, vertical):
    extra = ("The video is VERTICAL (Shorts 9:16): stack things top-to-bottom, make everything big."
             if vertical else
             "The video is horizontal 16:9. Keep the bottom-left corner (x<15, y>80) empty: Penny stands there.")
    lines = "\n".join(f"{i}: {sc.get('narration', '')} | {_screen(sc)}" for i, sc in enumerate(scenes) if i in pick)
    return DOC.format(extra=extra, icons=", ".join(sorted(d.ICONS)), enter=", ".join(ENTER), loop=", ".join(LOOP),
                      colors=", ".join(COLORS), pick=", ".join(map(str, pick)), scenes=lines)


# ------------------------------------------------------------------ engines

def _json_from_text(text):
    text = re.sub(r"^```(json)?|```$", "", (text or "").strip()).strip()
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


def _ask_claude(prompt):
    import anthropic
    client = anthropic.Anthropic()
    model = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
    kw = dict(model=model, max_tokens=32000, output_config={"effort": os.environ.get("ANIM_EFFORT", "medium")},
              messages=[{"role": "user", "content": prompt}])
    try:
        with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw) as s:
            msg = s.get_final_message()
    except (TypeError, anthropic.BadRequestError) as e:
        print("Claude: запрос без резервной модели:", repr(e)[:150])
        with client.messages.stream(**kw) as s:
            msg = s.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude отказался делать анимацию")
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return _json_from_text(text)


def _ask_gemini(prompt):
    import script as sc_mod
    data, _ = sc_mod._gen(prompt, as_json=True, temperature=0.7)
    return data


def design(scenes, vertical=False, n=None):
    """Adds sc["anim"] = [elements] to the chosen scenes. Never raises: on any problem the video
    simply keeps its normal doodle scenes."""
    eng = _engine()
    if not eng or not scenes:
        return 0
    if n is None:
        n = int(os.environ.get("ANIM_SCENES_SHORT" if vertical else "ANIM_SCENES", "8" if vertical else "14"))
    pick = pick_scenes(scenes, n)
    prompt = build_prompt(scenes, pick, vertical)
    order = [eng] + (["gemini"] if eng == "claude" and os.environ.get("ANIM_ENGINE", "auto") == "auto" else [])
    for e in order:
        try:
            data = _ask_claude(prompt) if e == "claude" else _ask_gemini(prompt)
            got = apply_plan(scenes, data, set(pick))
            print(f"Анимации ({e}): {got} из {len(pick)} сцен")
            return got
        except Exception as ex:
            print(f"Анимации ({e}) не получились:", repr(ex)[:200])
    return 0


# ------------------------------------------------------------------ checking the plan

def _num(v, lo, hi, default):
    try:
        x = float(v)
        if math.isnan(x):
            return default
        return max(lo, min(hi, x))
    except (TypeError, ValueError):
        return default


def _pt(v, default=(50, 50)):
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        return (_num(v[0], -10, 110, default[0]), _num(v[1], -10, 110, default[1]))
    return default


def _icon(name):
    n = str(name or "").strip().lower().replace(" ", "_")
    if n in d.ICONS:
        return n
    try:
        import script as sc_mod
        return sc_mod._icon(n)
    except Exception:
        return "question"


def _color(v, default):
    return COLORS.get(str(v or "").strip().lower(), default)


def clean_element(el):
    if not isinstance(el, dict) or el.get("kind") not in KINDS:
        return None
    k = el["kind"]
    out = {"kind": k,
           "x": _num(el.get("x"), -5, 105, 50), "y": _num(el.get("y"), -5, 105, 50),
           "at": _num(el.get("at"), 0, 0.95, 0.0), "cue": str(el.get("cue") or "")[:30],
           "out": _num(el.get("out"), 0.05, 1.0, 1.0),
           "enter": el.get("enter") if el.get("enter") in ENTER else ("draw" if k in ("arrow", "line") else "pop"),
           "loop": el.get("loop") if el.get("loop") in LOOP else "none",
           "color": _color(el.get("color"), d.RED if k in ("cross", "arrow") else d.YELLOW if k == "burst" else d.INK)}
    if "to" in el:
        out["to"] = _pt(el.get("to"), (out["x"], out["y"]))
        ma = el.get("move_at") if isinstance(el.get("move_at"), (list, tuple)) else [out["at"] + 0.1, out["at"] + 0.5]
        out["move_at"] = (_num(ma[0], 0, 1, 0.2), _num(ma[1] if len(ma) > 1 else 0.6, 0, 1, 0.6))
    out["size"] = _num(el.get("size"), 2, 70, {"text": 8, "number": 12, "person": 40, "penny": 30}.get(k, 18))
    if k in ("icon", "rain", "stack", "path_dot"):
        out["name"] = _icon(el.get("name") or el.get("icon"))
    if k in ("text", "number"):
        txt = re.sub(r"\s+", " ", str(el.get("text") or "")).strip()
        if not txt:
            return None
        out["text"] = txt[:28]
        out["font"] = "bold" if el.get("font") == "bold" else "hand"
        hl = el.get("highlight")
        out["highlight"] = _color(hl, d.YELLOW) if hl else None
    if k == "shape":
        out["shape"] = el.get("shape") if el.get("shape") in ("circle", "rect", "rounded", "star", "cloud") else "circle"
        out["w"] = _num(el.get("w"), 2, 100, 20)
        out["h"] = _num(el.get("h"), 2, 100, out["w"])
        out["fill"] = el.get("fill", True) is not False
        if "color" not in el:
            out["color"] = d.YELLOW
    if k == "arrow":
        out["from"] = _pt(el.get("from"), (30, 50))
        out["to_point"] = _pt(el.get("to_point") or el.get("end"), (70, 50))
        out["curve"] = _num(el.get("curve"), -1, 1, 0.25)
    if k in ("line", "path_dot"):
        pts = [_pt(p) for p in (el.get("points") or []) if isinstance(p, (list, tuple))][:12]
        if len(pts) < 2:
            return None
        out["points"] = pts
        out["width"] = _num(el.get("width"), 1, 4, 2.5)
        if k == "line" and "color" not in el:
            out["color"] = d.GREEN
    if k == "bar":
        out["w"] = _num(el.get("w"), 3, 40, 12)
        out["h"] = _num(el.get("h"), 5, 90, 50)
        out["value"] = _num(el.get("value"), 0, 1, 0.7)
        out["label"] = str(el.get("label") or "")[:18]
        if "color" not in el:
            out["color"] = d.GREEN
    if k == "pie":
        out["r"] = _num(el.get("r"), 5, 45, 22)
        out["value"] = _num(el.get("value"), 0.02, 1, 0.5)
        out["label"] = str(el.get("label") or "")[:18]
        if "color" not in el:
            out["color"] = d.GOLD
    if k in ("rain", "stack"):
        out["count"] = int(_num(el.get("count"), 2, 20, 10))
    if k in ("person", "penny"):
        out["emotion"] = str(el.get("emotion") or ("happy" if k == "penny" else "neutral"))
        out["pose"] = str(el.get("pose") or "idle")
        out["hat"] = {"top": "top_hat", "top_hat": "top_hat", "cap": "cap", "crown": "crown"}.get(str(el.get("hat") or ""))
        if k == "person" and "color" not in el:
            out["color"] = d.BLUE
    return out


def apply_plan(scenes, data, allowed):
    if isinstance(data, list):
        data = {"scenes": data}
    got = 0
    for item in (data or {}).get("scenes") or []:
        if not isinstance(item, dict):
            continue
        try:
            i = int(item.get("i"))
        except (TypeError, ValueError):
            continue
        if i not in allowed or not (0 <= i < len(scenes)):
            continue
        els = [e for e in (clean_element(x) for x in (item.get("elements") or [])[:12]) if e]
        if len(els) >= 2:
            if i == 0:                       # the hook: something must be on screen on the very first frame
                els[0]["at"] = 0.0
                els[0]["cue"] = ""
            scenes[i]["anim"] = els
            got += 1
    return got


# ------------------------------------------------------------------ drawing

def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _back(x):
    x = max(0.0, min(1.0, x))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _times(sc, els):
    """Absolute appear/disappear time for each element (cue words win over fractions)."""
    if "_anim_t" in sc:
        return sc["_anim_t"]
    import render
    start, dur = sc["start"], max(sc["dur"], 0.3)
    cues = [e["cue"] if e.get("cue") else None for e in els]
    cue_t = render.cue_times(sc, [c or "" for c in cues]) if any(cues) else [None] * len(els)
    out = []
    for e, c, ct in zip(els, cues, cue_t):
        t0 = ct if (c and ct is not None) else start + e["at"] * dur
        if sc.get("_i") == 0 and e is els[0]:
            t0 = start
        t1 = start + e["out"] * dur if e["out"] < 1.0 else start + dur + 1
        out.append((t0, max(t1, t0 + 0.3)))
    sc["_anim_t"] = out
    return out


class Box:
    def __init__(self, L):
        self.x0 = L.cx - L.stage_w / 2
        self.y0 = L.cy - L.stage_h / 2
        self.w, self.h = L.stage_w, L.stage_h

    def P(self, x, y):
        return self.x0 + self.w * x / 100.0, self.y0 + self.h * y / 100.0

    def S(self, s):
        return self.h * s / 100.0


def _enter_tf(ctx, e, k, px, py):
    """Apply the entrance transform for progress k (0..1). Returns alpha."""
    how = e["enter"]
    if how == "pop":
        s = max(0.01, _back(k))
        ctx.translate(px, py); ctx.scale(s, s); ctx.translate(-px, -py)
        return 1.0
    if how == "grow":
        s = max(0.01, _ease(k))
        ctx.translate(px, py); ctx.scale(s, s); ctx.translate(-px, -py)
        return 1.0
    if how == "spin":
        s = max(0.01, _back(k))
        ctx.translate(px, py); ctx.rotate((1 - _ease(k)) * -3.0); ctx.scale(s, s); ctx.translate(-px, -py)
        return 1.0
    off = (1 - _ease(k)) * 260
    if how == "slide_left":
        ctx.translate(-off, 0)
    elif how == "slide_right":
        ctx.translate(off, 0)
    elif how == "slide_up":
        ctx.translate(0, off)
    elif how == "slide_down":
        ctx.translate(0, -off)
    elif how == "drop":
        ctx.translate(0, -(1 - _back(k)) * 400)
    if how == "fade":
        return _ease(k)
    return 1.0


def _loop_tf(ctx, e, t, px, py):
    lp = e["loop"]
    if lp == "pulse":
        s = 1 + 0.06 * math.sin(t * 6)
        ctx.translate(px, py); ctx.scale(s, s); ctx.translate(-px, -py)
    elif lp == "float":
        ctx.translate(0, math.sin(t * 2.5) * 10)
    elif lp == "shake":
        ctx.translate(math.sin(t * 40) * 5, 0)
    elif lp == "wobble":
        ctx.translate(px, py); ctx.rotate(math.sin(t * 4) * 0.08); ctx.translate(-px, -py)
    elif lp == "spin":
        ctx.translate(px, py); ctx.rotate(t * 1.5); ctx.translate(-px, -py)
    elif lp == "blink":
        return 0.35 if int(t * 3) % 2 else 1.0
    return 1.0


def _pos(e, t, sc, B):
    x, y = e["x"], e["y"]
    if "to" in e:
        start, dur = sc["start"], max(sc["dur"], 0.3)
        a, b = e["move_at"]
        m = _ease((t - (start + a * dur)) / max(0.05, (b - a) * dur))
        x, y = x + (e["to"][0] - x) * m, y + (e["to"][1] - y) * m
    return B.P(x, y)


def _draw_text(ctx, e, B, px, py, text):
    size = B.S(e["size"])
    font = d.BOLD if e["font"] == "bold" else d.HAND
    size = d.fit_text(ctx, text, B.w * 0.95, size, font=font)
    if e.get("highlight"):
        tw = d.text_size(ctx, text, size, font)[0]
        d.highlight(ctx, px, py, tw + 28, size * 1.15, color=e["highlight"], seed=3)
    col = e["color"] if e["color"] != d.YELLOW else d.INK
    if e["font"] == "bold":
        d.draw_text(ctx, text, px, py, size, col, font=font, outline=d.WHITE, ow=size * 0.08)
    else:
        d.draw_text(ctx, text, px, py, size, col, font=font)


def _star(p, r_out, r_in, n=5, fill=None):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = -math.pi / 2 + math.pi * i / n
        pts.append((r * math.cos(a), r * math.sin(a)))
    p.poly(pts, fill=fill)


def _partial(pts, k):
    """First k (0..1) of a polyline, for draw-on effects."""
    if k >= 1 or len(pts) < 2:
        return pts
    seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(seg) or 1
    want, acc, out = total * max(0.0, k), 0.0, [pts[0]]
    for i, s in enumerate(seg):
        if acc + s >= want:
            f = (want - acc) / (s or 1)
            out.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f))
            return out
        acc += s
        out.append(pts[i + 1])
    return out


def _arrow_pts(B, e):
    (x0, y0), (x1, y1) = B.P(*e["from"]), B.P(*e["to_point"])
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = -(y1 - y0), (x1 - x0)
    c = e["curve"] * 0.35
    cx, cy = mx + nx * c, my + ny * c
    return [((1 - s) ** 2 * x0 + 2 * (1 - s) * s * cx + s * s * x1,
             (1 - s) ** 2 * y0 + 2 * (1 - s) * s * cy + s * s * y1) for s in [i / 16 for i in range(17)]]


def _abs_line(ctx, pts, color, lw):
    import cairocffi as cairo
    if len(pts) < 2:
        return
    ctx.move_to(*pts[0])
    for q in pts[1:]:
        ctx.line_to(*q)
    ctx.set_source_rgb(*color)
    ctx.set_line_width(lw)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()


def draw_element(ctx, L, sc, e, t, t0, boil, B, idx):
    k_in = (t - t0) / (0.7 if e["enter"] == "draw" else 0.45)
    hook0 = sc.get("_i") == 0 and t0 <= sc["start"] + 1e-6
    if hook0 and e["kind"] not in ("arrow", "line", "path_dot", "cross", "check"):
        k_in = 1.0                       # hook: fully visible on the very first frame (no pop-in from nothing)
    px, py = _pos(e, t, sc, B)
    kind = e["kind"]
    seed = 40 + idx * 13
    alpha = _enter_tf(ctx, e, min(1.0, k_in) if e["enter"] != "draw" else 1.0, px, py)
    alpha *= _loop_tf(ctx, e, t, px, py)
    if alpha < 0.999:
        ctx.push_group()
    draw_k = max(0.0, min(1.0, k_in))
    lw = max(4.0, B.S(1.0))
    if kind == "icon":
        d.icon(ctx, e["name"], px, py, B.S(e["size"]) / 2, seed=seed, boil=boil)
    elif kind in ("text", "number"):
        text = e["text"]
        if kind == "number" and not hook0:      # the hook shows the full number on frame 0
            import render
            text = render.count_up(text, min(1.0, (t - t0) / 1.2))
        _draw_text(ctx, e, B, px, py, text)
    elif kind == "shape":
        p = d.Pen(ctx, px, py, 1, seed, boil)
        w, h = B.S(e["w"]) / 2, B.S(e["h"]) / 2
        fill = e["color"] if e["fill"] else None
        p.lw = lw
        if e["shape"] == "circle":
            p.ellipse(0, 0, w, h, fill=fill)
        elif e["shape"] == "star":
            _star(p, w, w * 0.45, fill=fill)
        elif e["shape"] == "cloud":
            for cx, cy, r in ((-0.5, 0.1, 0.5), (0, -0.2, 0.6), (0.5, 0.1, 0.5)):
                p.circle(cx * w, cy * h, r * w, fill=fill or d.WHITE)
        else:
            p.rect(-w, -h, 2 * w, 2 * h, fill=fill)
    elif kind == "arrow":
        pts = _partial(_arrow_pts(B, e), draw_k)
        _abs_line(ctx, pts, e["color"], lw * 1.5)
        if draw_k >= 1 and len(pts) >= 2:
            (ax, ay), (bx, by) = pts[-2], pts[-1]
            ang = math.atan2(by - ay, bx - ax)
            hl = B.S(4)
            for s in (-1, 1):
                _abs_line(ctx, [(bx, by), (bx - hl * math.cos(ang + s * 0.5), by - hl * math.sin(ang + s * 0.5))],
                          e["color"], lw * 1.5)
    elif kind == "line":
        pts = _partial([B.P(*q) for q in e["points"]], draw_k)
        _abs_line(ctx, pts, d.INK, lw * e["width"] + 4)
        _abs_line(ctx, pts, e["color"], lw * e["width"])
    elif kind == "path_dot":
        pts = _partial([B.P(*q) for q in e["points"]], draw_k)
        _abs_line(ctx, pts, d.WHITE, lw * 0.8)
        hx, hy = pts[-1]
        d.icon(ctx, e["name"], hx, hy, B.S(e["size"]) / 2, seed=seed, boil=boil)
    elif kind == "bar":
        g = _ease(draw_k) * e["value"]
        x0, y0 = B.P(e["x"] - e["w"] / 2, e["y"])
        w, h = B.w * e["w"] / 100.0, B.h * e["h"] / 100.0 * g
        p = d.Pen(ctx, 0, 0, 1, seed, boil)
        p.lw = lw
        if h > 2:
            p.rect(x0, y0 - h, w, h, fill=e["color"])
        if e.get("label"):
            d.draw_text(ctx, e["label"], x0 + w / 2, y0 + B.S(5), B.S(5), d.INK)
    elif kind == "pie":
        r = B.S(e["r"])
        d.Pen(ctx, px, py, 1, seed, boil).circle(0, 0, r, fill=d.WHITE, lw=lw)
        a1 = -math.pi / 2 + 2 * math.pi * e["value"] * _ease(draw_k)
        ctx.move_to(px, py)
        ctx.arc(px, py, r - lw / 2, -math.pi / 2, a1)
        ctx.close_path()
        ctx.set_source_rgb(*e["color"])
        ctx.fill_preserve()
        ctx.set_source_rgb(*d.INK)
        ctx.set_line_width(lw)
        ctx.stroke()
        if e.get("label"):
            d.draw_text(ctx, e["label"], px, py + r + B.S(6), B.S(6), d.INK)
    elif kind == "rain":
        rng = random.Random(seed)
        life = 2.4
        for j in range(e["count"]):
            sx = rng.uniform(4, 96)
            off = rng.uniform(0, life)
            yy = ((t - t0 + off) % life) / life * 120 - 15
            if t - t0 < off * 0.5:
                continue
            qx, qy = B.P(sx, yy)
            ctx.save()
            ctx.translate(qx, qy)
            ctx.rotate(math.sin(t * 3 + j) * 0.4)
            d.icon(ctx, e["name"], 0, 0, B.S(e["size"] if e["size"] < 20 else 8) / 2, seed=seed + j, boil=boil)
            ctx.restore()
    elif kind == "stack":
        n = e["count"]
        shown = min(n, int((t - t0) / 0.18) + 1)
        step = B.S(e["size"]) * 0.42
        for j in range(shown):
            d.icon(ctx, e["name"], px + math.sin(j * 1.7) * 6, py - j * step, B.S(e["size"]) / 2, seed=seed + j, boil=boil)
    elif kind == "person":
        d.person(ctx, px, py, B.S(e["size"]) / 2, t=t, emotion=e["emotion"], pose=e["pose"], hat=e["hat"],
                 color=e["color"] if e["color"] != d.INK else d.BLUE, seed=seed, boil=boil)
    elif kind == "penny":
        d.penny(ctx, px, py, B.S(e["size"]) / 2, t=t, emotion=e["emotion"], pose=e["pose"], seed=seed, boil=boil)
    elif kind == "cross":
        s = B.S(e["size"]) / 2
        a = [(px - s, py - s), (px + s, py + s)]
        b = [(px + s, py - s), (px - s, py + s)]
        _abs_line(ctx, _partial(a, draw_k * 2), e["color"], lw * 2.2)
        if draw_k > 0.5:
            _abs_line(ctx, _partial(b, draw_k * 2 - 1), e["color"], lw * 2.2)
    elif kind == "check":
        s = B.S(e["size"]) / 2
        _abs_line(ctx, _partial([(px - s, py), (px - s * 0.3, py + s * 0.7), (px + s, py - s * 0.8)], draw_k),
                  e["color"] if e["color"] != d.INK else d.GREEN, lw * 2.2)
    elif kind == "burst":
        p = d.Pen(ctx, px, py, 1, seed, boil)
        p.lw = lw
        r = B.S(e["size"]) / 2
        _star(p, r, r * 0.6, n=12, fill=e["color"])
    if alpha < 0.999:
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(max(0.0, alpha))


def draw_scene(ctx, L, sc, t, boil):
    els = sc["anim"]
    B = Box(L)
    times = _times(sc, els)
    for idx, (e, (t0, t1)) in enumerate(zip(els, times)):
        if t < t0 or t > t1:
            continue
        ctx.save()
        try:
            draw_element(ctx, L, sc, e, t, t0, boil, B, idx)
        finally:
            ctx.restore()


def check_scenes(scenes, L):
    """Draws a few frames of every animated scene off-screen; a scene that errors goes back to its doodle."""
    import cairocffi as cairo
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 320, 180)
    bad = 0
    for sc in scenes:
        if not sc.get("anim"):
            continue
        ctx = cairo.Context(surf)
        ctx.scale(320 / L.W, 180 / L.H)
        try:
            for f in (0.0, 0.3, 0.6, 0.95):
                draw_scene(ctx, L, sc, sc["start"] + sc["dur"] * f, 0)
        except Exception as ex:
            print("Сцена", sc.get("_i"), "без анимации:", repr(ex)[:150])
            sc.pop("anim", None)
            bad += 1
    return bad
