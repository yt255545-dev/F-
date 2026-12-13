FEEDS = [
    "https://www.cnbc.com/id/10000664/device/rss/rss.html",
    "https://www.cnbc.com/id/10001147/device/rss/rss.html",
    "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    "https://www.cnbc.com/id/15839069/device/rss/rss.html",
    "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "https://finance.yahoo.com/news/rssindex",
    "https://feeds.bbci.co.uk/news/business/rss.xml",
    "https://www.theguardian.com/uk/business/rss",
    "https://www.theguardian.com/money/rss",
    "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
    "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml",
    "https://feeds.npr.org/1006/rss.xml",
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://www.sec.gov/news/pressreleases.rss",
    "https://www.ftc.gov/feeds/press-release.xml",
    "https://www.ecb.europa.eu/rss/press.html",
    "https://www.investing.com/rss/news_25.rss",
    "https://techcrunch.com/category/fintech/feed/",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
]
OFFICIAL = ("federalreserve.gov", "sec.gov", "ftc.gov", "ecb.europa.eu", "treasury.gov", "bls.gov")

# One local model per job. Each is downloaded only when first needed (and only if no API answers).
# Each role tries its models in order, so a retired tag just moves to the next.
# Override a role with e.g. LOCAL_WRITER=llama3.1:8b
MODELS = {
    "scout":   ["llama3.2:3b", "qwen2.5:3b"],                  # fast: topics, queries, same-or-new
    "analyst": ["qwen2.5:7b", "qwen3:8b", "llama3.1:8b"],      # careful: reads sources, fact sheet
    "writer":  ["gemma3:4b", "llama3.1:8b", "qwen2.5:7b"],     # natural spoken storytelling
    "checker": ["qwen2.5:7b", "llama3.1:8b", "qwen3:8b"],      # strict: drops unsupported sentences
    "seo":     ["llama3.2:3b", "qwen2.5:3b"],                  # titles, tags, chapters (JSON)
}
CHANNEL_NAME = "Money Story"          # watermark, change this
VOICE = "am_michael"                  # Kokoro voices: am_michael, am_adam, bm_george, af_heart ...
CTA_SHORT = "A new money story every day. Follow, so you never miss the next one."
CTA_LONG = "If this helped, subscribe, and I will see you in the next story."
TIMEZONE = "Asia/Dhaka"
FPS = 30
MIN_LONG_WORDS = 3200     # about 19 to 20 minutes of speech
SHORT_MAX_SECONDS = 175   # Shorts may be up to 3 minutes
