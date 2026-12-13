import random, re, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from config import CHANNEL_NAME, FPS

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SKIN = ["#c98e62", "#a96f48", "#e0ac82", "#8d5a3b", "#f0c8a0"]
HAIR = ["#1f1a17", "#3a281d", "#6b4a2f", "#c9c5be", "#8a3b1e"]
CARD, GOLD, INK = (24, 52, 42, 235), "#ffd76a", "#2b2422"
SCENES = {"bank": "bank fed rate loan deposit credit central",
          "chart": "stock share market index investor price rose fell percent",
          "city": "company economy global trade industry government country",
          "phone": "app online user crypto bitcoin tech message digital",
          "paper": "report filing court lawsuit sec document earnings regulator",
          "home": "family household consumer mortgage saving worker salary rent"}
# role: (keywords, shirt, tie, accessory). Generic illustrative figures, never real people.
ROLES = {"REGULATOR": ("regulator regulators sec ftc court judge prosecutors investigators probe "
                       "antitrust commission fined lawsuit", "#5a6470", False, "badge"),
         "CEO": ("ceo chief executive founder chairman executives boss", "#1f2a44", True, None),
         "INVESTOR": ("investor investors shareholders shareholder fund", "#2f5d50", False, "glasses"),
         "TRADER": ("trader traders bankers brokers", "#7b2e3a", True, "headset"),
         "CUSTOMER": ("customer customers consumers consumer shoppers households workers "
                      "employees borrowers savers depositors", "#8fb5cc", False, None),
         "ECONOMIST": ("economist economists analysts analyst fed central", "#d9e8e0", True, "glasses")}
PLURAL = set("customers consumers shoppers households workers employees borrowers savers investors "
             "shareholders traders bankers regulators analysts economists executives depositors".split())
STOPW = set("a an the of in to for and was were is are by at on with from that this it its had has "
            "have their his her been".split())
NUM = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?(?:\s(?:million|billion|trillion|thousand))?"
                 r"|\d[\d,]*(?:\.\d+)?\s?(?:%|percent)|\b(?:19|20)\d\d\b")
TIME = re.compile(r"\b(?:(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|few|several) "
                  r"(?:minutes?|hours?|days?|weeks?|months?|years?) (?:later|earlier|ago)"
                  r"|the (?:next|following) (?:day|morning|week|month|year)|(?:in|by|since) (?:19|20)\d\d)",
                  re.I)

def font(size):
    return ImageFont.truetype(BOLD, int(size))

def scene_kind(text, i):
    w = set(re.findall(r"[a-z]+", text.lower()))
    score = {k: len(w & set(v.split())) for k, v in SCENES.items()}
    best = max(score, key=score.get)
    return best if score[best] else ["office", "city", "home", "bank"][i % 4]

def roles_in(text):
    w = set(re.findall(r"[a-z]+", text.lower()))
    found = [(len(w & set(v[0].split())), k) for k, v in ROLES.items()]
    return [k for n, k in sorted(found, reverse=True) if n][:2]

def crowd(text):
    return bool(set(re.findall(r"[a-z]+", text.lower())) & PLURAL)

