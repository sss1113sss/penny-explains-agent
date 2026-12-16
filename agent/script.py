"""Topic -> research (Google Search via Gemini) -> script -> fact check. Free Gemini API key from AI Studio."""
import json
import os
import random
import re

from doodle import ICONS

TYPES = ["narrator", "person", "icons", "big_number", "versus", "chart", "timeline", "headline", "list"]

# Formats that already pull 100-700x views per subscriber on small channels (checked December 2026)
WINNERS = """- How Floyd Mayweather Lost $1 Billion, Explained Like You're 5 (659K views, channel had 5K subs)
- The Uncle Nearest Scandal Explained Like You're 5 (600K views, 5K subs)
- Blackstone Explained Like You're 5 (348K views, 4K subs)
- How Carl Icahn Lost $25 Billion, Explained Like You're 5 (167K views)
- The FTX Scam Explained Like You're 5 (134K views)
- The Bond Market Explained Like You're 5 (32K views)"""

CATEGORIES = [
    "a famous person (athlete, celebrity or billionaire) who lost or blew a huge fortune",
    "a major corporate scandal or fraud that ended in a court verdict or official settlement",
    "how a giant, famous company really makes its money (secretly boring or surprising business model)",
    "a famous financial crash, bubble or collapse from history",
    "an everyday money mystery that confuses adults (why something costs what it costs, hidden fees, how a system works)",
    "a famous con artist or Ponzi scheme and how it fooled smart people",
]

BANNED = """Write like a sharp human YouTuber, not like an AI. Never use these patterns:
- "It's not X, it's Y" / "not just X, but Y" contrasts
- strings of short dramatic fragments ("No warning. No plan. Just chaos.")
- the words: delve, tapestry, testament, landscape, realm, crucial, pivotal, unleash, navigate, intricate, game-changer, buckle up, let's dive in, in today's video, fast forward, little did he know
- rhetorical triplets everywhere, em dashes, "Here's the thing", "Let that sink in"
Vary sentence length naturally. Use plain words a 10-year-old knows. Be specific: names, numbers, dates."""


def _client():
    from google import genai
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Нет GEMINI_API_KEY")
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"})


def _models(client):
    wanted = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
    names = []
    try:
        for m in client.models.list():
            n = (m.name or "").replace("models/", "")
            low = n.lower()
            if "flash" in low and not any(x in low for x in ("image", "tts", "audio", "live", "embedding", "omni")):
                names.append(n)
    except Exception as e:
        print("Список моделей недоступен:", repr(e)[:150])
    names.sort(key=lambda n: ("preview" in n or "exp" in n, "lite" in n, -len(n)))
    base = [wanted, "gemini-flash-latest", "gemini-3.5-flash-lite", "gemini-flash-lite-latest"]
    out = []
    for n in base + names:
        if n not in out:
            out.append(n)
    return out[:5]


def _gen(prompt, as_json=False, search=False, temperature=0.8):
    """Returns (text_or_json, source_urls)."""
    client = _client()
    last = None
    for model in _models(client):
        for _ in range(2):
            try:
                cfg = {"temperature": temperature}
                if search:
                    cfg["tools"] = [{"google_search": {}}]
                elif as_json:
                    cfg["response_mime_type"] = "application/json"
                r = client.models.generate_content(model=model, contents=prompt, config=cfg)
                text = (r.text or "").strip()
                urls = []
                try:
                    gm = r.candidates[0].grounding_metadata
                    for ch in (gm.grounding_chunks or []):
                        if ch.web and ch.web.uri:
                            urls.append((ch.web.title or "", ch.web.uri))
                except Exception:
                    pass
                if as_json:
                    text = re.sub(r"^```(json)?|```$", "", text.strip()).strip()
                    m = re.search(r"[\[{].*[\]}]", text, re.S)
                    return json.loads(m.group(0) if m else text), urls
                return text, urls
            except Exception as e:
                last = e
                print("Gemini", model, "повтор:", repr(e)[:160])
                msg = repr(e)
                if any(x in msg for x in ("404", "NOT_FOUND", "503", "UNAVAILABLE")):
                    break                     # model missing or overloaded: try the next one at once
                if "429" in msg:
                    import time
                    time.sleep(8)
    raise RuntimeError(f"Gemini недоступен: {last}")


