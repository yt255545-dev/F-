from urllib.parse import parse_qs, quote, urlparse
import feedparser, requests, trafilatura
from config import OFFICIAL
from llm import ask_json

UA = {"User-Agent": "Mozilla/5.0 (compatible; FinanceStoryBot/1.0)"}

def get(url):
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    return r

def domain(url):
    return urlparse(url).netloc.lower().removeprefix("www.")

def trending():
    try:
        feed = feedparser.parse(get("https://trends.google.com/trending/rss?geo=US").content)
        return [e.title for e in feed.entries]
    except Exception:
        return []

def suggest(q):
    try:
        return get("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q="
                   + quote(q)).json()[1]
    except Exception:
        return []

def real_url(link):
    if "bing.com/news/apiclick" in link:
        return parse_qs(urlparse(link).query).get("url", [link])[0]
    return link

def search(q):
    out = []
    for url in ("https://www.bing.com/news/search?format=rss&q=" + quote(q),
                "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q=" + quote(q + " when:7d")):
        try:
            for e in feedparser.parse(get(url).content).entries[:8]:
                out.append({"title": e.title, "link": real_url(e.link), "summary": ""})
        except Exception:
            pass
    return out

def page(link):
    try:
        return trafilatura.extract(get(link).text) or ""
    except Exception:
        return ""

def wiki(title):
    try:
        j = get("https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(title.replace(" ", "_"))).json()
        if j.get("type") == "standard" and len(j.get("extract", "")) > 200:
            return j["extract"], j["content_urls"]["desktop"]["page"]
    except Exception:
        pass
    return None

def gather(item, fmt):
    """Collect many independent sources about ONE story, the way a person would search the web."""
    info = ask_json("scout",
                    'Return ONLY JSON: {"queries":["3 short news search queries about this exact story"],'
                    '"entities":["up to 2 main companies, institutions or topics for background"]}\n'
                    f"HEADLINE: {item['title']}\nSUMMARY: {item['summary']}")
    queries = [str(q) for q in info.get("queries", [])][:3] or [item["title"]]
    cands = [{"title": item["title"], "link": item["link"], "summary": item["summary"]}]
    cands += [{"title": j["title"], "link": j["link"], "summary": j["summary"]}
              for j in item.get("related", [])[:5]]
    for q in queries:
        cands += search(q)[:6]
    docs, seen = [], set()
    limit = 7 if fmt == "long" else 4
    for n, c in enumerate(cands):
        dom = domain(c["link"])
        if dom in seen or "google.com" in dom or "bing.com" in dom:
            continue
        text = page(c["link"])
        if len(text.split()) < 120 and n == 0 and len(c["summary"].split()) > 25:
            text = c["summary"]
        if len(text.split()) < (25 if n == 0 else 120):
            continue
        seen.add(dom)
        docs.append((dom, c["link"], text[:3200]))
        if len(docs) >= limit:
            break
    background = []
    for e in [str(x) for x in info.get("entities", [])][:2]:
        w = wiki(e)
        if w:
            background.append((e, w[0][:1200], w[1]))
    official = any(d[0].endswith(OFFICIAL) for d in docs)
    if len(docs) < 2 and not official:
        return None
    labelled = "\n\n".join(f"SOURCE S{n} ({d[0]}):\n{d[2]}" for n, d in enumerate(docs, 1))
    labelled += "".join(f"\n\nBACKGROUND ({b[0]}, Wikipedia):\n{b[1]}" for b in background)
    raw = "\n".join(d[2] for d in docs) + "\n".join(b[1] for b in background)
    return {"title": item["title"], "text": labelled[:16000], "raw": raw,
            "links": [d[1] for d in docs], "wiki": [b[2] for b in background],
            "queries": queries, "sources": len(docs)}