def background(kind, w, h):
    walls = {"office": "#d8d6cc", "bank": "#e8dcc0", "city": "#a9c8dc",
             "home": "#cfdccb", "chart": "#1d2b3a", "phone": "#14172b", "paper": "#5b6670"}
    im = Image.new("RGB", (w, h), walls[kind])
    d = ImageDraw.Draw(im)
    u = min(w, h) / 100
    r = random.Random(random.random())
    def box(x, y, bw, bh, c, rad=1):
        d.rounded_rectangle([x, y, x + bw, y + bh], rad * u, fill=c)
    if kind == "city":
        x = 0
        while x < w:
            bw, bh = r.randint(10, 22) * u, r.uniform(.25, .65) * h
            box(x, h - bh, bw, bh, r.choice(["#6c879c", "#59748a", "#8399aa"]))
            for yy in np.arange(h - bh + 3 * u, h, 7 * u):
                for xx in np.arange(x + 2 * u, x + bw - 3 * u, 5 * u):
                    box(xx, yy, 2.5 * u, 3.5 * u, "#e9e3b8", .3)
            x += bw + 2 * u
    elif kind == "chart":
        for yy in range(0, h, int(10 * u)):
            d.line([0, yy, w, yy], fill="#2c3e50", width=max(1, int(u / 3)))
        y = h * .45
        for x in np.arange(3 * u, w, 7 * u):
            move = r.uniform(-9, 9) * u
            c = "#35c48a" if move < 0 else "#e8606a"
            d.line([x + 2 * u, y - 3 * u, x + 2 * u, y + move + 3 * u], fill=c, width=int(u / 2) + 1)
            box(x, min(y, y + move), 4 * u, abs(move) + u, c, .3)
            y = min(h * .65, max(h * .15, y + move))
    elif kind == "paper":
        box(w * .12, h * .08, w * .76, h * .8, "#f6f3ea", 2)
        for n, yy in enumerate(np.arange(h * .16, h * .82, 6 * u)):
            box(w * .18, yy, w * r.uniform(.4, .64), 2 * u, "#c0392b" if n == 3 else "#b9b6ad")
    elif kind == "phone":
        box(w * .5 - 36 * u, h * .05, 72 * u, h * .9, "#eef0e8", 7)
        box(w * .5 - 36 * u, h * .05, 72 * u, 12 * u, "#24523f", 5)
        for n, yy in enumerate(np.arange(h * .22, h * .8, 17 * u)):
            x = w * .5 - 31 * u + (14 * u if n % 2 else 0)
            box(x, yy, 48 * u, 12 * u, "#cdeac6" if n % 2 else "#ffffff", 3)
            for k in range(2):
                box(x + 3 * u, yy + (3 + 4 * k) * u, r.uniform(20, 40) * u, 1.6 * u, "#9aa39a")
    else:
        box(0, h * .74, w, h, "#9b8a74", 0)
        box(w * .06, h * .16, w * .3, h * .2, "#8a5a36")
        for k in range(6):
            box(w * (.08 + .045 * k), h * r.uniform(.19, .24), w * .035, h * .08,
                r.choice(["#fdf6e3", "#f4e1a1", "#dcebf5"]), .3)
        box(w * .62, h * .12, w * .3, h * .28, "#8cb8d6")
        d.line([w * .77, h * .12, w * .77, h * .4], fill="#f5f0e6", width=int(u))
        if kind == "bank":
            box(w * .38, h * .06, w * .24, h * .07, "#24523f")
            d.text((w * .5, h * .095), "BANK", font=font(4 * u), fill="white", anchor="mm")
        for k in range(5):
            d.ellipse([w * .02 + k * 2 * u, h * .6 - (k % 3) * 5 * u,
                       w * .02 + (k * 2 + 7) * u, h * .74], fill="#4f8a5b")
    return im.filter(ImageFilter.GaussianBlur(u * .35))

def make_look(seed, role=None):
    r = random.Random(seed)
    female = r.random() < .4
    shirt, tie, acc = ("#23324d", True, None)
    if role:
        shirt, tie, acc = ROLES[role][1:]
    elif r.random() < .5:
        shirt, tie = r.choice(["#7b2e3a", "#2f5d50", "#8fb5cc"]), False
    return {"skin": r.choice(SKIN), "hair": r.choice(HAIR), "shirt": shirt, "female": female,
            "tie": tie and not female, "acc": acc or (r.choice(["glasses", None, None])),
            "beard": (not female) and r.random() < .3}

