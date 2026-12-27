"""Stickman story maker.
  python maker.py                          -> builds the example story
  python maker.py --topic "الصدق"          -> Gemini writes a new story (needs GEMINI_API_KEY)
  python maker.py --story my.json          -> builds your own story
  add --silent to test without voice (no internet needed)
"""
import argparse, asyncio, json, math, os, re, subprocess, tempfile, time
from pathlib import Path

import imageio_ffmpeg, requests
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 24
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = os.getenv("VOICE", "ar-EG-SalmaNeural")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
BACKGROUNDS = {"park": ("#bfe8ff", "#8fd16a"), "home": ("#ffe9c7", "#c99a6b"),
               "school": ("#e3f0e8", "#b9b2a3"), "night": ("#1f2a52", "#2f4a3a")}
ACTIONS = ["stand", "walk", "wave", "jump", "sit"]
FONTS = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/tahomabd.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]



def font(size):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.BASIC)
    raise SystemExit("No Arabic font found: add a .ttf path to FONTS")


def shape(text):
    """Join and reorder Arabic letters ourselves: works on every Windows setup."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text))


def wrap(d, text, f, width):
    lines, cur = [], ""
    for word in text.split():
        t = f"{cur} {word}".strip()
        if cur and d.textlength(shape(t), font=f) > width:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur]


def write_story(topic):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY first (free key from Google AI Studio)")
    prompt = (f"اكتب قصة أطفال قصيرة أصلية بالعربية الفصحى البسيطة عن: {topic}. "
              "من 6 إلى 8 مشاهد، كل مشهد جملة واحدة قصيرة. أعد JSON فقط بالمفاتيح: "
              "title, hashtags (نص), scenes (قائمة، لكل عنصر: text, "
              f"background من {list(BACKGROUNDS)}, action من {ACTIONS}, mood: happy أو sad).")
    models = [MODEL, "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    r = None
    for attempt, model in enumerate(models * 2):
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key}, timeout=120,
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json"}})
        except requests.RequestException as e:
            print(f"{model}: {type(e).__name__}, trying next")
            continue
        if r.ok:
            break
        if r.status_code not in (404, 429, 500, 502, 503, 504):
            break
        print(f"{model}: error {r.status_code}, trying next")
        time.sleep(5 * (attempt + 1))
    if r is None or not r.ok:
        raise SystemExit(f"Gemini failed: {r.status_code if r is not None else 'no response'} "
                         f"{r.text[:500] if r is not None else ''}")
    story = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    Path("output").mkdir(exist_ok=True)
    Path("output/last_story.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
    return story


def stickman(d, x, y, t, action, mood, color):
    """(x, y) = hip position. All poses are drawn procedurally."""
    line = lambda *p: d.line(p, fill=color, width=18, joint="curve")
    s = math.sin(t * 7)
    if action == "jump":
        y -= abs(math.sin(t * 4)) * 130
    if action == "walk":
        x += ((t * 110) % 500) - 250
    neck = y - 190
    line((x, y), (x, neck))
    if action == "sit":
        line((x, y), (x + 110, y), (x + 110, y + 130))
        line((x, y), (x + 80, y + 20), (x + 70, y + 140))
    else:
        swing = 70 * s if action == "walk" else 0
        line((x, y), (x - 55 + swing, y + 180))
        line((x, y), (x + 55 - swing, y + 180))
    arm = neck + 40
    if action == "wave":
        line((x, arm), (x - 80, arm + 100))
        line((x, arm), (x + 85, arm + 20), (x + 120 + 30 * s, arm - 90))
    elif action == "jump":
        line((x, arm), (x - 100, arm - 90))
        line((x, arm), (x + 100, arm - 90))
    else:
        swing = 50 * s if action == "walk" else 6 * s
        line((x, arm), (x - 80 - swing, arm + 100))
        line((x, arm), (x + 80 + swing, arm + 100))
    hy = neck - 90
    d.ellipse((x - 90, hy - 90, x + 90, hy + 90), fill="white", outline=color, width=16)
    for ex in (-32, 32):
        d.ellipse((x + ex - 11, hy - 28, x + ex + 11, hy - 6), fill=color)
    if mood == "sad":
        d.arc((x - 40, hy + 25, x + 40, hy + 75), 200, 340, fill=color, width=10)
    else:
        d.arc((x - 45, hy - 5, x + 45, hy + 55), 20, 160, fill=color, width=10)


def frame(scene, t, title):
    name = scene.get("background", "park")
    sky, ground = BACKGROUNDS.get(name, BACKGROUNDS["park"])
    im = Image.new("RGB", (W, H), sky)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 1300, W, H), fill=ground)
    if name == "night":
        d.ellipse((780, 300, 920, 440), fill="#fff3b0")
    elif name == "park":
        d.ellipse((800, 280, 960, 440), fill="#ffd23f")
        d.rectangle((150, 1050, 200, 1300), fill="#8a5a33")
        d.ellipse((60, 860, 300, 1100), fill="#3f9d4f")
    else:
        d.rectangle((720, 560, 960, 800), fill="#9fd3f5", outline="#6b4f3a", width=14)
        d.line((840, 560, 840, 800), fill="#6b4f3a", width=10)
    color = "#ffffff" if name == "night" else "#222222"
    stickman(d, W // 2, 1150, t, scene.get("action", "stand"), scene.get("mood", "happy"), color)

    for text, size, top in ((title, 70, 110), (scene["text"], 62, 1450)):
        f = font(size)
        lines = wrap(d, text, f, W - 180)
        step = int(size * 1.5)
        d.rounded_rectangle((50, top - 25, W - 50, top + step * len(lines) + 15), 35, fill="#111111")
        for i, ln in enumerate(lines):
            d.text((W // 2, top + step * i), shape(ln), font=f, fill="white", anchor="ma")
    return im


async def speak(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="-5%").save(str(path))


def duration(path):
    out = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True, errors="ignore").stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def render(story, out, silent):
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for i, sc in enumerate(story["scenes"]):
            audio = Path(tmp) / f"a{i}.mp3"
            if silent:
                secs = 3.0
                ain = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono"]
            else:
                asyncio.run(speak(sc["text"], audio))
                secs = duration(audio) + 0.3
                ain = ["-i", str(audio)]
            n = math.ceil(secs * FPS)
            part = Path(tmp) / f"p{i}.mp4"
            p = subprocess.Popen(
                [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *ain,
                 "-af", "apad", "-t", f"{n / FPS:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(part)],
                stdin=subprocess.PIPE)
            for k in range(n):
                p.stdin.write(frame(sc, k / FPS, story["title"]).tobytes())
            p.stdin.close()
            if p.wait():
                raise SystemExit("ffmpeg failed")
            parts.append(part)
            print(f"scene {i + 1}/{len(story['scenes'])} done")
        lst = Path(tmp) / "list.txt"
        lst.write_text("".join(f"file '{x.as_posix()}'\n" for x in parts), encoding="utf-8")
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(lst), "-c", "copy", str(out)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic")
    ap.add_argument("--story", default=str(Path(__file__).with_name("story_example.json")))
    ap.add_argument("--silent", action="store_true")
    a = ap.parse_args()
    story = write_story(a.topic) if a.topic else json.loads(Path(a.story).read_text(encoding="utf-8-sig"))
    Path("output").mkdir(exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|]', "", story["title"]).strip() or "video"
    out = Path("output") / f"{name}.mp4"
    render(story, out, a.silent)
    out.with_suffix(".txt").write_text(f"{story['title']}\n{story.get('hashtags', '')}\n", encoding="utf-8")
    print("Ready:", out)


if __name__ == "__main__":
    main()
