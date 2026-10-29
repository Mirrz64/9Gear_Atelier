"""
Spike 02: which method reads floor plans most accurately?

Methods
  openai  an OpenAI vision model draws a box round each labelled room
  gemini  a Gemini model does the same (Gemini is trained to return boxes)
  cv      image processing finds walled spaces (no AI, no names)

Usage (from this folder, with the repo's .venv active):
  python plan_spike.py samples/plan1.jpg samples/plan2.jpg
  python plan_spike.py samples/*.jpg --methods openai gemini
  python plan_spike.py samples/plan1.jpg --openai-model gpt-4.1 --gemini-model gemini-2.5-pro

Writes outputs/<timestamp>/report.html with an overlay per plan and method.

Accuracy score (no answer key needed)
  If a room's box is right, its shape matches the size printed in the room, and every room implies
  the same pixels-per-metre. So for rooms with printed sizes we report:
    shape error  how far each box's proportions are from the printed proportions (median, %)
    scale spread how much the implied pixels-per-metre varies between rooms (lower is better, %)
  A method that scores well on both is placing rooms where they really are.
"""

import argparse
import base64
import html
import json
import os
import re
import statistics
import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
load_dotenv(HERE.parent.parent / "apps" / "api" / ".env")

PROMPT = """This image is an estate agent's floor plan, {w} x {h} pixels. It may show several floors side by side.
Find every room or space enclosed by walls: include hallways, landings, cupboards, porches, conservatories and garages.
For each one return:
- "name": the label printed in it (for example "Bedroom 1"), or a short name if it has none (for example "Cupboard")
- "floor": the title of the floor drawing it is in (for example "Ground Floor")
- "dims": the metric size printed in it exactly as written (for example "4.82m x 4.06m"), or null
- "box_2d": [ymin, xmin, ymax, xmax] of the room's inside, up to its walls, as whole numbers from 0 to 1000 relative to the whole image
Reply with JSON only, in this shape: {{"rooms": [{{"name": "...", "floor": "...", "dims": "...", "box_2d": [0, 0, 0, 0]}}]}}"""


# ---------- methods ----------

def run_openai(img: Image.Image, model: str) -> list[dict]:
    from openai import OpenAI

    buf = BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    resp = OpenAI().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": PROMPT.format(w=img.width, h=img.height)},
            {"type": "image_url", "image_url": {"url": url, "detail": "high"}},
        ]}],
        response_format={"type": "json_object"},
    )
    return json.loads(resp.choices[0].message.content or "{}").get("rooms", [])


def run_gemini(img: Image.Image, model: str) -> list[dict]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    resp = client.models.generate_content(
        model=model,
        contents=[img.convert("RGB"), PROMPT.format(w=img.width, h=img.height)],
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
    )
    data = json.loads(resp.text or "{}")
    return data.get("rooms", data if isinstance(data, list) else [])


def run_cv(img: Image.Image) -> list[dict]:
    sys.path.insert(0, str(HERE))
    from plan_vision import scan_plan

    scan = scan_plan(img)
    w, h = scan.image.size
    return [{"name": f"Space {r.n}", "floor": f"Drawing {r.drawing + 1}", "dims": None,
             "box_2d": [round(r.y / h * 1000), round(r.x / w * 1000),
                        round((r.y + r.h) / h * 1000), round((r.x + r.w) / w * 1000)]}
            for r in scan.regions]


# ---------- scoring ----------

DIMS = re.compile(r"(\d+(?:\.\d+)?)\s*m\b", re.I)


def to_pixels(room: dict, img: Image.Image) -> tuple[float, float, float, float] | None:
    box = room.get("box_2d")
    if not isinstance(box, list) or len(box) != 4:
        return None
    y0, x0, y1, x1 = (float(v) for v in box)
    if y1 <= y0 or x1 <= x0:
        return None
    return x0 / 1000 * img.width, y0 / 1000 * img.height, x1 / 1000 * img.width, y1 / 1000 * img.height


