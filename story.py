import calendar, re, time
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

def verified(text, raw):
    """Drop every sentence containing a number that is not in the sources."""
    ok = numbers(raw)
    return [s for s in sentences(text) if numbers(s) <= ok]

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

def write_short(story, facts):
    """About 2 minutes, 13 beats, shaped like the reference stories."""
    prompt = (
        "Write a vertical-video story as exactly 13 beats, one beat per line, no numbering. "
        "Each beat is 22 to 32 words, except beat 2 (12 to 20 words).\n"
        "1 Cold open: the most striking true fact, with a contradiction (X, yet Y).\n"
        "2 Pivot: 'So how did this happen? Here's the story.' plus the first background fact.\n"
        "3-4 Who is involved and the setup, one number each.\n"
        "5-8 Escalation in time order, one dated fact and one number per beat. Start each beat "
        "by linking to the previous one (So, But, Then, Until).\n"
        "9 The overlooked detail most people missed.\n"
        "10 The outcome in numbers.\n"
        "11 What it means for ordinary people's money.\n"
        "12 The lesson in one line.\n"
        "13 One question to the viewer.\n"
        "Output the 13 lines only.\n\nFACT SHEET (name the outlet when attributing):\n" + facts)
    best = []
    for _ in range(3):
        reply = ask("writer", prompt)
        s = verified(reply, story["raw"])
        log(f"writer try: {len(sentences(reply))} sentences, {len(s)} kept, {words(s)} words")
        if words(s) > words(best):
            best = s
        if words(best) >= 300:
            break
    best = check(best, facts)
    log(f"short script after checker: {words(best)} words (need 260)")
    if words(best) < 260:
        log("LAST WRITER REPLY:\n" + reply)
        return None
    return best + [CTA_SHORT], [0]

def write_long(story, facts):
    parts = ["a gripping cold open: the most striking true fact with a contradiction, then the "
             "pivot 'So how did this happen? Here's the story.'",
             "who is involved and the background",
             "the wider context and why it matters now",
             "what happened first, step by step with dates",
             "how it escalated, with the evidence and what each side said",
             "the detail most people overlooked, then the real financial impact in numbers",
             "practical money lessons ordinary people can use",
             "a short recap, the one-line lesson, and one question to the viewer"]
    src = "\nFACT SHEET (name the outlet when attributing):\n" + facts
    chapters = []
    for n, part in enumerate(parts, 1):
        earlier = " ".join(s for c in chapters for s in c[-6:])
        best = []
        for _ in range(3):
            s = verified(ask("writer",
                f"Chapter {n} of 8 of one spoken documentary: {part}. About 520 words. "
                "Do not repeat earlier text and do not greet again. You may explain general finance "
                "ideas, but make no new claims about this story beyond the fact sheet.\n"
                f"ALREADY SAID (end):\n{earlier}" + src), story["raw"])
            s = [x for x in s if not any(x in c for c in chapters)]
            if words(s) > words(best):
                best = s
            if words(best) >= 440:
                break
        chapters.append(best)
    chapters = [check(c, facts) for c in chapters]
    script, starts = [], []
    for c in chapters:
        starts.append(len(script))
        script += c
    script.append(CTA_LONG)
    print("script words:", words(script))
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
