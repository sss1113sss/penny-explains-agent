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

# Long videos (VIDEO_FORMAT=v2): evergreen money questions people search for. In this niche the long videos with
# views are question titles (checked December 2026): "Who Does America Owe $40 Trillion?" 1.16M on a 14K channel,
# "Why Every Country Is in Debt? And Who Do They Owe?" 2.7M, "Why Different Currencies Have Different Values?" 2.4M,
# "Why Can't We Just Print More Money?" 1M, "Why Nobody Can Afford a Home Anymore" 558K. Celebrity and company stories
# got 0-5 views as long videos on this channel.
LONG_CATEGORIES = [
    "a big money question about how the whole system works (debt, printing money, banks, currencies, the Fed, bonds), "
    "asked the way a curious adult would type it into YouTube search",
    "a money question about everyday life that people worry about (house prices, rent, inflation, credit cards, wages, "
    "groceries), asked as a 'why' question, with the latest real numbers",
    "a money question from the news (tariffs, the national debt, the stock market, a bubble, a country in trouble), "
    "turned into a simple question title, neutral, no party politics",
    "how a part of the money world really works that most people use but never understood (credit scores, insurance, "
    "stock markets, index funds, loans, taxes)",
]

# The old story categories (still used when VIDEO_FORMAT=v1)
LONG_WINNERS = """- Who Does America Owe $40 Trillion? (Explained Like You're 5) (1.16M views, channel had 14K subs)
- Why Every Country Is in Debt? And Who Do They Owe? (2.7M views)
- Why Different Currencies Have Different Values? (2.4M views)
- Why Can't We Just Print More Money? (1M views)
- Why Nobody Can Afford a Home Anymore (558K views)
- If You Don't Understand Bonds, You Don't Understand Money (262K views)"""

CATEGORIES = [
    "a famous person (athlete, celebrity or billionaire) who lost or blew a huge fortune",
    "a major corporate scandal or fraud that ended in a court verdict or official settlement",
    "how a giant, famous company really makes its money (secretly boring or surprising business model)",
    "a famous financial crash, bubble or collapse from history",
    "an everyday money mystery that confuses adults (why something costs what it costs, hidden fees, how a system works)",
    "a famous con artist or Ponzi scheme and how it fooled smart people",
    # the biggest "explained like you're 5" hits right now are big money questions people hear in the news
    # (e.g. "Who does America owe $40 trillion?" got over a million views on a small channel)
    "a big money question people hear about in the news (the national debt, inflation, tariffs, house prices, "
    "interest rates, the stock market, the Fed), turned into a simple question title with the latest real numbers",
]

# ------------------------------------------------------------------ Shorts v2
# What works for money Shorts on small channels right now (vidIQ, December 2026):
#   TheRealWhy (animated, 19K subs): "The Speed Camera That Paid Good Drivers." 18M, "The Junk Mail Prank That Fooled
#   A Bank." 17M, "The 1 Penny Trap That Invented 99 Cent Prices." 2.3M, "She Read the Fine Print... And Won $10,000!" 832K.
#   "Why Prices End in 99" 321K on a 157-subscriber channel, "Why Billionaires Take $0 Salary" 61K.
#   On this channel: "How Nicolas Cage Blew $150 Million" 1,149 views, every other Short 1-80.
# So every Short is ONE true story with a problem, a mystery and a clever payoff, told like to a friend,
# 45-58 seconds, with a curiosity title. No "explained like you're 5" in Shorts.
SHORT_FORMATS = {
    "trick": {
        "category": "a true story where one clever person, town or company beat a system with a simple money trick, "
                    "loophole, prank or rule change (a reward that changed behavior, fine print someone actually read, "
                    "a promotion that backfired on a company, a pricing trick that changed how we shop)",
        "title": 'The <Thing> That <Did Something Surprising>.  e.g. "The Speed Camera That Paid Good Drivers." / '
                 '"The Pudding Cups That Bought A Lifetime Of Flights." / "The Contest That Owed A Kid A Fighter Jet."',
        "seeds": "the Pudding Guy (David Phillips, Healthy Choice air miles), Leonard v. PepsiCo (Harrier jet), "
                 "Pepsi Number Fever, the McDonald's Monopoly fraud, "
                 "the Hoover free flights promotion, the cobra effect, Dr Pepper's 10-2-4, the Bic pen pricing, "
                 "the Arizona Iced Tea 99 cents price",
    },
    "why": {
        "category": "an everyday money mystery everyone has noticed but nobody explained, with a surprising true "
                    "reason behind it (why prices end in 99, why billionaires take a $1 salary, why movie popcorn costs "
                    "so much, why casinos have no clocks, why printer ink costs more than the printer)",
        "title": 'Why <Everyday Thing> <Paradox>  e.g. "Why Prices End In 99" / "Why Billionaires Take A $1 Salary" / '
                 '"Why Movie Popcorn Costs $9"',
        "seeds": "psychological pricing (prices ending in 99), the $1 salary of CEOs, the razor and blades model "
                 "(cheap printers, expensive ink), De Beers and the diamond myth, airline overbooking, the Kytch and "
                 "McDonald's ice cream machines, casino chips, loss leader pricing, the decoy effect at the cinema",
    },
    "fortune": {
        "category": "a famous person everyone knows who made a huge fortune and blew or lost it in a surprising, "
                    "specific way (strange purchases, one bad deal, a trusted manager)",
        "title": 'How <Famous Name> Blew $<Number>  e.g. "How Nicolas Cage Blew $150 Million"',
        "seeds": "MC Hammer, Mike Tyson, Johnny Depp, Allen Iverson, Antoine Walker, Curt Schilling's 38 Studios, "
                 "Kim Basinger and the town of Braselton, Jack Whittaker the lottery winner, Ronaldinho, Vince Young, "
                 "Evander Holyfield, Mark Twain and the Paige typesetting machine",
    },
    "scheme": {
        "category": "a famous con, scam or heist that fooled smart people or a big company, and the small mistake "
                    "that got it caught (finished story, court verdict known)",
        "title": 'The <Thing> That Fooled <Who>  e.g. "The Fake Heiress Who Fooled New York Banks" / '
                 '"The Man Who Sold The Eiffel Tower Twice"',
        "seeds": "Victor Lustig, Anna Sorokin, Frank Abagnale's checks (as he claimed vs what is proven), the Great "
                 "Salad Oil Swindle, the Bre-X gold fraud, the Thai Facebook ad fraud of Evaldas "
                 "Rimasauskas against Google and Facebook, the Antwerp diamond heist, the Hatton Garden heist",
    },
}
# trick stories have the biggest proven ceiling, so they come up twice per round
SHORT_ROTATION = ["trick", "why", "fortune", "trick", "scheme", "why"]

