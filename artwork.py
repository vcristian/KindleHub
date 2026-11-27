import requests
import random
import json
import io
import shutil
from datetime import date
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageStat

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "artwork"
OUTPUT = ROOT / "dashboards" / "daily_art.png"
HISTORY = CACHE / "cleveland_history.json"

CACHE.mkdir(exist_ok=True)
OUTPUT.parent.mkdir(exist_ok=True)

WIDTH, HEIGHT = 1072, 1448
TODAY = date.today().isoformat()
DAILY = CACHE / f"cleveland_{TODAY}.png"

API = "https://openaccess-api.clevelandart.org/api/artworks/"

session = requests.Session()
session.headers.update({
    "User-Agent": "KindleHub/2.0"
})

if DAILY.exists():
    shutil.copyfile(DAILY, OUTPUT)
    print("Using today's cached artwork.")
    raise SystemExit(0)

history = (
    json.loads(HISTORY.read_text())
    if HISTORY.exists() else []
)

def search(params):
    response = session.get(API, params=params, timeout=30)
    response.raise_for_status()
    return response.json()

def get_artwork():
    params = {
        "has_image": 1,
        "cc0": 1,
        "type": random.choice([
            "Print", "Drawing", "Painting"
        ]),
        "limit": 20
    }

    result = search(params)
    total = result["info"]["total"]

    print(f"Collection size: {total}")

    params["skip"] = random.randint(0, max(0, total - 20))
    result = search(params)

    candidates = [
        a for a in result["data"]
        if a["id"] not in history
        and (a.get("images") or {}).get("web")
    ]

    random.shuffle(candidates)
    best = None
    best_score = -1

    for art in candidates[:8]:
        try:
            url = art["images"]["web"]["url"]

            response = session.get(url, timeout=30)
            response.raise_for_status()

            img = Image.open(
                io.BytesIO(response.content)
            ).convert("RGB")

            img.thumbnail((1600, 1600))

            # Measure portrait orientation and saturation.
            portrait = img.height > img.width

            saturation = img.convert("HSV").getchannel("S")
            mean_saturation = ImageStat.Stat(saturation).mean[0]

            score = (
                (3 if portrait else 0)
                + 3 * (1 - mean_saturation / 255)
            )

            print(f"Candidate: {art['title']}")

            if score > best_score:
                best = (art, img)
                best_score = score

        except Exception as error:
            print(f"Skipping artwork: {error}")

    if best is None:
        raise RuntimeError("No suitable artwork downloaded.")

    return best

def render(art, original):
    gray = ImageOps.grayscale(original)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray.thumbnail((1012, 1170), Image.Resampling.LANCZOS)

    canvas = Image.new("L", (WIDTH, HEIGHT), 255)

    x = (WIDTH - gray.width) // 2
    y = 80 + (1170 - gray.height) // 2
    canvas.paste(gray, (x, y))

    draw = ImageDraw.Draw(canvas)

    header = ImageFont.truetype("DejaVuSans.ttf", 24)
    title_font = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
    info_font = ImageFont.truetype("DejaVuSans.ttf", 25)

    title = art.get("title") or "Untitled"
    creators = art.get("creators") or []

    artist = (
        creators[0].get("description", "Unknown artist")
        if creators else "Unknown artist"
    )

    year = art.get("creation_date") or "Unknown date"

    def centered_fit(text, y, font):
        text = " ".join(str(text).split())
        shortened = text

        while draw.textlength(shortened, font=font) > 1012:
            text = text[:-1]
            shortened = text.rstrip() + "…"

        draw.text(
            (WIDTH // 2, y),
            shortened,
            font=font,
            fill=0,
            anchor="mm"
        )

    centered_fit("ARTWORK OF THE DAY", 40, header)

    draw.line((50, 1270, 1022, 1270), fill=0, width=2)

    centered_fit(title, 1310, title_font)
    centered_fit(f"{artist} | {year}", 1360, info_font)
    centered_fit("Cleveland Museum of Art", 1410, header)

    canvas.save(DAILY)
    canvas.save(OUTPUT)

    history.append(art["id"])
    HISTORY.write_text(json.dumps(history, indent=2))

    print("\nArtwork generated successfully!")
    print(f"Title: {title}")
    print(f"Artist: {artist}")
    print(f"Date: {year}")
    print(f"Source: {art.get('url', '')}")
    print(f"Saved to: {OUTPUT}")

for attempt in range(3):
    try:
        print(f"Attempt {attempt + 1}/3")
        art, img = get_artwork()
        render(art, img)
        break

    except Exception as error:
        print(f"Attempt failed: {error}")

else:
    cached = sorted(CACHE.glob("cleveland_*.png"))

    if cached:
        shutil.copyfile(cached[-1], OUTPUT)
        print("Using last available cached artwork.")
    else:
        raise SystemExit("No cached artwork available.")