def person(d, cx, base, u, L, mouth, blink):
    def P(x, y):
        return (cx + x * u, base + y * u)
    def box(x1, y1, x2, y2, c, r=2):
        d.rounded_rectangle([P(x1, y1), P(x2, y2)], r * u, fill=c)
    def oval(x1, y1, x2, y2, c):
        d.ellipse([P(x1, y1), P(x2, y2)], fill=c)
    skin, hair = L["skin"], L["hair"]
    if L["female"]:
        box(-18, -86, 18, -34, hair, 9)
    box(-17, -52, 17, 20, L["shirt"], 11)
    box(-23, -48, -15, -8, L["shirt"], 4)
    box(15, -48, 23, -8, L["shirt"], 4)
    oval(-23, -12, -15, -3, skin)
    oval(15, -12, 23, -3, skin)
    box(-5, -61, 5, -48, skin)
    d.polygon([P(-7, -52), P(0, -40), P(7, -52)], fill="#f4f1ea" if L["tie"] else skin)
    if L["tie"]:
        d.polygon([P(-2, -48), P(2, -48), P(3, -28), P(0, -23), P(-3, -28)], fill="#a8323c")
    if L["acc"] == "badge":
        d.line([P(-6, -50), P(4, -30)], fill="#2d6a4f", width=int(u * .8))
        box(1, -32, 9, -23, "#f4f1ea", 1)
    oval(-15, -91, 15, -66, hair)
    oval(-16.5, -76, -11, -67, skin)
    oval(11, -76, 16.5, -67, skin)
    oval(-13.5, -88, 13.5, -56, skin)
    d.chord([P(-14, -91), P(14, -68)], 180, 360, fill=hair)
    if L["beard"]:
        d.chord([P(-13, -80), P(13, -56)], 20, 160, fill=hair)
    for s in (-1, 1):
        x = s * 5.5
        d.line([P(x - 3, -78.5), P(x + 3, -79)], fill=hair, width=int(u * 1.2))
        if blink:
            d.line([P(x - 2.5, -74), P(x + 2.5, -74)], fill=INK, width=int(u))
        else:
            oval(x - 3, -76.5, x + 3, -72, "white")
            oval(x - 1.3, -75.5, x + 1.3, -72.8, INK)
        if L["acc"] == "glasses":
            d.rounded_rectangle([P(x - 4.5, -78), P(x + 4.5, -70.5)], 2 * u,
                                outline=INK, width=int(u * .7))
    if L["acc"] == "headset":
        d.arc([P(-16, -94), P(16, -60)], 180, 360, fill="#222", width=int(u * 1.2))
        oval(-18, -78, -13, -68, "#222")
        d.line([P(-15, -70), P(-9, -62)], fill="#222", width=int(u * .8))
    d.line([P(0, -73), P(-1.5, -68), P(1, -67.5)], fill="#7a4a30", width=int(u * .8))
    if mouth:
        oval(-4, -64.5, 4, -59.5, "#4a1f1f")
    else:
        d.arc([P(-5, -68), P(5, -61)], 35, 145, fill="#4a1f1f", width=int(u))

def make_scene(i, text, W, H):
    """Three versions of one scene: mouth closed, mouth open, blinking."""
    kind = scene_kind(text, i)
    w, h = int(W * 1.12), int(H * 1.12)
    bg = background(kind, w, h)
    roles = roles_in(text)
    if crowd(text) and len(roles) <= 1:
        cast = [make_look(i * 7 + n, roles[0] if roles else None) for n in range(3)]
    else:
        cast = [make_look(i * 7 + n, role) for n, role in enumerate(roles or [None])]
    show = kind not in ("paper", "phone") or bool(roles) or len(cast) == 3
    portrait = H > W
    if len(cast) == 3:
        xs, k = [.24, .5, .76], .62
    elif len(cast) == 2:
        xs, k = ([.3, .7] if portrait else [.34, .66]), .8
    else:
        xs, k = [.5 if portrait else (.3 if i % 2 else .7)], 1
    out = []
    for mouth, blink in ((0, 0), (1, 0), (0, 1)):
        big = bg.resize((w * 2, h * 2))
        if show:
            d = ImageDraw.Draw(big)
            for n, look in enumerate(cast):
                person(d, w * 2 * xs[n], h * 2 * .9, min(w, h) * 2 / 130 * k, look,
                       mouth if n == 0 else 0, blink)
        out.append(big.resize((w, h), Image.LANCZOS))
    return out, roles[:1]