def score(rooms: list[dict], img: Image.Image) -> dict:
    shape_errors, scales = [], []
    for room in rooms:
        found = DIMS.findall(str(room.get("dims") or ""))
        px = to_pixels(room, img)
        if len(found) < 2 or not px:
            continue
        a, b = sorted(float(v) for v in found[:2])
        w, h = px[2] - px[0], px[3] - px[1]
        short, long_ = sorted((w, h))
        if a <= 0 or short <= 0:
            continue
        shape_errors.append(abs((long_ / short) / (b / a) - 1) * 100)
        scales += [long_ / b, short / a]
    result = {"rooms": len(rooms), "measured": len(shape_errors)}
    if shape_errors:
        result["shape_error"] = round(statistics.median(shape_errors), 1)
    if len(scales) >= 4:
        result["scale_spread"] = round(statistics.pstdev(scales) / statistics.mean(scales) * 100, 1)
    return result


# ---------- report ----------

COLOURS = [(220, 30, 60), (30, 110, 220), (20, 150, 80), (200, 120, 0), (130, 50, 180), (0, 140, 150)]


def font(size: int):
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def overlay(img: Image.Image, rooms: list[dict]) -> Image.Image:
    out = img.convert("RGB").copy()
    draw = ImageDraw.Draw(out)
    f = font(max(12, img.width // 70))
    for i, room in enumerate(rooms):
        px = to_pixels(room, img)
        if not px:
            continue
        c = COLOURS[i % len(COLOURS)]
        draw.rectangle(px, outline=c, width=max(2, img.width // 400))
        label = str(room.get("name") or "?")
        draw.rectangle((px[0], px[1], px[0] + f.getlength(label) + 8, px[1] + f.size + 6), fill=c)
        draw.text((px[0] + 4, px[1] + 3), label, font=f, fill=(255, 255, 255))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Compare floor plan reading methods.")
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--methods", nargs="+", default=["openai", "gemini", "cv"], choices=["openai", "gemini", "cv"])
    ap.add_argument("--openai-model", default=os.getenv("OPENAI_VISION_MODEL", "gpt-4.1"))
    ap.add_argument("--gemini-model", default=os.getenv("GEMINI_PLAN_MODEL", "gemini-2.5-flash"))
    args = ap.parse_args()

    run_dir = HERE / "outputs" / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    sections = []
    for path in args.images:
        img = Image.open(path)
        cards = []
        for method in args.methods:
            label = {"openai": f"OpenAI ({args.openai_model})", "gemini": f"Gemini ({args.gemini_model})", "cv": "Image processing"}[method]
            print(f"-> {path.name} / {label} ...", end=" ", flush=True)
            try:
                rooms = (run_openai(img, args.openai_model) if method == "openai"
                         else run_gemini(img, args.gemini_model) if method == "gemini" else run_cv(img))
                s = score(rooms, img)
                name = f"{path.stem}__{method}.png"
                overlay(img, rooms).save(run_dir / name)
                (run_dir / f"{path.stem}__{method}.json").write_text(json.dumps(rooms, indent=2), encoding="utf-8")
                print(f"{s['rooms']} rooms, shape error {s.get('shape_error', '-')}%, scale spread {s.get('scale_spread', '-')}%")
                cards.append(f'<figure><img src="{name}"><figcaption><b>{html.escape(label)}</b><br>'
                             f'{s["rooms"]} rooms found, {s["measured"]} with printed sizes<br>'
                             f'Shape error: {s.get("shape_error", "-")}% &nbsp; Scale spread: {s.get("scale_spread", "-")}%'
                             f'</figcaption></figure>')
            except Exception as exc:
                print(f"FAILED ({type(exc).__name__}: {exc})")
                cards.append(f'<figure><div class="err">{html.escape(label)} failed:<br>{html.escape(str(exc)[:300])}</div></figure>')
        sections.append(f"<h2>{html.escape(path.name)}</h2><div class='grid'>{''.join(cards)}</div>")

    (run_dir / "report.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>Spike 02: plan reading</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;background:#f6f5f2;color:#222}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(480px,1fr));gap:16px}}
figure{{margin:0;background:#fff;padding:8px;border-radius:8px}}img{{width:100%}}
figcaption{{font-size:14px;padding-top:6px}}.err{{padding:40px;background:#fde8e8;color:#a00}}</style>
<h1>Spike 02: floor plan reading</h1>
<p>Lower is better for both scores. Shape error compares each box's proportions with the size printed in the room.
Scale spread shows how much the pixels-per-metre differs between rooms; when boxes are right, every room agrees.
Then look at the pictures: are the boxes on the right rooms, and do neighbouring rooms line up?</p>
{''.join(sections)}""", encoding="utf-8")
    print(f"\nOpen {run_dir / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