# ------------------------------------------------------------------ 1. topic

TOPIC_PROMPT = """You run a fast-growing English YouTube channel "Penny Explains" with doodle-animated videos
in the format "<Topic> Explained Like You're 5". The audience: US adults 25-55 who are curious about money,
business and scandals but hate boring finance talk.

These titles already got huge views on small channels:
{winners}

Pick ONE new topic for the next video in this category: {category}.
The story must be real, finished and well documented, with its own English Wikipedia article.
It must be a story with a clear villain, mistake or surprising twist, big numbers, and a simple lesson.
Avoid anything already covered: {history}.
Avoid topics where the facts are still only rumors. No medical or political-party topics.

Reply with JSON only: {{"topic": "...", "title": "... Explained Like You're 5", "angle": "one sentence: the hook / surprise",
"wikipedia": ["exact English Wikipedia article title", "optional second related article title"]}}"""


def pick_topic(history, category=None):
    cat = category or random.choice(CATEGORIES)
    t, _ = _gen(TOPIC_PROMPT.format(winners=WINNERS, category=cat, history="; ".join(history[-60:]) or "none"),
                as_json=True, temperature=1.0)
    if isinstance(t, list):
        t = t[0]
    print("Тема:", t)
    return t


# ------------------------------------------------------------------ 2. research

RESEARCH_PROMPT = """Below are Wikipedia articles about this topic: {topic}
Angle: {angle}

Using ONLY these articles, write a FACT SHEET for a scriptwriter, as short bullet points:
- the key people and companies, what they did, when, and the money involved (exact numbers with dates)
- the timeline of events (years and months)
- legal status for every accusation: convicted / pleaded guilty / settled / charged / alleged / denied (be precise)
- 3-5 surprising details that make good "wait, what?" moments
- a simple everyday analogy that explains the core idea to a 5-year-old
- what happened in the end and where things stand now (as of the article)
Never add facts that are not in the articles.

ARTICLES:
{articles}"""

WIKI = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "PennyExplainsBot/1.0 (https://github.com/sss1113sss; educational YouTube channel)"}


