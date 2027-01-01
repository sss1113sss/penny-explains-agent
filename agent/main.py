"""Penny Explains agent.

Every run (daily cron) checks whether a new long video is due (every LONG_EVERY_DAYS days).
If yes: topic -> research -> 8-12 min doodle video + thumbnail -> publish,
then a 40-55 s Short teaser of the same story, scheduled for the next day.
Besides that, two standalone Shorts on new topics go out every day (SHORT_HOURS_ET).

  python agent/main.py --sample --dry-run --fake-voice   # quick local test, no keys needed
  python agent/main.py --dry-run                         # real script from Gemini, no upload
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(__file__))

import anim  # noqa: E402
import audio  # noqa: E402
import render  # noqa: E402
import script as sc_mod  # noqa: E402
import thumb  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state.json")
OUT = os.path.join(ROOT, "out")


def load_state():
    if os.path.exists(STATE):
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    return {"history": [], "videos": [], "last_long": None, "count": 0}


def save_state(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def install_fonts():
    """Bundled fonts -> user font dir, so cairo finds them by name."""
    import shutil
    import subprocess
    dst = os.path.expanduser("~/.local/share/fonts")
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(os.path.join(ROOT, "fonts")):
        if f.endswith(".ttf") and not os.path.exists(os.path.join(dst, f)):
            shutil.copy(os.path.join(ROOT, "fonts", f), dst)
    subprocess.run(["fc-cache", "-f"], capture_output=True)


def sfx_events(scenes):
    ev = []
    for i, s in enumerate(scenes):
        # a whoosh on every cut (70+ per video) gets tiring: only on key moments and every 3rd cut
        if i and (s.get("chapter") or s.get("caption") or i % 3 == 0):
            ev.append((s["start"] + 0.02, "whoosh"))
        keys = []
        if s["type"] == "icons":
            keys = (s.get("labels") or s.get("icons") or [])[:3]
        elif s["type"] == "timeline":
            keys = [p.get("year") for p in s.get("points") or []]
        elif s["type"] == "list":
            keys = s.get("items") or []
        elif s["type"] == "versus":
            keys = [(s.get("left") or {}).get("label"), (s.get("right") or {}).get("label")]
        elif s["type"] in ("big_number", "person", "headline"):
            ev.append((s["start"] + (0.03 if i == 0 else 0.10), "pop"))
        elif i == 0:
            ev.append((0.03, "pop"))
        for t in render.cue_times(s, keys) if keys else []:
            ev.append((t, "pop"))
    # one "ding" on the payoff: the last big number in the second half of the video
    late = [s for s in scenes[len(scenes) // 2:] if s["type"] == "big_number"]
    if late:
        ev.append((late[-1]["start"] + 0.15, "ding"))
    return ev


def chapters_block(scenes):
    """YouTube chapters: first at 0:00, at least 3, each at least 10 s long. Empty string if not possible."""
    marks = []
    for s in scenes:
        title = str(s.get("chapter") or "").strip()
        if not title:
            continue
        t = int(max(0, s["start"]))
        if marks and t - marks[-1][0] < 10:
            continue
        marks.append((t, title[:60]))
    if not marks:
        return ""
    if marks[0][0] < 10:
        marks[0] = (0, marks[0][1])
    else:
        marks.insert(0, (0, "The hook"))
    if len(marks) < 3:
        return ""
    return "Chapters:\n" + "\n".join(f"{t // 60}:{t % 60:02d} {title}" for t, title in marks)


THUMBS = os.path.join(ROOT, "thumbs")


def make_long_thumb(long_s, n, num):
    """Thumbnail in the same look as the video: cartoon (default) or the old doodle layouts."""
    path = os.path.join(OUT, "thumb.png")
    text = long_s.get("thumb_text") or "Explained"
    icon = long_s.get("thumb_icon", "money_bag")
    number = num if n % 3 == 2 else None
    import cartoon
    if cartoon.enabled():
        try:
            from collections import Counter
            spots = Counter((sc["_cart"]["place"], sc["_cart"]["night"]) for sc in long_s["scenes"] if sc.get("_cart"))
            place, night = spots.most_common(1)[0][0] if spots else ("studio", False)
            return thumb.make_thumb_cartoon(path, text, icon, place, night, number=number)
        except Exception as e:
            print("Мультяшная обложка не получилась, рисую обычную:", repr(e)[:200])
    return thumb.make_thumb(path, text, icon, variant=n, number=number)


def queue_thumb(video_id, png):
    """Keep a thumbnail that YouTube refused (channel not verified yet); retried on every run."""
    import shutil
    os.makedirs(THUMBS, exist_ok=True)
    shutil.copy(png, os.path.join(THUMBS, video_id + ".png"))
    print("Обложка сохранена в очередь:", f"thumbs/{video_id}.png")


def retry_thumbs():
    """Try again to set every queued thumbnail. Works by itself once the channel is phone-verified."""
    if not os.path.isdir(THUMBS):
        return
    pending = sorted(f for f in os.listdir(THUMBS) if f.endswith(".png"))
    if not pending:
        return
    try:
        from upload import set_thumbnail
    except Exception as e:
        print("Очередь обложек пропущена:", repr(e)[:120])
        return
    print("Очередь обложек:", len(pending))
    for f in pending:
        if set_thumbnail(f[:-4], os.path.join(THUMBS, f)):
            os.remove(os.path.join(THUMBS, f))
        else:
            break                        # same reason for all of them, no need to hammer the API


def build_video(script, name, vertical, fake_voice, rate, facts=None):
    work = os.path.join(OUT, name + "_tts")
    scenes = script["scenes"]
    t0 = time.time()
    voice = audio.voice_scenes(scenes, work, rate=rate, fake=fake_voice,
                               gap=0.14 if vertical else audio.GAP,
                               speed=audio.KOKORO_SPEED * 1.08 if vertical else None)
    total = len(voice) / audio.SR
    print(f"Озвучка готова: {total:.0f} с ({time.time() - t0:.0f} с)")
    limit = float(os.environ.get("SHORT_MAX_SECONDS", "58"))
    if vertical and total > limit and not fake_voice:
        # the script came out too long: voice it once more a little faster instead of losing the end
        k = min(1.22, total / (limit - 2))
        print(f"Short {total:.0f} с > {limit:.0f} с: озвучиваю заново в {k:.2f} раза быстрее")
        voice = audio.voice_scenes(scenes, work + "2", rate=rate, fake=fake_voice, gap=0.12,
                                   speed=audio.KOKORO_SPEED * 1.08 * k)
        total = len(voice) / audio.SR
        print(f"Озвучка готова: {total:.0f} с")
    sfx = audio.sfx_track(total, sfx_events(scenes))
    music = audio.music_track(total, os.path.join(ROOT, "assets", "music"))
    wav = audio.mix(voice, sfx, music, os.path.join(OUT, name + ".wav"))
    if os.environ.get("ANIM_ENGINE") or not os.environ.get("SAMPLE_RUN"):
        anim.design(scenes, vertical=vertical)
    if facts:
        removed = sc_mod.strip_unsupported_numbers(scenes, facts)
        if removed:
            print("Убрано текстов с числами не из фактов:", removed)
    if os.environ.get("ANIM_ENGINE") or not os.environ.get("SAMPLE_RUN"):
        with open(os.path.join(OUT, name + "_anim.json"), "w", encoding="utf-8") as f:
            json.dump([{"i": i, "anim": sc["anim"]} for i, sc in enumerate(scenes) if sc.get("anim")], f, indent=1)
    mp4 = os.path.join(OUT, name + ".mp4")
    t0 = time.time()
    render.render_video(scenes, wav, mp4, vertical=vertical)
    import winter_fx
    if winter_fx.active():        # январь 2027: снег, морозная рамка, холодные цвета (season.json)
        if vertical:
            winter_fx.apply_in_place(mp4)
        else:                     # длинное видео: без снега, чтобы сборка не шла на 15 минут дольше
            winter_fx.apply_in_place(mp4, snow=False, preset="veryfast")
    print(f"Видео готово: {mp4} ({time.time() - t0:.0f} с)")
    return mp4, total


def sources_block(urls, facts):
    lines = []
    for title, uri in urls:
        if uri and "vertexaisearch" not in uri:
            lines.append(f"- {title}: {uri}")
        elif title:
            lines.append(f"- {title}")
    return ("Sources:\n" + "\n".join(lines[:10])) if lines else ""


def description(script, src, extra=""):
    parts = [script.get("description", "").strip()]
    if extra:
        parts.append(extra)
    if src:
        parts.append(src)
    parts.append("Penny Explains: true money stories in 60 seconds, told by Penny the coin. "
                 "Cartoon animation, AI narration. Not financial advice." if V2 else
                 "Penny Explains: money, business and scandals explained like you're 5. "
                 "Animated doodles, narrated with a synthetic voice. Not financial advice.")
    tags = " ".join("#" + re.sub(r"[^A-Za-z0-9]", "", t) for t in script.get("tags", [])[:3])
    parts.append(tags)
    return "\n\n".join(p for p in parts if p)


NY = "America/New_York"


def _ny():
    from zoneinfo import ZoneInfo
    return ZoneInfo(NY)


def next_slot(hour_et, after):
    """First moment at hour_et:00 New York time that is not earlier than `after`."""
    a = after.astimezone(_ny())
    slot = a.replace(hour=hour_et, minute=0, second=0, microsecond=0)
    if slot < a:
        slot += dt.timedelta(days=1)
    return slot


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slot_from_state(st, key, date_key, hour_et):
    if st.get(key):
        return dt.datetime.fromisoformat(st[key].replace("Z", "+00:00"))
    if st.get(date_key):                  # older state files only kept the date
        d = dt.date.fromisoformat(st[date_key])
        return dt.datetime(d.year, d.month, d.day, hour_et, tzinfo=_ny())
    return None


def plan(st, now, force=False):
    """Which video this run should make. Each video fills the next free US peak slot,
    so late or extra runs never publish twice a day or at the wrong hour."""
    soon = now + dt.timedelta(minutes=40)
    horizon = now + dt.timedelta(hours=30)
    last_long = _slot_from_state(st, "last_long_slot", "last_long", LONG_HOUR)
    # standalone Shorts keep their own pointer, so the long video's teaser never takes their slot
    # (older state files have no such pointer: then the next free Short slot is simply the earliest one)
    last_short = _slot_from_state(st, "last_daily_short_slot", "_none", SHORT_HOUR)
    every = int(os.environ.get("LONG_EVERY_DAYS", "2"))
    long_after = soon if (force or not last_long) else max(soon, last_long + dt.timedelta(days=every, hours=-6))
    long_slot = next_slot(LONG_HOUR, long_after)
    short_after = soon if not last_short else max(soon, last_short + dt.timedelta(minutes=1))
    short_slot = next_short_slot(short_after)
    if force:
        return "long", long_slot
    options = []
    if long_slot <= horizon:
        options.append((long_slot, "long"))
    if short_slot <= horizon:
        options.append((short_slot, "short"))
    if not options:
        return None, None
    slot, kind = min(options)             # fill the earliest free slot first
    return kind, slot


LONG_HOUR = int(os.environ.get("LONG_HOUR_ET", "14"))      # 2 PM New York
# standalone Shorts: two a day, noon and 7 PM New York (the teaser of a long video comes on top)
SHORT_HOURS = sorted({int(h) for h in os.environ.get("SHORT_HOURS_ET", "12,19").split(",") if h.strip()})
SHORT_HOUR = SHORT_HOURS[0]


def next_short_slot(after):
    """First standalone-Short slot (any of SHORT_HOURS New York time) not earlier than `after`."""
    return min(next_slot(h, after) for h in SHORT_HOURS)
TEASER_HOUR = int(os.environ.get("TEASER_HOUR_ET", "17"))  # 5 PM New York


V2 = os.environ.get("VIDEO_FORMAT", "v2") != "v1"

# Test from the December 29 analysis: half of the next Shorts are "celebrity lost a fortune", half are other formats.
# It ends by itself after this many Shorts; 0 turns it off.
CELEBRITY_TEST_SHORTS = int(os.environ.get("CELEBRITY_TEST_SHORTS", "20"))


def celebrity_test_step(st):
    """Number of the next Short inside the celebrity test (0, 1, 2...), or None when the test is off or over."""
    n = st.get("short_count", 0)
    step = n - st.get("celebrity_test_start", n)
    return step if step < CELEBRITY_TEST_SHORTS else None


def short_format(st, attempt=0):
    """v2: which Short story format comes next (rotates through script.SHORT_ROTATION)."""
    forced = os.environ.get("SHORT_FORMAT", "").strip()
    if forced in sc_mod.SHORT_FORMATS and attempt == 0:
        return forced
    step = celebrity_test_step(st)
    if step is not None:
        # celebrity, other, other, celebrity: one of each a day, and both get the noon and the 7 PM slot equally
        if step % 4 in (0, 3) and attempt < 3:
            return "fortune"
        others = [f for f in sc_mod.SHORT_ROTATION if f != "fortune"]
        return others[(step // 2 + attempt) % len(others)]
    rot = sc_mod.SHORT_ROTATION
    return rot[(st.get("short_count", 0) + attempt) % len(rot)]


def find_topic(st, offset=0, short=False):
    cats = sc_mod.CATEGORIES
    forced = os.environ.get("SHORT_TOPIC", "").strip() or None   # manual run: the owner's topic
    if forced:
        print("Тема от владельца:", forced)
    # a run failed on Dec 21 after 3 topics in a row were refused; the next run took the same topic fine
    for attempt in range(5 if short else 3):          # if a topic has no Wikipedia article, pick another
        try:
            if short and V2:
                fmt = short_format(st, attempt)
                print("Формат Short:", fmt)
                topic = sc_mod.pick_topic(st["history"], short_format=fmt, forced=forced)
                topic["short_format"] = fmt
                if sc_mod._copied_title(topic.get("title", "")):
                    # the same title as another channel's hit: skip it rather than copy it
                    raise RuntimeError(f"Заголовок повторяет чужой ролик: {topic.get('title')}")
            else:
                topic = sc_mod.pick_topic(st["history"], cats[(st.get("count", 0) + offset + attempt) % len(cats)])
            facts, urls = sc_mod.research(topic)
            return topic, facts, urls
        except RuntimeError as e:
            print("Тема не подошла:", e)
    raise RuntimeError("Не удалось подобрать тему с источниками")


def daily_short(st, today, a, slot=None):
    """A standalone Short on its own new topic (two a day)."""
    topic, facts, urls = find_topic(st, offset=3 + st.get("short_count", 0), short=True)
    short_s = sc_mod.write_short(topic, facts, full_video=False)
    short_s = sc_mod.fact_check(short_s, facts)
    sc_mod.fix_title(short_s, facts, topic.get("title", ""))
    with open(os.path.join(OUT, "script.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "facts": facts, "short": short_s}, f, ensure_ascii=False, indent=1)
    smp4, stotal = build_video(short_s, "short", True, a.fake_voice, rate=os.environ.get("TTS_RATE_SHORT", "+10%"),
                               facts=facts)
    print(f"Short: {stotal:.1f} с")
    # everything needed to publish this exact video later (workflow "Publish the preview")
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"title": short_s["title"], "description": description(short_s, sources_block(urls, facts)),
                   "tags": short_s.get("tags", []), "topic": topic.get("topic") or short_s["title"],
                   "format": topic.get("short_format"), "seconds": round(stotal, 1),
                   "file": os.path.basename(smp4)}, f, ensure_ascii=False, indent=1)
    if a.dry_run:
        return
    from upload import upload
    when = iso(slot) if slot else None
    sid = upload(smp4, short_s["title"], description(short_s, sources_block(urls, facts)), short_s.get("tags", []),
                 publish_at=when)
    print("Short загружен, выйдет", when or "сразу", ": https://youtube.com/shorts/" + sid)
    st["videos"].append({"id": sid, "title": short_s["title"], "date": today.isoformat(), "type": "short",
                         "format": topic.get("short_format")})
    st["history"].append(topic.get("topic") or short_s["title"])
    st["last_short"] = today.isoformat()
    st["last_short_slot"] = iso(slot) if slot else iso(dt.datetime.now(dt.timezone.utc))
    if slot:
        st["last_daily_short_slot"] = iso(slot)
    if V2 and CELEBRITY_TEST_SHORTS > 0:
        st.setdefault("celebrity_test_start", st.get("short_count", 0))
    st["short_count"] = st.get("short_count", 0) + 1
    save_state(st)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="built-in test script, no Gemini")
    ap.add_argument("--dry-run", action="store_true", help="do not upload")
    ap.add_argument("--fake-voice", action="store_true", help="silent voice (no internet)")
    ap.add_argument("--force", action="store_true", help="make a long video even if not due")
    ap.add_argument("--minutes", type=float, default=float(os.environ.get("LONG_MINUTES", "10")))
    ap.add_argument("--no-short", action="store_true")
    ap.add_argument("--short", action="store_true", help="make only a Short (next standalone Short slot)")
    ap.add_argument("--short-now", action="store_true", help="with --short: publish right away")
    a = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    install_fonts()
    st = load_state()
    today = dt.date.today()
    every = int(os.environ.get("LONG_EVERY_DAYS", "2"))
    now = dt.datetime.now(dt.timezone.utc)
    if not (a.sample or a.dry_run):
        retry_thumbs()
    if a.sample or a.dry_run:
        kind, slot = ("short", next_short_slot(now)) if a.short else ("long", next_slot(LONG_HOUR, now))
    elif a.short:
        kind, slot = "short", next_short_slot(now + dt.timedelta(minutes=40))
        if a.short_now:
            slot = None
    else:
        kind, slot = plan(st, now, a.force)
    if kind is None:
        print("Ближайшие слоты уже заняты загруженными видео. Выходим.")
        return
    print("План:", kind, "→", iso(slot) if slot else "сразу")
    if kind == "short":
        return daily_short(st, today, a, slot)

    # ---------- script
    if a.sample:
        os.environ["SAMPLE_RUN"] = "1"
        from sample import SAMPLE
        long_s = json.loads(json.dumps(SAMPLE))
        short_s = json.loads(json.dumps(SAMPLE))
        short_s["scenes"] = short_s["scenes"][:6]
        facts, urls, topic = "", [], {"topic": SAMPLE["topic"], "title": SAMPLE["title"]}
    else:
        cats = sc_mod.LONG_CATEGORIES if V2 else sc_mod.CATEGORIES
        topic, facts, urls = None, None, None
        for attempt in range(3):          # if a topic has no Wikipedia article, pick another
            try:
                topic = sc_mod.pick_topic(st["history"], cats[(st.get("count", 0) + attempt) % len(cats)])
                facts, urls = sc_mod.research(topic)
                break
            except RuntimeError as e:
                print("Тема не подошла:", e)
        if not facts:
            raise RuntimeError("Не удалось подобрать тему с источниками")
        long_s = sc_mod.write_long(topic, facts, a.minutes)
        long_s = sc_mod.fact_check(long_s, facts)
        short_s = None
        if not a.no_short:
            # the teaser Short is a bonus: if Gemini fails on it, the long video still goes out
            try:
                short_s = sc_mod.write_short(topic, facts, full_video=True)
                short_s = sc_mod.fact_check(short_s, facts)
            except Exception as e:
                print("Short-тизер не получился, публикую только длинное видео:", repr(e)[:200])
                short_s = None
    with open(os.path.join(OUT, "script.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "facts": facts, "long": long_s, "short": short_s}, f, ensure_ascii=False, indent=1)
    words = sum(len(s["narration"].split()) for s in long_s["scenes"])
    print(f"Сценарий: «{long_s['title']}», сцен {len(long_s['scenes'])}, слов {words}")

    # ---------- long video
    n = st.get("count", 0)
    mp4, total = build_video(long_s, "long", False, a.fake_voice, rate=os.environ.get("TTS_RATE", "+6%"), facts=facts)
    num = next((s.get("number") for s in long_s["scenes"] if s["type"] == "big_number"), None)
    png = make_long_thumb(long_s, n, num)
    src = sources_block(urls, facts)
    chapters = chapters_block(long_s["scenes"])
    print("Главы:", chapters or "нет")
    long_id = None
    if not a.dry_run:
        from upload import set_thumbnail, upload
        when = iso(slot)
        long_id = upload(mp4, long_s["title"], description(long_s, src, chapters), long_s.get("tags", []),
                         publish_at=when)
        print("Длинное видео загружено, выйдет", when or "сразу", ": https://youtu.be/" + long_id)
        if not set_thumbnail(long_id, png):
            queue_thumb(long_id, png)
        st["videos"].append({"id": long_id, "title": long_s["title"], "date": today.isoformat(), "type": "long",
                             "seconds": round(total)})
        st["history"].append(topic.get("topic") or long_s["title"])
        st["last_long"] = today.isoformat()
        st["last_long_slot"] = iso(slot)
        st["count"] = n + 1
        save_state(st)

    # ---------- Short teaser, published the next day
    if short_s and not a.no_short:
        smp4, stotal = build_video(short_s, "short", True, a.fake_voice, rate=os.environ.get("TTS_RATE_SHORT", "+10%"),
                                   facts=facts)
        if stotal > 59:
            print(f"Внимание: Short длиннее 59 с ({stotal:.0f} с)")
        if not a.dry_run:
            from upload import upload
            teaser = slot.astimezone(_ny()).replace(hour=TEASER_HOUR)
            when = iso(teaser)
            extra = f"Full story: https://youtu.be/{long_id}" if long_id else ""
            sid = upload(smp4, short_s["title"], description(short_s, src, extra), short_s.get("tags", []),
                         publish_at=when)
            print("Short-тизер загружен, выйдет", when or "сразу", ": https://youtu.be/" + sid)
            st["videos"].append({"id": sid, "title": short_s["title"], "date": today.isoformat(), "type": "short"})
            st["last_short"] = today.isoformat()
            st["last_short_slot"] = iso(teaser)
            save_state(st)


if __name__ == "__main__":
    main()
