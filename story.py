import calendar, json, re, time
import feedparser
from config import CTA_LONG, CTA_SHORT, FEEDS, MIN_LONG_WORDS
from llm import ask, ask_json
import research as R

LOG = []

def log(msg):
    print(msg)
    LOG.append(str(msg)[:3000])

STOP = set("the a an and or of to in on for with as at by from is are was were be its it this that "
           "after over says say new how why what will could more than amid us".split())

def keys(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}

def similar(a, b):
    return len(a & b) / max(1, min(len(a), len(b)))

def norm(url):
    u = url.lower().split("#")[0].split("?")[0]
    return u.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")

class Used:
    """Everything already published: local history plus the channel's real uploads."""
    def __init__(self, history, titles, links):
        self.links = {norm(l) for h in history for l in h["links"]} | {norm(l) for l in links}
        self.keys = [keys(h["fp"]) for h in history] + [keys(t) for t in titles]
        self.fps = [h["fp"] for h in history][-60:] + list(titles)[:20]
    def seen(self, item):
        return norm(item["link"]) in self.links or any(
            similar(item["k"], k) >= 0.5 for k in self.keys if k)
    def seen_links(self, links):
        return any(norm(l) in self.links for l in links)

def fetch_items():
    items = []
    for url in FEEDS:
        try:
            feed = feedparser.parse(R.get(url).content)
            for e in feed.entries[:25]:
                t = e.get("published_parsed") or e.get("updated_parsed")
                if t and time.time() - calendar.timegm(t) > 72 * 3600:
                    continue
                summary = re.sub("<[^>]+>", " ", e.get("summary", ""))[:600]
                items.append({"title": e.title, "summary": summary, "link": e.link,
                              "k": keys(e.title), "k2": keys(e.title + " " + summary)})
        except Exception as ex:
            print("feed skipped:", url, type(ex).__name__)
    return items

def pick(items, used, fmt):
    fresh = [i for i in items if i["k"] and not used.seen(i)]
    if not fresh:
        return None
    hot = [keys(t) for t in R.trending()]
    for i in fresh:
        i["related"] = [j for j in fresh if j is not i and similar(i["k"], j["k"]) >= 0.4]
        i["score"] = len(i["related"]) + 3 * sum(1 for h in hot if h and h <= i["k2"])
    fresh.sort(key=lambda i: i["score"], reverse=True)
    top = fresh[:25]
    menu = "\n".join(f"{n}. {i['title']}" for n, i in enumerate(top))
    reply = ask("scout", "Pick the ONE money story most likely to go viral and matter to ordinary "
                "people, with a clear beginning, middle and consequence. Reply with its number "
                "only, or STATUS: SKIP.\n" + menu)
    if "STATUS: SKIP" in reply:
        return None
    m = re.search(r"\d+", reply)
    first = int(m.group()) if m and int(m.group()) < len(top) else 0
    for item in [top[first]] + [t for n, t in enumerate(top[:6]) if n != first]:
        corpus = R.gather(item, fmt)
        if not corpus or used.seen_links(corpus["links"]):
            continue
        if len(corpus["raw"].split()) < (1100 if fmt == "long" else 250):
            continue
        verdict = ask("scout", "Is this story the same event or core angle as ANY previous video? "
                      "Reply SAME or NEW only.\nSTORY: " + item["title"] +
                      "\nPREVIOUS:\n" + "\n".join(used.fps))
        if "SAME" in verdict.upper():
            continue
        return corpus
    return None

def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))

def sentences(text):
    text = re.sub(r"\[.*?\]|[*#_`]", "", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.split()) > 1]