def card(text, size, maxw, color="white", hot=GOLD):
    f = font(size)
    lines, line = [], []
    for word in text.split():
        if line and f.getlength(" ".join(line + [word])) > maxw:
            lines.append(line)
            line = []
        line.append(word)
    lines.append(line)
    widths = [f.getlength(" ".join(l)) for l in lines]
    W, lh = int(max(widths) + size * 1.4), int(size * 1.4)
    im = Image.new("RGBA", (W, lh * len(lines) + int(size * .6)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, W - 1, im.height - 1], size * .4, fill=CARD)
    for n, l in enumerate(lines):
        x = (W - widths[n]) / 2
        key = max(l, key=lambda s: (any(c.isdigit() for c in s), len(s)), default="")
        for word in l:
            d.text((x, size * .35 + n * lh), word, font=f, fill=hot if word == key else color)
            x += f.getlength(word + " ")
    return im

def fact_card(text, s):
    """Small caption above a big gold value, like the number boxes in the reference videos."""
    m = NUM.search(text)
    if not m:
        return None
    near = lambda part: [w for w in re.findall(r"[A-Za-z']+", part) if w.lower() not in STOPW]
    label = " ".join(near(text[:m.start()])[-3:]) or " ".join(near(text[m.end():])[:2])
    value = card(m.group().strip(), s * .085, s * .9, GOLD, GOLD)
    if not label:
        return value
    top = card(label, s * .036, s * .8)
    im = Image.new("RGBA", (max(top.width, value.width), top.height + value.height - 6))
    im.paste(top, ((im.width - top.width) // 2, 0), top)
    im.paste(value, ((im.width - value.width) // 2, top.height - 6), value)
    return im

def make_music(seconds, path):
    """Soft generated ambient pad, a seamless 32 s loop. No copyright issues."""
    rate, loop = 22050, 32
    t = np.arange(rate * loop) / rate
    chords = [[220, 261.63, 329.63], [174.61, 220, 261.63], [261.63, 329.63, 392],
              [196, 246.94, 293.66]]
    sig = np.zeros_like(t)
    for n, chord in enumerate(chords):
        dist = np.abs((t - (n * 8 + 4) + 16) % 32 - 16)
        weight = np.where(dist < 8, np.cos(np.pi * dist / 16) ** 2, 0)
        for f in chord:
            f = round(f * 32) / 32
            sig += weight * (np.sin(2 * np.pi * f * t) + .4 * np.sin(2 * np.pi * 2 * f * t + 1)) / 6
    pcm = (sig / np.abs(sig).max() * 9000).astype(np.int16).tobytes()
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        for _ in range(int(seconds // loop) + 1):
            w.writeframes(pcm)

def stamp(t):
    return f"{int(t // 3600):02}:{int(t % 3600 // 60):02}:{int(t % 60):02},{int(t % 1 * 1000):03}"

def render(lines, wavs, hook, size, out):
    """Returns the start time in seconds of every spoken line."""
    W, H = size
    s = min(W, H)
    vignette = Image.new("L", (W // 8, H // 8), 90)
    ImageDraw.Draw(vignette).ellipse([-W // 40, -H // 40, W // 8 + W // 40, H // 8 + H // 40], fill=0)
    vignette = vignette.filter(ImageFilter.GaussianBlur(12)).resize(size)
    black = Image.new("RGB", size)
    clips, starts, now = [], [], 0.0
    with wave.open("voice.wav", "wb") as full:
        for n, (text, path) in enumerate(zip(lines, wavs)):
            with wave.open(path) as wf:
                if n == 0:
                    full.setparams(wf.getparams())
                rate = wf.getframerate()
                data = wf.readframes(wf.getnframes())
            data += b"\0\0" * int(rate * (.38 if text.rstrip().endswith("?") else .18))
            full.writeframes(data)
            clips.append((np.frombuffer(data, np.int16), rate))
            starts.append(now)
            now += len(data) / 2 / rate
    make_music(now + 2, "music.wav")
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", "voice.wav", "-i", "music.wav", "-filter_complex",
         "[2:a]volume=0.14,aresample=48000[m];[1:a]aresample=48000[v];"
         "[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", out],
        stdin=subprocess.PIPE)
    srt, cue, elapsed, done = [], 0, 0.0, 0
    for i, (text, (audio, rate)) in enumerate(zip(lines, clips)):
        t0 = elapsed
        elapsed += len(audio) / rate
        count = round(elapsed * FPS) - done
        done += count
        views, role = make_scene(i, text, W, H)
        words = text.split()
        step = 3 if H > W else 5
        chunks = [" ".join(words[k:k + step]) for k in range(0, len(words), step)]
        ends = np.cumsum([len(c) for c in chunks]) / sum(len(c) for c in chunks)
        for k, c in enumerate(chunks):
            a = t0 + (ends[k - 1] if k else 0) * (elapsed - t0)
            b = t0 + ends[k] * (elapsed - t0)
            cue += 1
            srt.append(f"{cue}\n{stamp(a)} --> {stamp(b)}\n{c}\n")
        subs = [card(c, s * .055, W * .8) for c in chunks]
        tag = card(role[0], s * .04, W * .4) if role else None
        big = fact_card(text, s)
        when = TIME.search(text)
        when_card = card(when.group().capitalize(), s * .045, W * .6) if when and i else None
        ask_card = card(text, s * .05, W * .84) if (text.endswith("?") and i >= len(lines) - 4) else None
        for f in range(count):
            p = f / max(1, count - 1)
            a = audio[int(f * rate / FPS):int((f + 1) * rate / FPS)]
            loud = len(a) and np.abs(a.astype(np.int32)).mean() > 900
            view = views[2 if i % 5 == 0 and f % 90 < 4 else 1 if loud and f % 6 < 3 else 0]
            z = p if i % 2 else 1 - p
            cw, ch = view.width * (1 - .09 * z), view.height * (1 - .09 * z)
            x, y = (view.width - cw) / 2, (view.height - ch) * .6
            frame = view.resize(size, Image.BILINEAR, box=(x, y, x + cw, y + ch))
            frame.paste(black, (0, 0), vignette)
            if when_card and f < 12:
                frame = Image.blend(frame, black, 1 - f / 12)
            k = min(int(np.searchsorted(ends, f / count, "right")), len(subs) - 1)
            frame.paste(subs[k], ((W - subs[k].width) // 2, int(H * .7)), subs[k])
            if tag:
                frame.paste(tag, (int(W * .04), int(H * .62)), tag)
            if i == 0:
                top = card(hook.upper(), s * .06, W * .84)
                frame.paste(top, ((W - top.width) // 2, int(H * .08)), top)
            elif ask_card:
                frame.paste(ask_card, ((W - ask_card.width) // 2, int(H * .08)), ask_card)
            elif when_card:
                frame.paste(when_card, ((W - when_card.width) // 2, int(H * .08)), when_card)
            if big and p > .25:
                frame.paste(big, ((W - big.width) // 2, int(H * .8)), big)
            ImageDraw.Draw(frame).text((s * .04, s * .04), CHANNEL_NAME, font=font(s * .028),
                                       fill="white", stroke_width=2, stroke_fill="black")
            ff.stdin.write(frame.tobytes())
        if i % 25 == 0:
            print(f"rendered {i + 1}/{len(lines)}")
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    open("output/captions.srt", "w", encoding="utf-8").write("\n".join(srt))
    return starts

def thumbnail(hook, text, path):
    W, H = 1280, 720
    bg = background(scene_kind(text, 1), W * 2, H * 2)
    d = ImageDraw.Draw(bg)
    roles = roles_in(text)
    person(d, W * 2 * .8, H * 2 * .97, H * 2 / 122, make_look(7, roles[0] if roles else None), 1, 0)
    im = bg.resize((W, H), Image.LANCZOS).convert("RGBA")
    shade = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shade)
    for x in range(W // 2 + 200):
        sd.line([x, 0, x, H], fill=(0, 0, 0, int(190 * (1 - x / (W // 2 + 200)))))
    im = Image.alpha_composite(im, shade)
    d = ImageDraw.Draw(im)
    words = hook.upper().split()
    lines = [" ".join(words[k:k + 2]) for k in range(0, len(words), 2)][:3]
    size = 150
    while size > 60 and max(font(size).getlength(l) for l in lines) > 690:
        size -= 5
    for n, l in enumerate(lines):
        d.text((50, 70 + n * size * 1.15), l, font=font(size),
               fill=GOLD if n == len(lines) - 1 else "white", stroke_width=9, stroke_fill="black")
    d.rectangle([0, 0, W - 1, H - 1], outline="#ffd76a", width=10)
    im.convert("RGB").save(path, quality=92)