SHORT_TOPIC_PROMPT = """You pick topics for "Penny Explains", an English YouTube Shorts channel: 50-second cartoon
stories about money, told by Penny, a friendly gold coin. Audience: US adults 18-45 scrolling Shorts.

These Shorts got millions of views on small channels (copy the KIND of story and the title style, never the topic):
- The Speed Camera That Paid Good Drivers. (18M views)
- The Junk Mail Prank That Fooled A Bank. (17M)
- The 1 Penny Trap That Invented 99 Cent Prices. (2.3M)
- She Read the Fine Print... And Won $10,000! (832K)
- Why Prices End In 99 (321K, channel had 157 subscribers)
- How Nicolas Cage Blew $150 Million (our own best Short)

Pick ONE true story for the next Short in this category: {category}
Title style: {title_style}
{seeds}
The story needs: a problem or situation everyone knows, something strange that happens, a question the viewer wants
answered, and a clever or shocking answer with a real number. It must be real and documented, with its own
English Wikipedia article (or a section of one). No rumors, no medical or party-politics topics.
Never use a story or a title from the example list above: those are other channels' videos.
Avoid anything already covered: {history}.
Also avoid these, other channels covered them recently: {crowded}.

Reply with JSON only: {{"topic": "...", "title": "the Short title in that style, under 55 characters",
"angle": "one sentence: the problem, the strange part and the payoff",
"search": "3-5 word YouTube search query for this story",
"wikipedia": ["exact English Wikipedia article title", "optional second related article title"]}}"""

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


_dead_models = set()


