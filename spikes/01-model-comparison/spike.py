"""
Spike 01: compare image-editing models on real room and venue photos.

Question this spike answers: which model best keeps the real space (walls, windows,
layout) while applying a style convincingly enough to show a client?

Usage (Git Bash, from this folder):
  python spike.py --image samples/living_room.jpg --mode interior --style traditional_british --room "living room"
  python spike.py --image samples/hall.jpg --mode event --style owambe_vibrant --models gemini openai
  python spike.py --image samples/living_room.jpg --mode interior --all-styles
  python spike.py --list-styles

Each run writes to outputs/<timestamp>/ with every generated image, results.json
and compare.html (open it in a browser to compare side by side).

Every generation costs money: --all-styles with 3 models is styles x 3 API calls.
"""

import argparse
import base64
import html
import json
import os
import sys
import tempfile
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path

import yaml
from dotenv import load_dotenv
from PIL import Image, ImageOps

HERE = Path(__file__).parent
OUTPUT_ROOT = HERE / "outputs"
MAX_SIDE = 1536  # downscale large phone photos before upload

load_dotenv(HERE / ".env")


# ---------- prompts ----------

def load_config() -> dict:
    with open(HERE / "styles.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_prompt(config: dict, mode: str, style_key: str, room_type: str) -> str:
    mode_cfg = config["modes"][mode]
    style = mode_cfg["styles"][style_key]
    return mode_cfg["template"].format(
        style_name=style["name"], style_details=style["details"], room_type=room_type
    ).strip()


# ---------- images ----------

def prepare_image(path: Path) -> Image.Image:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("RGB")  # fixes sideways phone photos
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img


def png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------- model adapters ----------
# Each adapter takes (image, prompt) and returns a PIL image.
# Model IDs come from .env so you can swap versions without touching code.

def run_gemini(img: Image.Image, prompt: str) -> Image.Image:
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
    resp = client.models.generate_content(model=model, contents=[prompt, img])
    for part in resp.candidates[0].content.parts:
        inline = getattr(part, "inline_data", None)
        if inline is not None and inline.data:
            return Image.open(BytesIO(inline.data))
    raise RuntimeError("Gemini replied without an image (text only or blocked).")


def run_openai(img: Image.Image, prompt: str) -> Image.Image:
    from openai import OpenAI

    client = OpenAI()  # reads OPENAI_API_KEY
    model = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2")
    resp = client.images.edit(
        model=model,
        image=("input.png", png_bytes(img), "image/png"),
        prompt=prompt,
        size="auto",
    )
    return Image.open(BytesIO(base64.b64decode(resp.data[0].b64_json)))


def run_seedream(img: Image.Image, prompt: str) -> Image.Image:
    import fal_client  # reads FAL_KEY
    import httpx

    model = os.getenv("FAL_SEEDREAM_MODEL", "fal-ai/bytedance/seedream/v4/edit")
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        img.save(tmp, format="PNG")
        tmp_path = tmp.name
    try:
        url = fal_client.upload_file(tmp_path)
    finally:
        os.remove(tmp_path)
    result = fal_client.subscribe(model, arguments={"prompt": prompt, "image_urls": [url]})
    r = httpx.get(result["images"][0]["url"], timeout=120)
    r.raise_for_status()
    return Image.open(BytesIO(r.content))


ADAPTERS = {
    "gemini": run_gemini,
    "openai": run_openai,
    "seedream": run_seedream,
}


# ---------- report ----------

def write_report(run_dir: Path, source_name: str, results: list[dict]) -> None:
    (run_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    cards = [
        f'<figure><img src="{html.escape(source_name)}"><figcaption><b>Original</b></figcaption></figure>'
    ]
    for r in results:
        if r["ok"]:
            body = f'<img src="{html.escape(r["file"])}">'
            caption = f'<b>{r["style"]}</b> / {r["model"]}<br>{r["seconds"]}s'
        else:
            body = '<div class="err">failed</div>'
            caption = f'<b>{r["style"]}</b> / {r["model"]}<br>{html.escape(r["error"])}'
        cards.append(f"<figure>{body}<figcaption>{caption}</figcaption></figure>")

    page = f"""<!doctype html><meta charset="utf-8"><title>Spike 01 comparison</title>
<style>
body{{font-family:system-ui,sans-serif;margin:24px;background:#f6f5f2;color:#222}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}}
figure{{margin:0;background:#fff;padding:8px;border-radius:8px}}
img{{width:100%;border-radius:4px}}
figcaption{{font-size:14px;padding-top:6px}}
.err{{height:200px;display:grid;place-items:center;background:#fde8e8;color:#a00}}
</style>
<h1>Spike 01: model comparison</h1>
<p>Score each image 1 to 5 on: layout kept (walls, windows, doors), style accuracy,
realism, and whether you would show it to a client.</p>
<div class="grid">{''.join(cards)}</div>"""
    (run_dir / "compare.html").write_text(page, encoding="utf-8")


# ---------- main ----------

def main() -> int:
    parser = argparse.ArgumentParser(description="Compare image-editing models on a space photo.")
    parser.add_argument("--image", type=Path, help="Path to a room or venue photo")
    parser.add_argument("--mode", choices=["interior", "event"], default="interior")
    parser.add_argument("--style", help="Style key from styles.yaml")
    parser.add_argument("--room", default="room",
                        help='Room type for interior mode, e.g. bedroom, "living room", kitchen')
    parser.add_argument("--all-styles", action="store_true", help="Run every style in the mode")
    parser.add_argument("--models", nargs="+", choices=list(ADAPTERS), default=list(ADAPTERS))
    parser.add_argument("--list-styles", action="store_true")
    args = parser.parse_args()

    config = load_config()

    if args.list_styles:
        for mode, cfg in config["modes"].items():
            print(f"{mode}: {', '.join(cfg['styles'])}")
        return 0

    if not args.image or not args.image.exists():
        parser.error("--image must point to an existing photo")
    available = config["modes"][args.mode]["styles"]
    if args.all_styles:
        style_keys = list(available)
    elif args.style in available:
        style_keys = [args.style]
    else:
        parser.error(f"--style must be one of: {', '.join(available)} (or use --all-styles)")

    run_dir = OUTPUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    img = prepare_image(args.image)
    source_name = "original.png"
    img.save(run_dir / source_name)

    results = []
    for style_key in style_keys:
        prompt = build_prompt(config, args.mode, style_key, args.room)
        for model_name in args.models:
            label = f"{style_key} / {model_name}"
            print(f"-> {label} ...", end=" ", flush=True)
            start = time.perf_counter()
            try:
                out = ADAPTERS[model_name](img, prompt)
                seconds = round(time.perf_counter() - start, 1)
                file_name = f"{style_key}__{model_name}.png"
                out.save(run_dir / file_name)
                results.append({"style": style_key, "model": model_name, "room": args.room, "ok": True,
                                "seconds": seconds, "file": file_name, "prompt": prompt})
                print(f"done in {seconds}s")
            except Exception as exc:  # keep going so one failing model doesn't stop the run
                results.append({"style": style_key, "model": model_name, "room": args.room, "ok": False,
                                "error": f"{type(exc).__name__}: {exc}", "prompt": prompt})
                print(f"FAILED ({type(exc).__name__}: {exc})")

    write_report(run_dir, source_name, results)
    print(f"\nOpen {run_dir / 'compare.html'} to compare results.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
