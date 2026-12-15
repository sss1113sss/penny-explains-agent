"""Penny Explains agent.

Every run (daily cron) checks whether a new long video is due (every LONG_EVERY_DAYS days).
If yes: topic -> research -> 8-12 min doodle video + thumbnail -> publish,
then a 40-55 s Short teaser of the same story, scheduled for the next day.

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
        if i:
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
            ev.append((s["start"] + 0.12, "pop"))
        for t in render.cue_times(s, keys) if keys else []:
            ev.append((t, "pop"))
    return ev


def build_video(script, name, vertical, fake_voice, rate):
    work = os.path.join(OUT, name + "_tts")
    scenes = script["scenes"]
    t0 = time.time()
    voice = audio.voice_scenes(scenes, work, rate=rate, fake=fake_voice)
    total = len(voice) / audio.SR
    print(f"Озвучка готова: {total:.0f} с ({time.time() - t0:.0f} с)")
    sfx = audio.sfx_track(total, sfx_events(scenes))
    music = audio.music_track(total, os.path.join(ROOT, "assets", "music"))
    wav = audio.mix(voice, sfx, music, os.path.join(OUT, name + ".wav"))
    mp4 = os.path.join(OUT, name + ".mp4")
    t0 = time.time()
    render.render_video(scenes, wav, mp4, vertical=vertical)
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
    parts.append("Penny Explains: money, business and scandals explained like you're 5. "
                 "Animated doodles, narrated with a synthetic voice. Not financial advice.")
    tags = " ".join("#" + re.sub(r"[^A-Za-z0-9]", "", t) for t in script.get("tags", [])[:3])
    parts.append(tags)
    return "\n\n".join(p for p in parts if p)


def peak_time(hour_et):
    """Next publish slot at hour_et New York time (US audience peak). None = publish right away."""
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    now = dt.datetime.now(ny)
    slot = now.replace(hour=hour_et, minute=0, second=0, microsecond=0)
    if slot - now < dt.timedelta(minutes=20):
        return None                       # too late for today's slot: publish now
    return slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


LONG_HOUR = int(os.environ.get("LONG_HOUR_ET", "14"))      # 2 PM New York
SHORT_HOUR = int(os.environ.get("SHORT_HOUR_ET", "16"))    # 4 PM New York
TEASER_HOUR = int(os.environ.get("TEASER_HOUR_ET", "17"))  # 5 PM New York


def find_topic(st, offset=0):
    cats = sc_mod.CATEGORIES
    for attempt in range(3):          # if a topic has no Wikipedia article, pick another
        try:
            topic = sc_mod.pick_topic(st["history"], cats[(st.get("count", 0) + offset + attempt) % len(cats)])
            facts, urls = sc_mod.research(topic)
            return topic, facts, urls
        except RuntimeError as e:
            print("Тема не подошла:", e)
    raise RuntimeError("Не удалось подобрать тему с источниками")


def daily_short(st, today, a):
    """A standalone Short on its own new topic (days without a long video)."""
    topic, facts, urls = find_topic(st, offset=3)
    short_s = sc_mod.write_short(topic, facts, full_video=False)
    short_s = sc_mod.fact_check(short_s, facts)
    with open(os.path.join(OUT, "script.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "facts": facts, "short": short_s}, f, ensure_ascii=False, indent=1)
    smp4, stotal = build_video(short_s, "short", True, a.fake_voice, rate=os.environ.get("TTS_RATE_SHORT", "+10%"))
    if a.dry_run:
        return
    from upload import upload
    when = peak_time(SHORT_HOUR)
    sid = upload(smp4, short_s["title"], description(short_s, sources_block(urls, facts)), short_s.get("tags", []),
                 publish_at=when)
    print("Short загружен, выйдет", when or "сразу", ": https://youtube.com/shorts/" + sid)
    st["videos"].append({"id": sid, "title": short_s["title"], "date": today.isoformat(), "type": "short"})
    st["history"].append(topic.get("topic") or short_s["title"])
    st["last_short"] = today.isoformat()
    save_state(st)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="built-in test script, no Gemini")
    ap.add_argument("--dry-run", action="store_true", help="do not upload")
    ap.add_argument("--fake-voice", action="store_true", help="silent voice (no internet)")
    ap.add_argument("--force", action="store_true", help="make a long video even if not due")
    ap.add_argument("--minutes", type=float, default=float(os.environ.get("LONG_MINUTES", "10")))
    ap.add_argument("--no-short", action="store_true")
    a = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    install_fonts()
    st = load_state()
    today = dt.date.today()
    every = int(os.environ.get("LONG_EVERY_DAYS", "2"))
    now = dt.datetime.now(dt.timezone.utc)
    if not (a.force or a.sample or a.dry_run) and st.get("last_run_at"):
        hours = (now - dt.datetime.fromisoformat(st["last_run_at"])).total_seconds() / 3600
        if hours < 12:
            print(f"Последняя публикация была {hours:.1f} ч назад (это запасной запуск). Выходим.")
            return
    if not (a.dry_run or a.sample):
        st["last_run_at"] = now.isoformat()   # saved together with the first upload

    long_due = True
    if not (a.force or a.sample or a.dry_run) and st.get("last_long"):
        days = (today - dt.date.fromisoformat(st["last_long"])).days
        long_due = days >= every
    if not long_due:
        if st.get("last_short") == today.isoformat():
            print("Сегодня Short уже вышел. Выходим.")
            return
        print("Длинное видео не сегодня: делаю отдельный Short на новую тему.")
        return daily_short(st, today, a)

    # ---------- script
    if a.sample:
        from sample import SAMPLE
        long_s = json.loads(json.dumps(SAMPLE))
        short_s = json.loads(json.dumps(SAMPLE))
        short_s["scenes"] = short_s["scenes"][:6]
        facts, urls, topic = "", [], {"topic": SAMPLE["topic"], "title": SAMPLE["title"]}
    else:
        cats = sc_mod.CATEGORIES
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
        short_s = None if a.no_short else sc_mod.write_short(topic, facts, full_video=True)
        if short_s:
            short_s = sc_mod.fact_check(short_s, facts)
    with open(os.path.join(OUT, "script.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "facts": facts, "long": long_s, "short": short_s}, f, ensure_ascii=False, indent=1)
    words = sum(len(s["narration"].split()) for s in long_s["scenes"])
    print(f"Сценарий: «{long_s['title']}», сцен {len(long_s['scenes'])}, слов {words}")

    # ---------- long video
    n = st.get("count", 0)
    mp4, total = build_video(long_s, "long", False, a.fake_voice, rate=os.environ.get("TTS_RATE", "+6%"))
    num = next((s.get("number") for s in long_s["scenes"] if s["type"] == "big_number"), None)
    png = thumb.make_thumb(os.path.join(OUT, "thumb.png"), long_s.get("thumb_text") or "Explained",
                           long_s.get("thumb_icon", "money_bag"), variant=n, number=num if n % 3 == 2 else None)
    src = sources_block(urls, facts)
    long_id = None
    if not a.dry_run:
        from upload import set_thumbnail, upload
        when = peak_time(LONG_HOUR)
        long_id = upload(mp4, long_s["title"], description(long_s, src), long_s.get("tags", []), publish_at=when)
        print("Длинное видео загружено, выйдет", when or "сразу", ": https://youtu.be/" + long_id)
        set_thumbnail(long_id, png)
        st["videos"].append({"id": long_id, "title": long_s["title"], "date": today.isoformat(), "type": "long",
                             "seconds": round(total)})
        st["history"].append(topic.get("topic") or long_s["title"])
        st["last_long"] = today.isoformat()
        st["count"] = n + 1
        save_state(st)

    # ---------- Short teaser, published the next day
    if short_s and not a.no_short:
        smp4, stotal = build_video(short_s, "short", True, a.fake_voice, rate=os.environ.get("TTS_RATE_SHORT", "+10%"))
        if stotal > 59:
            print(f"Внимание: Short длиннее 59 с ({stotal:.0f} с)")
        if not a.dry_run:
            from upload import upload
            when = peak_time(TEASER_HOUR)
            extra = f"Full story: https://youtu.be/{long_id}" if long_id else ""
            sid = upload(smp4, short_s["title"], description(short_s, src, extra), short_s.get("tags", []),
                         publish_at=when)
            print("Short-тизер загружен, выйдет", when or "сразу", ": https://youtu.be/" + sid)
            st["videos"].append({"id": sid, "title": short_s["title"], "date": today.isoformat(), "type": "short"})
            st["last_short"] = today.isoformat()
            save_state(st)


if __name__ == "__main__":
    main()