def _gen(prompt, as_json=False, search=False, temperature=0.8):
    """Returns (text_or_json, source_urls)."""
    import time
    client = _client()
    last = None
    models = [m for m in _models(client) if m not in _dead_models]
    for round_ in range(3):               # all models overloaded (503/429) happens often: wait and go again
        if round_:
            print(f"Все модели Gemini заняты, жду {30 * round_} с и пробую снова")
            time.sleep(30 * round_)
        for model in list(models):
            if model in _dead_models:
                continue
            for _ in range(2):
                try:
                    return _gen_once(client, model, prompt, as_json, search, temperature)
                except Exception as e:
                    last = e
                    print("Gemini", model, "повтор:", repr(e)[:160])
                    msg = repr(e)
                    if "404" in msg or "NOT_FOUND" in msg:
                        _dead_models.add(model)
                        break                 # model missing: skip for the rest of this run
                    if any(x in msg for x in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE")):
                        break                 # overloaded or quota-limited: try the next model right away
    raise RuntimeError(f"Gemini недоступен: {last}")


def _gen_once(client, model, prompt, as_json, search, temperature):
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


# ------------------------------------------------------------------ 1. topic

TOPIC_PROMPT = """You run a fast-growing English YouTube channel "Penny Explains" with doodle-animated videos
in the format "<Topic> Explained Like You're 5". The audience: US adults 25-55 who are curious about money,
business and scandals but hate boring finance talk.

These titles already got huge views on small channels (copy the format, NOT the topics):
{winners}

Pick ONE new topic for the next video in this category: {category}.
The story must be real, finished and well documented, with its own English Wikipedia article.
It must be a story with a clear villain, mistake or surprising twist, big numbers, and a simple lesson.
Dozens of faceless channels already retell the most famous stories (Nicolas Cage, FTX, Enron, Madoff, Theranos,
Mayweather, WeWork...). Prefer a story that most people have NOT seen a video about yet, but that has an
instantly clickable hook (a famous brand, product or person everyone knows, plus a shocking number).
Avoid anything already covered: {history}.
Also avoid these, other channels covered them recently: {crowded}.
Avoid topics where the facts are still only rumors. No medical or political-party topics.
If the category is a money question, the topic is the question itself (no villain needed), the title is the question
people would type into search ("Who Does America Owe $40 Trillion?", "Why Can't We Just Print More Money?"),
"Explained Like You're 5" may follow it in brackets, stay neutral, no party politics.

Reply with JSON only: {{"topic": "...", "title": "... Explained Like You're 5", "angle": "one sentence: the hook / surprise",
"search": "3-5 word YouTube search query for this story",
"wikipedia": ["exact English Wikipedia article title", "optional second related article title"]}}"""


def competition(query, days=120):
    """Recent YouTube videos on the same story, via the free YouTube Data API key (YT_API_KEY, optional).
    Returns a list of (title, channel, views) or None when no key / error."""
    key = os.environ.get("YT_API_KEY")
    if not key or not query:
        return None
    import datetime as dt
    import urllib.parse
    import urllib.request
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        q = urllib.parse.urlencode({"part": "snippet", "q": query, "type": "video", "maxResults": 15,
                                    "publishedAfter": after, "relevanceLanguage": "en", "key": key})
        with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/search?" + q, timeout=30) as r:
            items = json.loads(r.read().decode()).get("items", [])
        ids = ",".join(i["id"]["videoId"] for i in items if i.get("id", {}).get("videoId"))
        views = {}
        if ids:
            q = urllib.parse.urlencode({"part": "statistics", "id": ids, "key": key})
            with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/videos?" + q, timeout=30) as r:
                for v in json.loads(r.read().decode()).get("items", []):
                    views[v["id"]] = int(v.get("statistics", {}).get("viewCount", 0))
        words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", query)][:3]
        out = []
        for i in items:
            vid = i.get("id", {}).get("videoId")
            title = i.get("snippet", {}).get("title", "")
            if vid and sum(w in title.lower() for w in words) >= min(2, len(words)):   # really about the same story
                out.append((title, i["snippet"].get("channelTitle", ""), views.get(vid, 0)))
        return out
    except Exception as e:
        print("Проверка конкуренции пропущена:", repr(e)[:150])
        return None


# Winter season (January 2027, see season.json): every new topic is a winter story.
WINTER_NOTE = """

WINTER SEASON: this month every video is about WINTER. The story itself must be about snow, ice, cold,
a blizzard, winter holidays, winter sports or a winter product, and that must be the heart of the story, not a
detail. Still a true money story with its own English Wikipedia article. Examples of the KIND of story (check the
list of covered topics): Frederic Tudor, the "Ice King" who sold New England ice to the tropics; the Salt Lake City
2002 Winter Olympics bid scandal; the cost of the Sochi 2014 Winter Olympics; Griddy and the huge power bills of the
February 2021 Texas winter storm; UGG boots and the fight over the name; the Great Blizzard of 1888; Denver giving
back the 1976 Winter Olympics. No New Year, Christmas or Santa topics (already done)."""


def pick_topic(history, category=None, short_format=None, forced=None):
    """Asks Gemini for a topic. With YT_API_KEY set, rejects stories that 3+ channels covered in the last 4 months.
    short_format: a key of SHORT_FORMATS -> a Short story topic in that format (v2).
    forced: the owner's own topic from a manual run (workflow input "topic"): the story must be about it,
    and the check against other channels is skipped."""
    cat = category or random.choice(CATEGORIES)
    fmt = SHORT_FORMATS.get(short_format) if short_format else None
    crowded, best = [], None
    for attempt in range(3):
        hist = "; ".join(history[-60:]) or "none"
        if fmt:
            seeds = f"Good real examples you may use if not covered yet: {fmt['seeds']}." if fmt.get("seeds") else ""
            if forced:
                seeds = (f"THE OWNER CHOSE THE SUBJECT OF THIS SHORT: {forced}\n"
                         "The story must be about exactly this subject (keep the title style above).")
            prompt = SHORT_TOPIC_PROMPT.format(category=fmt["category"], title_style=fmt["title"], seeds=seeds,
                                               history=hist, crowded="; ".join(crowded) or "none")
        else:
            winners = LONG_WINNERS if cat in LONG_CATEGORIES else WINNERS
            prompt = TOPIC_PROMPT.format(winners=winners, category=cat, history=hist,
                                         crowded="; ".join(crowded) or "none")
        import winter_fx
        if winter_fx.active() and not forced:
            prompt += WINTER_NOTE
        t, _ = _gen(prompt, as_json=True, temperature=1.0)
        if isinstance(t, list):
            t = t[0]
        print("Тема:", t)
        if forced:
            return t
        rivals = competition(t.get("search") or t.get("topic"))
        if rivals is None:
            return t
        print(f"Конкуренты за 4 месяца: {len(rivals)}", [f"{r[0][:50]} ({r[2]})" for r in rivals[:5]])
        if best is None or len(rivals) < best[0]:
            best = (len(rivals), t)
        if len(rivals) < 3:
            return t
        crowded.append(t.get("topic", ""))
    print("Все темы заняты конкурентами, беру наименее занятую")
    return best[1]


# ------------------------------------------------------------------ 2. research

RESEARCH_PROMPT = """Below are Wikipedia articles about this topic: {topic}
Angle: {angle}

Using ONLY these articles, write a DETAILED FACT SHEET for a scriptwriter who must fill a 10-minute video,
as 35-60 bullet points:
- the key people and companies, who they were before the story, what they did, when, and the money involved
  (exact numbers with dates)
- a detailed timeline of events (years and months), including the small steps between the big moments
- legal status for every accusation: convicted / pleaded guilty / settled / charged / alleged / denied (be precise)
- 6-10 surprising details that make good "wait, what?" moments (odd purchases, mistakes, coincidences, reactions)
- who else was affected (investors, employees, customers) and how
- 2 simple everyday analogies that explain the core idea to a 5-year-old
- what happened in the end and where things stand now (as of the article)
Never add facts that are not in the articles.
The FIRST line of your answer must be "SUPPORTED: yes" if the articles tell the main event of this story (who did
what, and what came of it), even when some details or numbers of the angle are missing or different: then build
the fact sheet from what the articles do say, and leave the rest out. Write "SUPPORTED: no" only if the articles
are about something else, or the main event itself is missing from them.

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
    first, _, rest = text.strip().partition("\n")
    if first.strip().upper().lstrip("*# ").startswith("SUPPORTED"):
        # only the first word after the colon counts ("SUPPORTED: yes, but not all numbers" is a yes)
        verdict = re.sub(r"[^a-z]", " ", first.lower().split(":", 1)[-1]).split()
        if verdict and verdict[0] == "no":
            raise RuntimeError(f"Статьи {[t for t, _, _ in arts]} не подтверждают историю — тема пропущена")
        text = rest.strip()
    urls = [(f"Wikipedia: {t}", u) for t, u, _ in arts]
    print(f"Исследование: {len(text)} символов, статьи: {[t for t, _, _ in arts]}")
    return text, urls


# ------------------------------------------------------------------ 3. script

SCENE_DOC = """Each scene = ONE short spoken sentence (5-18 words, never more) + one visual. Short scenes = fast cuts = people keep watching. Visual "type" is one of:
- "narrator": Penny the coin mascot talks to camera. Fields: penny {{emotion, pose}}, optional icon, optional icon_cue (a word from the narration when the icon pops in)
- "person": a cartoon character from the story. Fields: person {{name, hat (top_hat|cap|crown|helmet|none), color (black|blue|red|green|purple|yellow|gray), emotion, pose, hair (short|long|none), glasses (true/false), look {{gender (male|female), age (kid|teen|adult|old), skin (light|fair|tan|olive|brown|dark), hair_style (short|spiky|curly|long|curly_long|ponytail|bun|bald), hair_color (black|dark_brown|brown|blonde|ginger|gray|white), outfit (suit|hoodie|tshirt|dress|coat|uniform), shirt_color, beard (true/false)}}}}, optional icon, optional bubble (max 10 words, what they say or think). Give the same person the same name and the same look in every scene.
- "icons": 1-3 icons in a row. Fields: icons [names], labels [max 4 words each, ideally words from the narration], flow (true = arrows between them, for "this leads to that")
- "big_number": a huge number that counts up. Fields: number (like "$25 billion" or "1,200"), label (max 6 words), optional icon
- "versus": two things compared. Fields: left {{icon, label, color}}, right {{icon, label, color}}
- "chart": an animated line. Fields: trend (up|down|up_down|down_up|flat), label (max 6 words), start_label, end_label (max 3 words each, like years)
- "timeline": Fields: points [{{year, label (max 4 words)}}] (2-4 points)
- "headline": a newspaper headline (paraphrase, never a real quote). Fields: source (invented paper name like "The Daily Coin"), headline (max 9 words)
- "list": Fields: title (max 4 words), items (2-4 items, max 5 words each), mark (check|cross)
Every scene may also have "caption": 1-4 BIG words shown on top (only on key moments, about every 3rd scene), and penny {{emotion, pose}} for Penny.
The video is a cartoon: every scene also gets "place", where this moment happens: studio|office|bank|shop|street|park|home|kitchen|classroom|hospital|factory|gym. Keep one place for 2-4 scenes in a row and change it when the story moves (a CEO in an office, savings at the bank, prices at the shop). Optional "night": true for night scenes. Charts, numbers, lists and icons are shown on a big whiteboard in that place.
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

Change the visual type often (never the same type 2 times in a row; keep narrator scenes rare and always give them an icon).
Put a caption (2-4 words) on scene 1 and about every 3rd scene — caption must NEVER repeat the same words/number as "number" or "label" (e.g. if number is "$36 billion", caption is "GONE IN 48 HOURS", not "$36 BILLION").
Spell every name exactly as in the fact sheet. Timeline points must have different years and different labels. Use person scenes for the main characters (keep each character's look the same every time).
PENNY'S OWN TAKE: exactly ONE line in the video is Penny's own opinion or a dry joke about the story ("Honestly? I would have kept the dinosaur skull."), a line a generic AI script would never write. Different every video, never a fixed catchphrase, never a new fact or number: facts stay from the fact sheet. YouTube pays for channels with their own voice, not for templated scripts.
Chapters: put "chapter": "2-5 word chapter title" on scene 1 and on the first scene of each new part of the story
(5-8 chapters in total, at least 1 minute apart). Chapter titles must create curiosity, e.g. "The $50 million mistake".
LENGTH IS CRITICAL: the narration must really add up to about {words} words in {scenes}+ scenes. Short drafts get rejected.
Use the whole fact sheet: every surprising detail, the people affected, the small steps between the big moments.
Also write:
- "title": the YouTube title, under 70 characters, format like the winners (keep "Explained Like You're 5" when it fits)
- "thumb_text": 2-3 BIG words for the thumbnail that ADD to the title (a stake, an emotion, a result), never repeat it
- "thumb_icon": one icon name for the thumbnail
- "description": 2-3 sentences for the YouTube description (no links). The first sentence repeats the title's promise in plain words people type into search, so title, thumbnail and description promise the same thing.
- "tags": 8-12 search tags

Return JSON only: {{"title": ..., "thumb_text": ..., "thumb_icon": ..., "description": ..., "tags": [...], "scenes": [{{"type": ..., "narration": ..., ...}}]}}"""

EXPAND_PROMPT = """This YouTube script is too short: {have} words of narration, it needs about {words} words ({minutes} minutes).
Rewrite it as a longer version with about {scenes} scenes. Keep the hook (first 4 scenes) and the ending as they are.
Add new scenes in the middle using facts from the FACT SHEET that the script does not use yet: more details,
more "wait, what?" moments, the people affected, the small steps between the big moments, and come back to the
kid-level analogy. Keep the same rules: one short sentence (5-18 words) per scene, same JSON fields, chapters,
captions, never the same visual type twice in a row, exact legal status, use ONLY facts from the fact sheet.
{banned}

FACT SHEET:
{facts}

SCRIPT (JSON):
{script}

Return the FULL new script as JSON only, same format (title, thumb_text, thumb_icon, description, tags, scenes)."""


def _words(data):
    return sum(len(str(s.get("narration", "")).split()) for s in data.get("scenes") or [])


def _gen_script(prompt, temperature=0.85, min_scenes=5):
    last = None
    for attempt in range(3):
        raw, _ = _gen(prompt, as_json=True, temperature=temperature)
        try:
            return validate(raw, min_scenes=min_scenes)
        except ValueError as e:
            last = e
            shape = list(raw.keys())[:8] if isinstance(raw, dict) else f"{type(raw).__name__}[{len(raw) if hasattr(raw, '__len__') else ''}]"
            print(f"Пустой/короткий ответ Gemini (попытка {attempt + 1}/3): {e}, структура: {shape}")
    raise last


def write_long(topic, facts, minutes=10):
    words = int(minutes * 130)                   # actual pace with scene gaps is ~116-130 words/min
    prompt = LONG_PROMPT.format(title=topic["title"], words=words, minutes=minutes, scenes=int(words / 13),
                                facts=facts, banned=BANNED, scene_doc=SCENE_DOC.format(icons=", ".join(ICONS)))
    data = _gen_script(prompt, temperature=0.85, min_scenes=25)
    for _ in range(2):                           # Gemini tends to stop at ~half the requested length
        have = _words(data)
        print(f"Длина сценария: {have} слов из {words}")
        if have >= words * 0.85:
            break
        try:
            longer, _ = _gen(EXPAND_PROMPT.format(have=have, words=words, minutes=minutes, scenes=int(words / 13),
                                                  banned=BANNED, facts=facts,
                                                  script=json.dumps(data, ensure_ascii=False)),
                             as_json=True, temperature=0.7)
            if isinstance(longer, dict):
                for k in ("title", "thumb_text", "thumb_icon", "description", "tags"):
                    if not longer.get(k) and data.get(k):
                        longer[k] = data[k]
            longer = validate(longer, min_scenes=25)
            if _words(longer) > have:
                data = longer
                print(f"После расширения: {_words(data)} слов")
            else:
                break
        except Exception as e:
            print("Удлинить сценарий не удалось:", repr(e)[:150])
            break
    return data


SHORT_PROMPT = """Write a high-retention YouTube Shorts script (vertical, 40-50 seconds, {words} words total, {scenes} scenes) for the channel
"Penny Explains" - witty doodle videos where Penny explains wild money stories to US adults 25-55 in plain English.
Topic: {title}

FACT SHEET (use ONLY these facts; never exaggerate numbers):
{facts}

Rules (84% of viewers swipe away in the first 2 seconds if the hook is slow):
- Scene 1 is the scroll-stopping hook: 4-9 words MAX (~2 seconds). Lead with the shocking number or paradox.
  GOOD: "This man lost $36 billion in two days." / "He blew $150 million on pure chaos."
  BAD: "Bill Hwang's family office managed..." / "Imagine your piggy bank..." / "Meet..." / "Today..." / "In 2021..."
- Scene 1 MUST be type "big_number", "versus", "headline", or "person" — NEVER "narrator".
- Scene 1 MUST have a punchy "caption" (2-4 words) that complements the visual (NEVER repeats "number" or "label").
- Fast cuts: write {scenes} short scenes, each 5-11 words (never more than 12 words), so the visual changes every 2-3 seconds.
- Never use the same visual "type" twice in a row. Use "narrator" at most 2 times total (and ALWAYS with an "icon").
- Smart, sharp, plain English for adults — skip baby talk like "imagine your piggy bank is full of toys". Use one quick, clever everyday analogy only if it hits fast.
- Pack in 3-4 rapid "wait, what?" facts that escalate.
- Put a "caption" (2-4 words, never duplicating "number") on every 2nd or 3rd scene.
- PENNY'S OWN TAKE: exactly ONE line in the video is Penny's own opinion or a dry joke about the story ("Honestly? I would have kept the dinosaur skull."), a line a generic AI script would never write. Different every video, never a fixed catchphrase, never a new fact or number: facts stay from the fact sheet. YouTube pays for channels with their own voice, not for templated scripts.
- {ending}
- Legal care: exact legal status for every accusation. Check that "title" and "description" use the EXACT numbers from the fact sheet (never round $300 million up to a billion). {banned}

{scene_doc}
Also "title" (under 60 characters, curiosity, accurate numbers, no hashtags), "description" (1-2 sentences, accurate numbers), "tags" (6-10).
Return JSON only: {{"title": ..., "description": ..., "tags": [...], "scenes": [...]}}"""

SHORT_PROMPT_V2 = """Write a YouTube Shorts script for "Penny Explains": a {seconds}-second cartoon story about money,
told by Penny, a friendly gold coin, to US adults scrolling Shorts. Total narration: {words} words in {scenes} scenes.
Story: {title}
Angle: {angle}

FACT SHEET (use ONLY these facts; never invent or round up numbers, names, dates or crimes):
{facts}

Tell it like a sharp friend telling a crazy true story at a party, not like a teacher. Plain, warm, a bit funny.
No baby talk, no "imagine your piggy bank", no "explained like you're 5", no "Hi, I'm Penny", no "subscribe".
Use this structure (it is the structure of money Shorts with 2-18M views):
1. HOOK, scene 1 (spoken in 2-3 seconds, 6-13 words): the situation everyone knows plus the strange fact, in one
   sentence. GOOD: "A guy bought 12,000 pudding cups and flew free for life." / "Every price at the store ends in 99,
   and it's not for you." BAD: anything starting with "Imagine", "Meet", "Today", "In 1997", "Have you ever", a name
   the viewer doesn't know yet, or a definition.
2. SETUP, scenes 2-4: the problem or the rules everyone followed. Concrete people, places, numbers.
3. THE STRANGE PART, scenes 5-7: what someone did that made no sense, then ONE scene that is a direct question
   the viewer now wants answered, in your own words about THIS story. That question scene ends with "?".
4. PAYOFF, scenes 8-12: the clever mechanism or the shocking answer, with the real number shown on screen.
5. PUNCHLINE, last scene (5-12 words): a funny or sharp last line that lands the point. When the story explains
   why something everyday exists, end with "And that's why ..." tied back to the hook. Never a moral lecture,
   never "subscribe".
{ending}
It is ONE story about ONE thing: every scene follows from the one before it, like a story, never a list of loose
facts. A 12-year-old hearing it once must follow it: no jargon (excise, demonetized, fractional, liquidity...)
unless you say it in plain words. Concrete beats abstract: a person, a place, a thing, a number.
Before the scenes, write the "beats" (one plain sentence each) and build the scenes from them.
Every scene = ONE spoken sentence of 4-11 words (never more), so the picture changes every 2-3 seconds.
Count the words: the whole narration must stay under {max_words} words.
Tell it as scenes the viewer WATCHES (this is how the 2-18M view money Shorts work): almost every sentence says
what a person DOES right now, in the present tense ("He changes every price tag to 99 cents.", "The cashier slips the
dollar into his pocket."). Give the story 2-4 clear roles: the one who does the clever or crazy thing, the one who
loses or laughs at him (a boss, a rival, a company), and the people around them.
Put 1-2 short lines that the people say out loud into the narration, in quotes, with who says it
('The rival laughs: "Nobody will notice one cent."'), and the same words in that person's "bubble".
Show what is happening: "person" scenes for at least half of the scenes (same name and look every time), and
big_number / versus / icons / headline / chart only for the key numbers and objects.
If the story is a popular legend or one theory among several, say so once in a few words ("the story goes").
Scene 1 MUST be "person", "big_number", "versus" or "headline", never "narrator". Use "narrator" (Penny) at most
2 times. Never the same visual "type" twice in a row. Put a "caption" (2-4 BIG words, never repeating the number) on
scene 1 and on about every 3rd scene.
PENNY'S OWN TAKE: exactly ONE line in the video is Penny's own opinion or a dry joke about the story ("Honestly? I would have kept the dinosaur skull."), a line a generic AI script would never write. Different every video, never a fixed catchphrase, never a new fact or number: facts stay from the fact sheet. YouTube pays for channels with their own voice, not for templated scripts.
Legal care: exact legal status for every accusation.
{banned}

{scene_doc}
Also write "title": use the planned title "{title}" unless a fact is wrong in it (under 55 characters, curiosity,
exact numbers, no hashtags, no "explained"), "description" (one sentence that restates the hook as a question, then
one sentence of context), "tags" (6-10 search tags).
Return JSON only: {{"beats": {{"hook": ..., "setup": ..., "strange": ..., "question": ..., "answer": ...,
"punchline": ...}}, "title": ..., "description": ..., "tags": [...], "scenes": [...]}}"""


SHORT_FIX_PROMPT = """Fix these exact problems in the YouTube Shorts script below:
{issues}

Keep ONLY facts from the FACT SHEET (exact numbers, exact legal status). Return the FULL fixed script as JSON only,
same format (title, description, tags, scenes).
{banned}

FACT SHEET:
{facts}

SCRIPT (JSON):
{script}"""

_BAD_HOOK_STARTS = ("imagine", "meet", "hi", "hello", "hey", "welcome", "today", "have you ever")


def _short_issues(data):
    """Checks the failure modes that caused instant Shorts swipe-aways."""
    scenes = data.get("scenes") or []
    issues = []
    if len(scenes) < 11:
        issues.append(f"- Too few scenes ({len(scenes)}): split into 13-16 short scenes of 5-11 words each for fast 2-3s cuts.")
    if scenes:
        s0 = scenes[0]
        if s0.get("type") == "narrator":
            issues.append('- Scene 0 cannot be "narrator": change it to "big_number", "headline", "versus", or "person".')
        n0 = str(s0.get("narration") or "").strip()
        if len(n0.split()) > 11:
            issues.append(f"- Scene 0 hook is too long ({len(n0.split())} words): rewrite as 4-9 punchy words.")
        low = n0.lower()
        if any(low.startswith(p + " ") or low.startswith(p + ",") for p in _BAD_HOOK_STARTS) or re.match(r"^in (19|20)\d\d\b", low):
            issues.append(f'- Scene 0 starts weakly ("{n0[:30]}"): lead straight with the shocking number or paradox.')
    narr_count = sum(1 for s in scenes if s.get("type") == "narrator")
    if narr_count > 2:
        issues.append(f'- Too many "narrator" scenes ({narr_count}): keep at most 2 total (always with an icon) and replace the rest with big_number/icons/person/versus/chart/headline.')
    if any(scenes[i].get("type") == "narrator" and scenes[i - 1].get("type") == "narrator" for i in range(1, len(scenes))):
        issues.append('- Two "narrator" scenes appear in a row: never repeat the same visual type consecutively.')
    return issues


def _short_issues_v2(data, target_words):
    """Checks for the v2 story Short: length, hook, mystery question, punchline."""
    issues = _short_issues(data)
    scenes = data.get("scenes") or []
    words = _words(data)
    if words > target_words * 1.18:
        issues.append(f"- Too long: {words} words. Cut to about {target_words} words; the Short must stay under 58 seconds.")
    if words < target_words * 0.72:
        issues.append(f"- Too short: {words} words. Write about {target_words} words.")
    mid = scenes[2:-2]
    if mid and not any(str(s.get("narration", "")).strip().endswith("?") for s in mid):
        issues.append("- No mystery question in the middle: add one scene (about 40% in) that asks the question the "
                      "viewer now wants answered, ending with '?'.")
    if scenes:
        last = str(scenes[-1].get("narration", "")).lower()
        if "subscribe" in last or last.startswith("so remember"):
            issues.append("- The last scene must be a sharp punchline (5-12 words), not 'subscribe' or a moral.")
    people = sum(1 for s in scenes if s.get("type") == "person")
    if scenes and people < len(scenes) * 0.4:
        issues.append(f"- Only {people} of {len(scenes)} scenes show the people of the story: make at least half of "
                      "the scenes 'person' scenes where someone does something, with a short bubble.")
    title = str(data.get("title") or "")
    if "explained" in title.lower() or len(title) > 60:
        issues.append("- Title must be under 55 characters and must not contain 'explained'.")
    return issues


SHORT_WORDS = int(os.environ.get("SHORT_WORDS", "135"))     # ~150 words/min with trimmed pauses -> ~52-56 s


def write_short(topic, facts, full_video=False):
    if os.environ.get("VIDEO_FORMAT", "v2") != "v1":
        return write_short_v2(topic, facts, full_video)
    ending = ("Last scene: punchy teaser that the full story is on the channel (e.g. 'The full collapse is even wilder — it's on my channel.')."
              if full_video else "Last scene: a sharp, punchy one-line takeaway (4-10 words).")
    prompt = SHORT_PROMPT.format(title=topic["title"], words=115, scenes=15, facts=facts, ending=ending,
                                 banned=BANNED, scene_doc=SCENE_DOC.format(icons=", ".join(ICONS)))
    data = _gen_script(prompt, temperature=0.85, min_scenes=5)
    issues = _short_issues(data)
    if issues:
        print("Short доработка:", len(issues), "замечаний")
        try:
            fixed, _ = _gen(SHORT_FIX_PROMPT.format(issues="\n".join(issues), banned=BANNED, facts=facts,
                                                    script=json.dumps(data, ensure_ascii=False)),
                            as_json=True, temperature=0.6)
            if isinstance(fixed, dict):
                for k in ("title", "description", "tags"):
                    if not fixed.get(k) and data.get(k):
                        fixed[k] = data[k]
            fixed = validate(fixed, min_scenes=5)
            if len(_short_issues(fixed)) < len(issues):
                data = fixed
                print("Short улучшен, осталось замечаний:", len(_short_issues(data)))
        except Exception as e:
            print("Short доработка не удалась:", repr(e)[:150])
    return data


EXAMPLE_TITLES = ["The Speed Camera That Paid Good Drivers", "The Junk Mail Prank That Fooled A Bank",
                  "The 1 Penny Trap That Invented 99 Cent Prices", "She Read the Fine Print... And Won $10,000",
                  "Why Prices End In 99"]


def _copied_title(title):
    k = _norm_key(title)
    return any(k == _norm_key(t) for t in EXAMPLE_TITLES)


def write_short_v2(topic, facts, full_video=False):
    words = SHORT_WORDS
    ending = ("The very last scene, after the punchline idea, may say in under 10 words that the full story is on the "
              "channel." if full_video else "")
    prompt = SHORT_PROMPT_V2.format(title=topic.get("title", ""), angle=topic.get("angle", ""), words=words,
                                    max_words=int(words * 1.1), scenes=14, seconds=55, facts=facts, ending=ending, banned=BANNED,
                                    scene_doc=SCENE_DOC.format(icons=", ".join(ICONS)))
    data = _gen_script(prompt, temperature=0.85, min_scenes=8)
    for round_ in range(2):
        issues = _short_issues_v2(data, words)
        if not issues:
            break
        print(f"Short доработка ({round_ + 1}):", len(issues), "замечаний:", " | ".join(i[2:60] for i in issues))
        try:
            fixed, _ = _gen(SHORT_FIX_PROMPT.format(issues="\n".join(issues), banned=BANNED, facts=facts,
                                                    script=json.dumps(data, ensure_ascii=False)),
                            as_json=True, temperature=0.6)
            if isinstance(fixed, dict):
                for k in ("title", "description", "tags"):
                    if not fixed.get(k) and data.get(k):
                        fixed[k] = data[k]
            fixed = validate(fixed, min_scenes=8)
            # never take a rewrite that makes an already short script shorter (Dec 22: 94 -> 75 words, a 29 s Short)
            shrunk = _words(fixed) < min(_words(data), words * 0.8)
            if len(_short_issues_v2(fixed, words)) < len(issues) and not shrunk:
                data = fixed
            elif shrunk:
                print(f"Доработка укоротила сценарий до {_words(fixed)} слов, оставляю прежний")
        except Exception as e:
            print("Short доработка не удалась:", repr(e)[:150])
            break
    limit_narrator(data)
    print(f"Short: {_words(data)} слов, {len(data['scenes'])} сцен, «{data.get('title')}»")
    return data


# ------------------------------------------------------------------ 4. fact check

CHECK_PROMPT = """You are a strict fact checker for a YouTube channel. Compare the TITLE, DESCRIPTION, THUMB_TEXT,
and every scene's narration and on-screen text with the FACT SHEET.
Every number in the TITLE, the narration AND the on-screen text must appear in the fact sheet: replace or remove
any other.
Find statements not supported by it, wrong or exaggerated numbers/dates (e.g. saying "billion" when the fact sheet says "$300 million"),
or accusations stated more strongly than the legal status allows (e.g. "fraudster" when only charged).
Also fix any sentence that uses AI-sounding patterns ("not X but Y", dramatic fragments, words like delve or crucial).

FACT SHEET:
{facts}

METADATA:
TITLE: {title}
DESCRIPTION: {description}
THUMB_TEXT: {thumb_text}

SCRIPT (index: narration | on-screen text):
{lines}

Return JSON only:
{{"meta": {{"title": "only if wrong", "description": "only if wrong", "thumb_text": "only if wrong"}},
  "fixes": [{{"i": index, "narration": "corrected narration", "text_fix": {{"field": "new value"}} }}]}}
Omit meta keys that are fine, and return "fixes": [] if all scenes are fine. Keep fixes minimal, same length and tone.
If you fix the title, write a complete natural headline with correct grammar (never just swap a number into it,
e.g. never "stole a 300 million dollars"), under 60 characters."""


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
        res, _ = _gen(CHECK_PROMPT.format(
            facts=facts,
            title=script.get("title", ""),
            description=script.get("description", ""),
            thumb_text=script.get("thumb_text", ""),
            lines=lines,
        ), as_json=True, temperature=0.2)
        meta = res.get("meta") if isinstance(res, dict) else None
        fixes = res.get("fixes", []) if isinstance(res, dict) else res
        if isinstance(meta, dict):
            for k, lim in (("title", 95), ("description", 600), ("thumb_text", 40)):
                v = meta.get(k)
                if isinstance(v, str) and v.strip() and k in script and script.get(k) != v.strip():
                    script[k] = v.strip()[:lim]
                    print(f"Проверка фактов: исправлен {k} → {script[k][:80]}")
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


# ------------------------------------------------------------------ numbers on screen must come from the facts

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _nums(text):
    out = set()
    for m in _NUM.findall(str(text or "")):
        n = m.replace(",", "").rstrip(".")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        out.add(n)
    return out


def _small(n):
    try:
        return float(n) <= 12
    except ValueError:
        return True


def unsupported(text, fact_nums):
    """Numbers in text that the fact sheet never mentions (small counts like 2 or 10 are fine)."""
    return sorted(n for n in _nums(text) if not _small(n) and n not in fact_nums)


SCREEN_KEYS = ("caption", "number", "label", "bubble", "headline", "start_label", "end_label", "title")


def strip_unsupported_numbers(scenes, facts):
    """Deterministic last check (the AI fact check let "$9,600 per gallon" through): any on-screen text whose number
    is not in the fact sheet is removed, a big_number with an invented number becomes a plain scene, and
    animation texts with invented numbers are dropped. Returns how many things were removed."""
    fn = _nums(facts)
    n = 0
    for sc in scenes:
        if sc.get("type") == "big_number" and unsupported(sc.get("number"), fn):
            print("Число не из фактов, убираю:", sc.get("number"))
            sc["type"] = "icons" if sc.get("icon") else "narrator"
            if sc.get("icon"):
                sc["icons"] = [sc["icon"]]
                sc["labels"] = []
            sc.pop("number", None)
            n += 1
        for k in SCREEN_KEYS:
            if k in sc and isinstance(sc[k], str) and unsupported(sc[k], fn):
                print("Текст с числом не из фактов, убираю:", sc[k])
                sc.pop(k)
                n += 1
        for k in ("labels", "items"):
            if isinstance(sc.get(k), list):
                keep = [x for x in sc[k] if not unsupported(x, fn)]
                n += len(sc[k]) - len(keep)
                sc[k] = keep
        for side in ("left", "right"):
            if isinstance(sc.get(side), dict) and unsupported(sc[side].get("label"), fn):
                sc[side]["label"] = ""
                n += 1
        if isinstance(sc.get("person"), dict) and unsupported(sc["person"].get("bubble"), fn):
            sc["person"].pop("bubble")
            n += 1
        if sc.get("anim"):
            keep = [e for e in sc["anim"] if not unsupported(e.get("text"), fn)]
            n += len(sc["anim"]) - len(keep)
            sc["anim"] = keep if len(keep) >= 2 else None
            if not sc["anim"]:
                sc.pop("anim")
        for w in unsupported(sc.get("narration"), fn):
            print("Внимание: в тексте число не из фактов:", w, "|", sc.get("narration", "")[:80])
    sc_type_fix(scenes)
    return n


def fix_title(script, facts, fallback=""):
    """A title with a number that the fact sheet never mentions ("Why Printers Cost $30 But Ink Costs $60") is
    replaced by the planned topic title, or by the hook line when that one is short and clean."""
    fn = _nums(facts)
    title = str(script.get("title") or "")
    if not unsupported(title, fn):
        return False
    hook = str((script.get("scenes") or [{}])[0].get("narration") or "").strip().rstrip(".")
    for cand in (fallback, hook):
        cand = str(cand or "").strip()
        if cand and len(cand) <= 60 and not unsupported(cand, fn) and "explained" not in cand.lower():
            print(f"Заголовок с числом не из фактов: «{title}» → «{cand}»")
            script["title"] = cand
            return True
    print(f"Внимание: в заголовке число не из фактов: «{title}»")
    return False


def sc_type_fix(scenes):
    """After removals: list or icons scenes left empty become Penny talking."""
    for sc in scenes:
        if sc.get("type") == "list" and not sc.get("items"):
            sc["type"] = "narrator"
        if sc.get("type") == "icons" and not sc.get("icons"):
            sc["type"] = "narrator"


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


def _norm_key(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _upgrade_narrator(sc):
    """Turn a repetitive/opening bare narrator scene into a richer visual when metadata allows."""
    if sc.get("icon"):
        sc["type"] = "icons"
        sc["icons"] = [sc["icon"]]
        sc["labels"] = [sc["caption"]] if sc.get("caption") else []
        return
    if sc.get("caption"):
        sc["type"] = "headline"
        sc["source"] = "THE DAILY COIN"
        sc["headline"] = sc.pop("caption")


def _infer_type(sc):
    """The picture type that the fields of a scene describe (narrator when there is none)."""
    if isinstance(sc.get("person"), dict) and sc["person"].get("name"):
        return "person"
    if re.search(r"\d", str(sc.get("number") or "")):
        return "big_number"
    if isinstance(sc.get("left"), dict) and isinstance(sc.get("right"), dict):
        return "versus"
    if sc.get("headline"):
        return "headline"
    if isinstance(sc.get("points"), list) and len(sc["points"]) >= 2:
        return "timeline"
    if isinstance(sc.get("items"), list) and sc["items"]:
        return "list"
    if sc.get("trend"):
        return "chart"
    if isinstance(sc.get("icons"), list) and sc["icons"]:
        return "icons"
    return "narrator"


def limit_narrator(data, keep=2):
    """v2 Shorts: Penny talking alone at most `keep` times. Gemini often ignores this (a published Short had 7 of
    14 scenes with only Penny), so the extra ones show the main person of the story instead, or a big icon."""
    scenes = data.get("scenes") or []
    cast = [s["person"] for s in scenes if s.get("type") == "person" and isinstance(s.get("person"), dict)
            and s["person"].get("name")]
    main = None
    if cast:
        names = [p["name"] for p in cast]
        top = max(set(names), key=names.count)
        main = next(p for p in cast if p["name"] == top)
    narr = [i for i, s in enumerate(scenes) if s.get("type") == "narrator"]
    # keep the last narrator scene (Penny's punchline) and one more, change the rest
    keep_ids = set(narr[-keep:]) if keep else set()
    changed = 0
    for i in narr:
        if i in keep_ids:
            continue
        sc = scenes[i]
        prev = scenes[i - 1].get("type") if i else None
        use_person = main and (prev != "person" or not sc.get("icon"))
        if use_person:
            pn = sc.get("penny") or {}
            sc["type"] = "person"
            sc["person"] = {**{k: v for k, v in main.items() if k != "bubble"},
                            "emotion": pn.get("emotion", main.get("emotion", "neutral")),
                            "pose": pn.get("pose", "idle") if pn.get("pose") in ("point", "shrug", "think", "shock")
                            else "idle"}
        elif sc.get("icon"):
            sc["type"] = "icons"
            sc["icons"] = [sc["icon"]]
            sc["labels"] = [sc["caption"]] if sc.get("caption") else []
        else:
            continue
        changed += 1
    if changed:
        print(f"Сцен только с Пенни было {len(narr)}, заменено на людей и значки: {changed}")
    return data


TEXT_KEYS = ("headline", "source", "caption", "number", "label", "title", "bubble", "place", "mark", "trend", "icon_cue")


def _flat_text(v):
    """Gemini sometimes returns a text field as an object or a list; the renderer needs a string."""
    if v is None or isinstance(v, (str, int, float)):
        return v
    if isinstance(v, dict):
        for k in ("text", "headline", "title", "value", "label", "name", "line", "quote"):
            if isinstance(v.get(k), (str, int, float)) and str(v[k]).strip():
                return v[k]
        vals = [str(x) for x in v.values() if isinstance(x, (str, int, float)) and str(x).strip()]
        return vals[0] if vals else ""
    if isinstance(v, (list, tuple)):
        return " ".join(str(_flat_text(x)) for x in v if _flat_text(x) not in (None, ""))
    return str(v)


def validate(data, min_scenes=5):
    if isinstance(data, list):
        data = data[0] if (len(data) == 1 and isinstance(data[0], dict) and "scenes" in data[0]) else {"scenes": data}
    if not isinstance(data, dict):
        data = {"scenes": []}
    for wrap_key in ("script", "short", "video", "long", "data"):
        if not data.get("scenes") and isinstance(data.get(wrap_key), dict) and data[wrap_key].get("scenes"):
            data = data[wrap_key]
            break
    scenes = []
    for sc in data.get("scenes") or []:
        if isinstance(sc, dict) and isinstance(sc.get("visual"), dict) and sc["visual"].get("type"):
            # Gemini sometimes nests the picture: {"narration": ..., "visual": {"type": "person", ...}}
            vis = sc.pop("visual")
            for k in ("headline", "source", "caption") if sc.get("type") in ("narrator", "headline") else ():
                if k != "caption":
                    sc.pop(k, None)
            sc.update(vis)
        if isinstance(sc, dict) and not str(sc.get("narration", "")).strip():
            # Gemini sometimes renames the field; accept the common variants instead of dropping the scene
            for alt in ("voiceover", "voice_over", "voice", "speech", "line"):
                if isinstance(sc.get(alt), str) and sc[alt].strip():
                    sc["narration"] = sc[alt]
                    break
        if not isinstance(sc, dict) or not str(sc.get("narration", "")).strip():
            continue
        for k in TEXT_KEYS:
            if k in sc and not isinstance(sc[k], (str, int, float, type(None))):
                sc[k] = _flat_text(sc[k])
        if isinstance(sc.get("person"), dict):
            for k in ("name", "bubble", "say", "emotion", "pose"):
                if k in sc["person"] and not isinstance(sc["person"][k], (str, int, float, type(None))):
                    sc["person"][k] = _flat_text(sc["person"][k])
        sc["narration"] = re.sub(r"\s+", " ", re.sub(r"\s*[—–]\s*", ", ", str(sc["narration"]))).strip()
        if isinstance(sc.get("visual"), str) and sc["visual"].strip().lower() in TYPES and sc.get("type") not in TYPES:
            sc["type"] = sc["visual"].strip().lower()
        if sc.get("type") not in TYPES or sc.get("type") == "narrator":
            # the type is missing, unknown or plain "narrator" although the scene carries a picture: use the picture
            sc["type"] = _infer_type(sc)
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
        # Avoid showing the exact same text in both top caption and big_number/label
        if sc["type"] == "big_number" and sc.get("caption"):
            ck = _norm_key(sc["caption"])
            if ck and ck in (_norm_key(sc.get("number")), _norm_key(sc.get("label"))):
                sc.pop("caption", None)
        # Never open on bare narrator or stack narrator scenes back to back when we can upgrade them
        if sc["type"] == "narrator" and (not scenes or scenes[-1].get("type") == "narrator"):
            _upgrade_narrator(sc)
        scenes.append(sc)
    if len(scenes) < min_scenes:
        raise ValueError(f"слишком мало сцен: {len(scenes)}")
    data["scenes"] = scenes
    data["title"] = str(data.get("title") or "").strip()[:95]
    data["thumb_icon"] = _icon(data.get("thumb_icon") or "money_bag")
    data["tags"] = [str(t) for t in (data.get("tags") or [])][:15]
    return data