def squash(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()

def verified(text, raw):
    """Drop every sentence with a number, or a quotation, that is not in the sources."""
    ok, flat = numbers(raw), " " + squash(raw) + " "
    out = []
    for s in sentences(text):
        quotes = re.findall(r"[\"\u201c]([^\"\u201d]{4,})[\"\u201d]", s)
        if numbers(s) <= ok and all(" " + squash(q) + " " in flat for q in quotes):
            out.append(s)
    return out

def words(sents):
    return len(" ".join(sents).split())

def factsheet(story, short):
    reply = ask("analyst",
        "Analyse the SOURCES and build a FACT SHEET for a documentary. One fact per line, "
        "format '- fact [S1,S3]'. Include exact numbers, dates, names, organisations, what each "
        "side said, and the order in which things happened. Keep only facts confirmed by at least "
        "two sources, or stated by an official body (company filing, regulator, court, central "
        "bank). Put anything the sources disagree on under a line 'CONFLICTS:' and never state it "
        "as fact. Add short lines for useful background from BACKGROUND. Mark the single most "
        "overlooked detail with the word OVERLOOKED. Maximum 70 lines.\n\n" + story["text"])
    ok = numbers(story["raw"])
    lines, dropped, conflicts = [], 0, False
    for l in reply.splitlines():
        if l.strip().upper().startswith("CONFLICTS"):
            conflicts = True            # disagreements are never stated as facts
        m = re.match(r"^\s*(?:[-*\u2022]|\d+[.)])\s+(.*)", l)
        if conflicts or not m or len(m[1].split()) < 4:
            continue
        l = m[1].strip()
        if numbers(re.sub(r"\[[^\]]*\]", "", l)) <= ok:   # the [S1,S2] tags are not facts
            lines.append("- " + l)
        else:
            dropped += 1
    need = 6 if short else 12
    log(f"fact sheet: {len(lines)} facts kept, {dropped} dropped for numbers not in sources (need {need})")
    if len(lines) < need:
        log("FACT SHEET MODEL REPLY:\n" + reply)
        return None
    return "\n".join(lines)

def check(sents, facts):
    """Strict second model: remove sentences whose claims the fact sheet does not support."""
    if not sents:
        return sents
    numbered = "\n".join(f"{n}: {s}" for n, s in enumerate(sents))
    data = ask_json("checker",
        'Return ONLY JSON {"unsupported":[sentence numbers]}. A sentence is unsupported if it states '
        "a specific fact, event, number, date, name or quote about THIS story that the FACT SHEET "
        "does not support. General explanations, opinions, transitions and questions are fine.\n"
        f"FACT SHEET:\n{facts}\n\nSENTENCES:\n{numbered}")
    bad = sorted({int(x) for x in data.get("unsupported", []) if str(x).isdigit()})
    drop = set(bad[:max(1, len(sents) // 4)])
    return [s for n, s in enumerate(sents) if n not in drop]

def plan_story(facts):
    """The analyst decides the spine of the story before the writer starts."""
    p = ask_json("analyst",
        'Return ONLY JSON: {"hook":"the most dramatic line of the story: a short real quote from the '
        'fact sheet or one striking fact with a contradiction","turning_points":["3 to 4 key events in '
        'time order, each with its number or date"],"twist":"the detail most people missed",'
        '"outcome":"what happened in the end, with numbers","lesson":"one short line about ordinary '
        'people\'s money"}. Use ONLY the fact sheet.\n\nFACT SHEET:\n' + facts)
    keep = {k: p[k] for k in ("hook", "turning_points", "twist", "outcome", "lesson") if p.get(k)}
    return "STORY PLAN (follow it):\n" + json.dumps(keep, indent=1) if keep else ""

def write_short(story, facts):
    """Under one minute: six beats shaped like the reference stories."""
    plan = plan_story(facts)
    prompt = (
        "Write a vertical-video story in exactly 6 beats, one beat per line, no numbering. "
        "About 100 words in total, so every beat is short.\n"
        "1 COLD OPEN, max 18 words: the most dramatic true line (a short real quote or a striking "
        "fact with a contradiction).\n"
        "2 PIVOT, max 20 words: 'So how did this happen? Here's the story.' plus the first fact.\n"
        "3 One dated fact with a number, max 20 words. Start with So, But or Then.\n"
        "4 The detail most people missed, max 20 words. Start with But or Until.\n"
        "5 The outcome in numbers, then call back to beat 1 with a new meaning, max 24 words.\n"
        "6 The lesson in one line, then one question to the viewer, max 20 words.\n"
        "Output the 6 lines only.\n\n" + plan + "\n\nFACT SHEET (name the outlet when attributing):\n" + facts)
    best = []
    for _ in range(3):
        reply = ask("writer", prompt)
        s = verified(reply, story["raw"])
        log(f"writer try: {len(sentences(reply))} sentences, {len(s)} kept, {words(s)} words")
        if words(s) > words(best):
            best = s
        if 80 <= words(best) <= 125:
            break
    best = check(best, facts)
    log(f"short script after checker: {words(best)} words (need 70 to 140)")
    if not 70 <= words(best) <= 140:
        log("LAST WRITER REPLY:\n" + reply)
        return None
    return best + [CTA_SHORT], [0]

def write_long(story, facts):
    """10 to 15 minutes: eight chapters of about 260 words."""
    plan = plan_story(facts)
    parts = ["COLD OPEN: start with the hook line from the plan, then the pivot 'So how did this "
             "happen? Here's the story.', then the first background fact",
             "who is involved and the background, in small scenes",
             "the wider context and why it matters to ordinary people",
             "what happened first, step by step with dates and time markers",
             "how it escalated, with the evidence and what each side said",
             "THE TURN: the detail most people missed, then the real financial impact in numbers",
             "practical money lessons ordinary people can use, tied to this story",
             "CALLBACK: repeat the hook line with its new meaning, give the one-line lesson, "
             "then one question to the viewer"]
    src = "\n" + plan + "\n\nFACT SHEET (name the outlet when attributing):\n" + facts
    chapters = []
    for n, part in enumerate(parts, 1):
        earlier = " ".join(s for c in chapters for s in c[-5:])
        best = []
        for _ in range(3):
            s = verified(ask("writer",
                f"Chapter {n} of 8 of one spoken story video: {part}. About 260 words. "
                "Do not repeat earlier text and do not greet again. You may explain general finance "
                "ideas, but make no new claims about this story beyond the fact sheet.\n"
                f"ALREADY SAID (end):\n{earlier}" + src), story["raw"])
            s = [x for x in s if not any(x in c for c in chapters)]
            if words(s) > words(best):
                best = s
            if words(best) >= 230:
                break
        chapters.append(best)
    chapters = [check(c, facts) for c in chapters]
    script, starts = [], []
    for c in chapters:
        starts.append(len(script))
        script += c
    script.append(CTA_LONG)
    log(f"long script: {words(script)} words, about {words(script) / 165:.0f} minutes (need {MIN_LONG_WORDS})")
    return (script, starts) if words(script) >= MIN_LONG_WORDS else None

def write_script(story, fmt):
    """Returns (sentences, index of the first sentence of each chapter) or None."""
    facts = factsheet(story, fmt == "short")
    if not facts:
        return None
    story["facts"] = facts
    return write_short(story, facts) if fmt == "short" else write_long(story, facts)

def seo(story, script, fmt):
    seeds = story["queries"][:2]
    terms = []
    for q in seeds + [seeds[0] + " explained"]:
        terms += R.suggest(q)
    terms = list(dict.fromkeys(terms))[:20]
    data = ask_json("seo",
        'Return ONLY JSON: {"fingerprint":"company + event, under 12 words",'
        '"title":"under 70 characters, main keyword first, curiosity but honest",'
        '"description":"2-3 sentence hook containing the main keyword, then 4 short takeaway lines",'
        '"tags":["12 to 15 tags, lowercase, from the viewer searches below plus the story"],'
        '"hashtags":["3 to 5 hashtags"],'
        '"chapters":["8 short keyword-rich chapter titles"],'
        '"hook":"max 9 words for the on-screen hook card, shocking but true"}\n'
        "REAL VIEWER SEARCHES: " + "; ".join(terms) + "\nSCRIPT:\n" + " ".join(script)[:6000])
    ok = numbers(story["raw"])
    def safe(key, default):
        v = str(data.get(key) or default)
        return v if numbers(v) <= ok else default
    clean = lambda t: str(t).replace("<", "").replace(">", "")
    title = clean(safe("title", story["title"]))[:95]
    desc = clean(safe("description", " ".join(script[:3])))
    tags, size = [], 0
    for t in (data.get("tags") or []) + terms[:5]:
        t = clean(t)[:60]
        if t and t not in tags and size + len(t) + 3 < 450:
            tags.append(t)
            size += len(t) + 3
    tags = tags[:15] or ["finance news", "money", "investing"]
    hashtags = [h for h in map(str, data.get("hashtags") or []) if re.fullmatch(r"#\w+", h)][:5]
    if fmt == "short" and "#Shorts" not in hashtags:
        hashtags.insert(0, "#Shorts")
    chapters = [clean(c)[:60] for c in data.get("chapters") or []]
    if len(chapters) != 8:
        chapters = ["Intro", "Background", "Why it matters", "What happened", "How it escalated",
                    "The financial impact", "Money lessons", "Recap"]
    return {"fingerprint": story["title"] + " | " + clean(safe("fingerprint", "")),
            "title": title, "description": desc, "tags": tags, "hashtags": hashtags,
            "chapters": chapters, "hook": clean(safe("hook", title))[:70]}