def _wiki_get(params):
    import urllib.parse
    import urllib.request
    q = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    req = urllib.request.Request(WIKI + "?" + q, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def wiki_articles(names, query, max_chars=45000):
    """Finds Wikipedia articles (by exact title, else by search) and returns [(title, url, text)]."""
    titles = []
    for name in [n for n in (names or []) if n] + [query]:
        try:
            res = _wiki_get({"action": "query", "list": "search", "srsearch": name, "srlimit": 1})
            hits = res.get("query", {}).get("search", [])
            if hits and hits[0]["title"] not in titles:
                titles.append(hits[0]["title"])
        except Exception as e:
            print("Википедия: поиск не удался:", repr(e)[:120])
        if len(titles) >= 2:
            break
    out, budget = [], max_chars
    for t in titles:
        try:
            res = _wiki_get({"action": "query", "prop": "extracts", "explaintext": 1, "titles": t, "redirects": 1})
            page = res["query"]["pages"][0]
            text = re.sub(r"\n==+ (See also|References|External links|Further reading|Notes)[\s\S]*", "", page.get("extract", ""))
            text = text[:budget]
            budget -= len(text)
            if text:
                out.append((page["title"], "https://en.wikipedia.org/wiki/" + page["title"].replace(" ", "_"), text))
        except Exception as e:
            print("Википедия: статья не загрузилась:", t, repr(e)[:120])
    return out


def research(topic):
    arts = wiki_articles(topic.get("wikipedia"), topic["topic"])
    if not arts:
        raise RuntimeError("Не нашёл статью в Википедии по теме — тема пропущена")
    joined = "\n\n".join(f"=== {t} ===\n{txt}" for t, _, txt in arts)
    text, _ = _gen(RESEARCH_PROMPT.format(topic=topic["topic"], angle=topic.get("angle", ""), articles=joined),
                   temperature=0.3)
    urls = [(f"Wikipedia: {t}", u) for t, u, _ in arts]
    print(f"Исследование: {len(text)} символов, статьи: {[t for t, _, _ in arts]}")
    return text, urls


# ------------------------------------------------------------------ 3. script

SCENE_DOC = """Each scene = ONE short spoken sentence (5-18 words, never more) + one visual. Short scenes = fast cuts = people keep watching. Visual "type" is one of:
- "narrator": Penny the coin mascot talks to camera. Fields: penny {{emotion, pose}}, optional icon, optional icon_cue (a word from the narration when the icon pops in)
- "person": a stick figure. Fields: person {{name, hat (top_hat|cap|crown|helmet|none), color (black|blue|red|green|purple|yellow|gray), emotion, pose, hair (short|long|none), glasses (true/false)}}, optional icon, optional bubble (max 10 words, what they say or think)
- "icons": 1-3 icons in a row. Fields: icons [names], labels [max 4 words each, ideally words from the narration], flow (true = arrows between them, for "this leads to that")
- "big_number": a huge number that counts up. Fields: number (like "$25 billion" or "1,200"), label (max 6 words), optional icon
- "versus": two things compared. Fields: left {{icon, label, color}}, right {{icon, label, color}}
- "chart": an animated line. Fields: trend (up|down|up_down|down_up|flat), label (max 6 words), start_label, end_label (max 3 words each, like years)
- "timeline": Fields: points [{{year, label (max 4 words)}}] (2-4 points)
- "headline": a newspaper headline (paraphrase, never a real quote). Fields: source (invented paper name like "The Daily Coin"), headline (max 9 words)
- "list": Fields: title (max 4 words), items (2-4 items, max 5 words each), mark (check|cross)
Every scene may also have "caption": 1-4 BIG words shown on top (only on key moments, about every 3rd scene), and penny {{emotion, pose}} for the little Penny in the corner.
emotion: happy|sad|shocked|angry|smug|neutral. pose: idle|point|shrug|cheer|shock|think (person also: sad|hold).
Icons available: {icons}."""

LONG_PROMPT = """Write the full script for a YouTube video: "{title}"
Channel: "Penny Explains" - doodle videos where Penny, a friendly gold coin, explains money stories like you're 5.
Audience: US adults. Length: {words} words of narration in total (about {minutes} minutes), {scenes} scenes.

FACT SHEET (use ONLY these facts; never invent numbers, quotes, dates or crimes):
{facts}

Story structure that keeps people watching:
1. Hook (first 4 scenes, under 15 seconds, each under 12 words): scene 1 = the shocking end result with a big number ("He made 150 million dollars. Then it was gone."),
   scene 2-3 = the most surprising detail ("He bought a dinosaur skull. And a pyramid tomb."), scene 4 = the question the video answers.
   Never start with "Imagine", "Meet", "Hi", "Welcome", "Today" or a definition. Show a big_number, person or versus in the hook, not narrator.
2. Simple setup with a kid-level analogy (lemonade stand, pizza slices, piggy bank, playground) that we come back to later.
3. The story in order, with a small surprise or "wait, what?" every 30-40 seconds, and short open loops ("but that was not the worst part").
4. The fall / twist / where it stands now.
5. The lesson for normal people in 2-3 scenes, then a one-line ending and "subscribe if this made it simple". Keep it natural.
Legal care: for any accusation use the exact legal status from the fact sheet (convicted, settled, charged, alleged, denied). Do not call anyone a criminal unless convicted.
{banned}

{scene_doc}

Change the visual type often (never the same type 2 times in a row) and put a caption on every 3rd scene.
Spell every name exactly as in the fact sheet. Timeline points must have different years and different labels. Use person scenes for the main characters (keep each character's look the same every time).
Also write:
- "title": the YouTube title, under 70 characters, format like the winners (keep "Explained Like You're 5" when it fits)
- "thumb_text": 2-4 BIG words for the thumbnail that create curiosity (not the title)
- "thumb_icon": one icon name for the thumbnail
- "description": 2-3 sentences for the YouTube description (no links)
- "tags": 8-12 search tags

Return JSON only: {{"title": ..., "thumb_text": ..., "thumb_icon": ..., "description": ..., "tags": [...], "scenes": [{{"type": ..., "narration": ..., ...}}]}}"""

SHORT_PROMPT = """Write a YouTube Shorts script (vertical, 40-55 seconds, {words} words total, {scenes} scenes) for the channel
"Penny Explains" - doodle videos where Penny, a gold coin, explains money like you're 5.
Topic: {title}

FACT SHEET (use ONLY these facts):
{facts}

Rules:
- Scene 1 is the hook: the most shocking fact in under 10 words. No intro.
- Then explain it with one kid-level analogy and 2-3 fast "wait, what?" facts.
- {ending}
- Legal care: exact legal status for every accusation. {banned}

{scene_doc}
Every scene needs a short narration (5-18 words). Use big_number, person, versus and icons scenes most.
Also "title" (under 60 characters, curiosity, no hashtags), "description" (1-2 sentences), "tags" (6-10).
Return JSON only: {{"title": ..., "description": ..., "tags": [...], "scenes": [...]}}"""


def write_long(topic, facts, minutes=10):
    words = int(minutes * 150)
    prompt = LONG_PROMPT.format(title=topic["title"], words=words, minutes=minutes, scenes=int(words / 13),
                                facts=facts, banned=BANNED, scene_doc=SCENE_DOC.format(icons=", ".join(ICONS)))
    data, _ = _gen(prompt, as_json=True, temperature=0.85)
    return validate(data, min_scenes=25)


def write_short(topic, facts, full_video=False):
    ending = ("Last scene: say the full story is on the channel, in a natural way (e.g. 'The full story is even crazier. It's on my channel.')."
              if full_video else "Last scene: a punchy one-line lesson.")
    prompt = SHORT_PROMPT.format(title=topic["title"], words=125, scenes=9, facts=facts, ending=ending,
                                 banned=BANNED, scene_doc=SCENE_DOC.format(icons=", ".join(ICONS)))
    data, _ = _gen(prompt, as_json=True, temperature=0.85)
    return validate(data, min_scenes=5)


# ------------------------------------------------------------------ 4. fact check

CHECK_PROMPT = """You are a strict fact checker for a YouTube channel. Compare every scene's narration and on-screen text
with the FACT SHEET. Find statements that are not supported by it, wrong numbers or dates, or accusations stated
more strongly than the legal status allows (e.g. "fraudster" when only charged).
Also fix any sentence that uses AI-sounding patterns ("not X but Y", dramatic fragments, words like delve or crucial).

FACT SHEET:
{facts}

SCRIPT (index: narration | on-screen text):
{lines}

Return JSON only: a list of fixes [{{"i": index, "narration": "corrected narration", "text_fix": {{"field": "new value"}} }}].
Return [] if everything is fine. Keep fixes minimal, same length and tone."""


def _screen_text(sc):
    keys = ["caption", "number", "label", "bubble", "headline", "start_label", "end_label", "title"]
    parts = [str(sc.get(k)) for k in keys if sc.get(k)]
    parts += [str(x) for x in (sc.get("labels") or []) + (sc.get("items") or [])]
    for side in ("left", "right"):
        if isinstance(sc.get(side), dict) and sc[side].get("label"):
            parts.append(sc[side]["label"])
    for p in sc.get("points") or []:
        parts.append(f"{p.get('year')} {p.get('label')}")
    return " / ".join(parts)


def fact_check(script, facts):
    lines = "\n".join(f"{i}: {sc['narration']} | {_screen_text(sc)}" for i, sc in enumerate(script["scenes"]))
    try:
        fixes, _ = _gen(CHECK_PROMPT.format(facts=facts, lines=lines), as_json=True, temperature=0.2)
        if isinstance(fixes, dict):
            fixes = fixes.get("fixes", [])
        n = 0
        for fx in fixes or []:
            i = int(fx.get("i", -1))
            if 0 <= i < len(script["scenes"]):
                sc = script["scenes"][i]
                if fx.get("narration"):
                    sc["narration"] = str(fx["narration"]).strip()
                    n += 1
                for k, v in (fx.get("text_fix") or {}).items():
                    if k in sc and isinstance(v, str):
                        sc[k] = v
        print("Проверка фактов: исправлено сцен", n)
    except Exception as e:
        print("Проверка фактов пропущена:", repr(e)[:150])
    return script


# ------------------------------------------------------------------ validation

ICON_ALIASES = {"money": "cash", "dollar": "cash", "bitcoin": "crypto", "court": "gavel", "law": "scale",
                "jail": "prison", "building": "company", "office": "company", "home": "house", "boat": "yacht",
                "graph": "chart_up", "stocks": "chart_up", "crash": "chart_down", "idea": "lightbulb",
                "news": "newspaper", "time": "clock", "world": "globe", "store": "shop", "whiskey": "bottle",
                "deal": "handshake", "search": "magnifier", "investigation": "magnifier", "card": "credit_card",
                "piggy": "piggy_bank", "danger": "warning", "boxing": "boxing_glove", "crowd": "people"}


def _icon(name):
    n = str(name or "").strip().lower().replace(" ", "_")
    if n in ICONS:
        return n
    return ICON_ALIASES.get(n, "question")


def validate(data, min_scenes=5):
    if isinstance(data, list):
        data = {"scenes": data}
    scenes = []
    for sc in data.get("scenes") or []:
        if not isinstance(sc, dict) or not str(sc.get("narration", "")).strip():
            continue
        sc["narration"] = re.sub(r"\s+", " ", re.sub(r"\s*[—–]\s*", ", ", str(sc["narration"]))).strip()
        if sc.get("type") not in TYPES:
            sc["type"] = "narrator"
        for k in ("icon", "thumb_icon"):
            if sc.get(k):
                sc[k] = _icon(sc[k])
        if sc.get("icons"):
            sc["icons"] = [_icon(x) for x in sc["icons"]][:3]
        for side in ("left", "right"):
            if isinstance(sc.get(side), dict):
                sc[side]["icon"] = _icon(sc[side].get("icon"))
        if sc["type"] == "icons" and not sc.get("icons"):
            sc["type"] = "narrator"
        if sc["type"] == "big_number" and not re.search(r"\d", str(sc.get("number", ""))):
            sc["type"] = "narrator"
        if sc["type"] == "timeline":
            pts, seen = [], set()
            for p in sc.get("points") or []:
                key = (str(p.get("year")), str(p.get("label")).lower())
                if isinstance(p, dict) and str(p.get("year")) not in {k[0] for k in seen}:
                    seen.add(key)
                    pts.append(p)
            sc["points"] = pts
            if len(pts) < 2:
                sc["type"] = "narrator"
        if sc["type"] == "list" and not sc.get("items"):
            sc["type"] = "narrator"
        if sc["type"] == "headline" and not sc.get("headline"):
            sc["type"] = "narrator"
        if sc["type"] == "person" and not isinstance(sc.get("person"), dict):
            sc["person"] = {"name": "", "emotion": "neutral", "pose": "idle"}
        scenes.append(sc)
    if len(scenes) < min_scenes:
        raise ValueError(f"слишком мало сцен: {len(scenes)}")
    data["scenes"] = scenes
    data["title"] = str(data.get("title") or "").strip()[:95]
    data["thumb_icon"] = _icon(data.get("thumb_icon") or "money_bag")
    data["tags"] = [str(t) for t in (data.get("tags") or [])][:15]
    return data
