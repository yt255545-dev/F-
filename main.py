import datetime as dt
import json, os, re, subprocess, time, wave
from zoneinfo import ZoneInfo
import numpy as np, requests
from config import SHORT_MAX_SECONDS, TIMEZONE, VOICE
import story as S
from render import render, thumbnail

KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"

def spoken(t):
    t = re.sub(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(million|billion|trillion|thousand)?",
               lambda m: f"{m[1]} {m[2] or ''} dollars".replace("  ", " "), t)
    return t.replace("%", " percent").replace("&", " and ").replace("U.S.", "US")

def fetch(name):
    path = "models/" + name
    if not os.path.exists(path):
        os.makedirs("models", exist_ok=True)
        with requests.get(KOKORO + name, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    return path

def speak(lines, fmt):
    """Local text-to-speech (Kokoro). No API, no account, no expiry."""
    from kokoro_onnx import Kokoro
    tts = Kokoro(fetch("kokoro-v1.0.int8.onnx"), fetch("voices-v1.0.bin"))
    os.makedirs("audio", exist_ok=True)
    paths, total = [], 0.0
    for n, line in enumerate(lines):
        samples, rate = tts.create(spoken(line), voice=VOICE,
                                   speed=1.05 if fmt == "short" else 1.0, lang="en-us")
        pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
        p = f"audio/{n:04}.wav"
        with wave.open(p, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes(pcm.tobytes())
        paths.append(p)
        total += len(pcm) / rate + .2
    if fmt == "short" and total > SHORT_MAX_SECONDS:
        speed = min(1.25, total / (SHORT_MAX_SECONDS - 3))
        for n, p in enumerate(paths):
            q = f"audio/f{n:04}.wav"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", p, "-af",
                            f"atempo={speed:.3f}", q], check=True)
            paths[n] = q
    return paths

def publish_time(fmt):
    """None means public right now. Otherwise the video is scheduled for 12 AM / 12 PM."""
    if os.getenv("PUBLISH_NOW") == "true":
        return None
    now = dt.datetime.now(ZoneInfo(TIMEZONE))
    target = now.replace(hour=0 if fmt == "long" else 12, minute=0, second=0, microsecond=0)
    if target <= now:
        target += dt.timedelta(days=1)
    gap = target - now
    if dt.timedelta(minutes=20) < gap < dt.timedelta(hours=12):
        return target.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None

def clock(t):
    return f"{int(t // 60):02}:{int(t % 60):02}"

def build_description(meta, story, fmt, starts):
    parts = [meta["description"]]
    if fmt == "long" and len(starts) == 8:
        parts.append("Chapters:\n" + "\n".join(
            f"{clock(t)} {c}" for t, c in zip(starts, meta["chapters"])))
    parts.append("Sources used for this video:\n" + "\n".join(story["links"][:6] + story["wiki"]))
    parts.append("Made with AI tools from public reporting. Illustrations are generic characters, "
                 "not real people. For education only, not financial advice.")
    parts.append(" ".join(meta["hashtags"]))
    return "\n\n".join(parts)[:4900]

def stop(msg):
    """Make a failure visible: red run, red annotation, and a summary on the run page."""
    print("::error::" + msg)
    os.makedirs("output", exist_ok=True)
    open("output/debug.txt", "w", encoding="utf-8").write(msg + "\n\n" + "\n\n".join(S.LOG))
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        open(summary, "a", encoding="utf-8").write("### Nothing was uploaded\n" + msg + "\n")
    raise SystemExit(1)

def main():
    import yt as Y
    fmt = os.getenv("VIDEO_FORMAT") or "short"
    want_upload = os.getenv("UPLOAD") != "false"
    history = json.load(open("history.json")) if os.path.exists("history.json") else []
    yt = Y.service()
    if want_upload and not yt:
        stop("YT_CLIENT_ID, YT_CLIENT_SECRET or YT_REFRESH_TOKEN is missing in Settings > Secrets > Actions.")
    titles, links = Y.recent(yt)
    used = S.Used(history, titles, links)
    items = S.fetch_items()
    print(f"feeds gave {len(items)} recent items; channel has {len(titles)} uploads checked")
    if not items:
        stop("No RSS items could be downloaded. Check the feed links or the network.")
    story = S.pick(items, used, fmt)
    if not story:
        stop("No fresh story had 2 or more independent sources with enough text, "
             "or every candidate was already published.")
    made = S.write_script(story, fmt)
    if not made:
        stop("A story was found but the fact sheet or script was too thin or unsupported "
             "by the sources, so no video was made.")
    script, chapter_idx = made
    meta = S.seo(story, script, fmt)
    print("Topic Fingerprint:", meta["fingerprint"])
    os.makedirs("output", exist_ok=True)
    size = (1280, 720) if fmt == "long" else (720, 1280)
    starts = render(script, speak(script, fmt), meta["hook"], size, "output/video.mp4")
    meta["description"] = build_description(meta, story, fmt, [starts[i] for i in chapter_idx])
    with open("output/script.txt", "w", encoding="utf-8") as f:
        f.write(f"Topic Fingerprint: {meta['fingerprint']}\n{meta['title']}\n\n"
                f"{meta['description']}\n\n{', '.join(meta['tags'])}\n\n" + "\n".join(script))
    thumbnail(meta["hook"], story["title"], "thumb.jpg")
    if not want_upload:
        print("UPLOAD is false: video saved in the run's Artifacts only.")
        return
    if used.seen_links(story["links"]):
        stop("Duplicate detected before upload.")
    when = publish_time(fmt)
    vid = Y.upload(yt, "output/video.mp4", meta, when)
    print("::notice::uploaded https://youtu.be/" + vid + (f" (scheduled for {when})" if when else " (public now)"))
    history.append({"fp": meta["fingerprint"], "links": story["links"], "title": meta["title"],
                    "id": vid, "ts": int(time.time())})
    json.dump(history[-500:], open("history.json", "w"), indent=1)
    Y.extras(yt, vid, fmt)

if __name__ == "__main__":
    main()
