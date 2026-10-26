"""9Gear Atelier API.

Run from apps/api:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

import json
import logging
import os
import re
import time
import uuid
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from atelier_engine import (
    MAX_VARIATIONS, MODES, AllProvidersFailed, Analyst, DesignResult, InvalidImage,
    InvalidInstruction, InvalidPalette, InvalidRoomType, InvalidVariations, InventoryError,
    ModelRouter, NoProvidersConfigured, ProviderError, ProviderNotConfigured, StyleNotFound,
    InvalidQuote, InvalidStudio, ReelError, check_variations, clean_studio, draft_quote,
    finalise_quote, clean_instruction, extract_palette, generate_designs, get_style,
    list_groups, list_items, render_reel,
    list_palettes, list_styles, load_image, make_walkthrough, palette_instruction, refine_design,
    validate_request,
)
from atelier_engine.colours import colour_name
from atelier_engine.providers import FalVideoProvider, OpenAIAnalyst
from atelier_engine.video import VideoProvider

API_DIR = Path(__file__).resolve().parent.parent
load_dotenv(API_DIR / ".env")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("atelier.api")

STORAGE_DIR = (API_DIR / os.getenv("ATELIER_STORAGE_DIR", "storage")).resolve()
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = int(os.getenv("ATELIER_MAX_UPLOAD_MB", "15")) * 1024 * 1024
DESIGN_ID = re.compile(r"^[0-9a-f]{32}$")

app = FastAPI(title="9Gear Atelier API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("ATELIER_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/files", StaticFiles(directory=STORAGE_DIR), name="files")


@lru_cache(maxsize=1)
def _router_from_env() -> ModelRouter:
    return ModelRouter.from_env()


def get_router() -> ModelRouter:
    try:
        return _router_from_env()
    except NoProvidersConfigured as exc:
        raise HTTPException(503, f"No image providers configured: {exc}") from exc


@lru_cache(maxsize=1)
def _analyst_from_env() -> Analyst:
    return OpenAIAnalyst()


def get_analyst() -> Analyst:
    try:
        return _analyst_from_env()
    except ProviderNotConfigured as exc:
        raise HTTPException(503, f"No vision provider configured: {exc}") from exc


@lru_cache(maxsize=1)
def _video_from_env() -> VideoProvider:
    return FalVideoProvider()


def get_video_provider() -> VideoProvider:
    try:
        return _video_from_env()
    except ProviderNotConfigured as exc:
        raise HTTPException(503, f"No video provider configured: {exc}") from exc


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


def _save(result: DesignResult, parent_id: str | None = None, batch_id: str | None = None) -> dict:
    """Store the before/after images and details, and return the public record."""
    design_id = uuid.uuid4().hex
    folder = STORAGE_DIR / design_id
    folder.mkdir()
    result.original.save(folder / "original.png")
    result.image.save(folder / "design.png")

    record = {
        "id": design_id,
        "kind": "refine" if parent_id else "style",
        "parent_id": parent_id,
        "instruction": result.instruction,
        "batch_id": batch_id,
        "variant": result.variant if not parent_id else None,
        "palette": result.palette,
        "mode": result.mode,
        "style": result.style,
        "room": result.room_type,
        "provider": result.provider,
        "seconds": result.seconds,
        "original_url": f"/files/{design_id}/original.png",
        "image_url": f"/files/{design_id}/design.png",
        "attempts": [a.__dict__ for a in result.attempts],
    }
    (folder / "design.json").write_text(
        json.dumps({**record, "prompt": result.prompt}, indent=2), encoding="utf-8"
    )
    return record


def _load_record(design_id: str) -> dict:
    if not DESIGN_ID.match(design_id):
        raise HTTPException(404, "Design not found")
    path = STORAGE_DIR / design_id / "design.json"
    if not path.exists():
        raise HTTPException(404, "Design not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/styles")
def styles():
    """Styles per mode, listed in group order. Each style carries its group name."""
    return {
        mode: [
            {"key": s.key, "name": s.name, "details": s.details, "group": s.group}
            for group in list_groups(mode)
            for s in list_styles(mode)
            if s.group == group
        ]
        for mode in MODES
    }


@app.get("/palettes")
def palettes():
    return [
        {"key": p.key, "name": p.name, "colours": [{"name": n, "hex": h} for n, h in p.colours]}
        for p in list_palettes()
    ]


@app.post("/palettes/extract")
async def extract_colours(image: UploadFile = File(..., description="Photo of a fabric, e.g. aso-ebi")):
    """Pull the main colours out of a fabric photo. Runs locally, so it costs nothing."""
    data = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Image is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    try:
        img = load_image(data)
    except InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc
    colours = await run_in_threadpool(extract_palette, img)
    return {"colours": [{"hex": c, "name": colour_name(c)} for c in colours]}


@app.post("/designs", status_code=201)
async def create_design(
    image: UploadFile = File(..., description="Photo of the room or venue"),
    mode: str = Form(..., description="interior or event"),
    style: str = Form(..., description="Style key from GET /styles"),
    room: str = Form("room", description="Room type for interior mode, e.g. bedroom"),
    variations: int = Form(2, description=f"Number of different options, 1 to {MAX_VARIATIONS}"),
    palette: str = Form("auto", description="auto, custom, or a palette key from GET /palettes"),
    colours: str = Form("", description="For a custom palette: up to 3 hex codes, e.g. #1F2A44,#C8A55A"),
    router: ModelRouter = Depends(get_router),
):
    # check every choice before reading the upload or spending money
    try:
        room = validate_request(mode, style, room)
        check_variations(variations)
        palette_instruction(palette, colours)
    except (StyleNotFound, InvalidRoomType, InvalidVariations, InvalidPalette) as exc:
        raise HTTPException(422, str(exc)) from exc

    data = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Image is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

    try:
        # options are generated in parallel; model calls block, so run them off the event loop
        batch = await run_in_threadpool(
            generate_designs, data, mode, style, room, router, variations, palette, colours
        )
    except InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc
    except AllProvidersFailed as exc:
        raise HTTPException(502, "The design could not be generated. Please try again.") from exc

    batch_id = uuid.uuid4().hex
    return {
        "batch_id": batch_id,
        "designs": [_save(result, batch_id=batch_id) for result in batch.designs],
        "failed": variations - len(batch.designs),
    }


@app.post("/designs/{design_id}/refine", status_code=201)
async def refine(
    design_id: str,
    instruction: str = Form(..., description="The one change to make, e.g. make the sofa emerald green"),
    router: ModelRouter = Depends(get_router),
):
    parent = _load_record(design_id)
    try:
        instruction = clean_instruction(instruction)
    except InvalidInstruction as exc:
        raise HTTPException(422, str(exc)) from exc

    current = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
    try:
        result = await run_in_threadpool(
            refine_design, current, instruction, parent["mode"], parent["style"], parent["room"], router
        )
    except AllProvidersFailed as exc:
        raise HTTPException(502, "The change could not be applied. Please try again.") from exc

    result.palette = parent.get("palette", result.palette)
    return _save(result, parent_id=design_id, batch_id=parent.get("batch_id"))


@app.post("/designs/{design_id}/items")
async def design_items(
    design_id: str,
    refresh: bool = False,
    analyst: Analyst = Depends(get_analyst),
):
    """Itemised decor list for a design. Saved after the first run, so repeat calls are free."""
    record = _load_record(design_id)
    cache = STORAGE_DIR / design_id / "items.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))

    image = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
    try:
        inventory = await run_in_threadpool(list_items, image, record["mode"], record["room"], analyst)
    except (ProviderError, InventoryError) as exc:
        raise HTTPException(502, "The decor list could not be made. Please try again.") from exc

    body = {"design_id": design_id, **inventory.to_dict()}
    cache.write_text(json.dumps(body, indent=2), encoding="utf-8")
    return body


# ---------- studio settings, price list and logo ----------
# One studio for now; when accounts arrive, each user gets their own.

STUDIO_DIR = STORAGE_DIR / "studio"
STUDIO_DIR.mkdir(parents=True, exist_ok=True)
STUDIO_FILE = STUDIO_DIR / "studio.json"
LOGO_FILE = STUDIO_DIR / "logo.png"


def _studio():
    data = json.loads(STUDIO_FILE.read_text(encoding="utf-8")) if STUDIO_FILE.exists() else {}
    return clean_studio(data, has_logo=LOGO_FILE.exists())


def _studio_body() -> dict:
    body = _studio().to_dict()
    body["logo_url"] = f"/files/studio/logo.png?v={int(LOGO_FILE.stat().st_mtime)}" if LOGO_FILE.exists() else None
    return body


@app.get("/studio")
def get_studio():
    return _studio_body()


@app.put("/studio")
def put_studio(data: dict = Body(...)):
    try:
        studio = clean_studio(data, has_logo=LOGO_FILE.exists())
    except InvalidStudio as exc:
        raise HTTPException(422, str(exc)) from exc
    STUDIO_FILE.write_text(json.dumps(studio.to_dict(), indent=2), encoding="utf-8")
    return _studio_body()


@app.post("/studio/logo")
async def upload_logo(image: UploadFile = File(..., description="Your logo, PNG or JPEG")):
    data = await image.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Logo must be under 5 MB")
    from io import BytesIO

    from PIL import Image as PILImage, UnidentifiedImageError

    try:
        logo = PILImage.open(BytesIO(data))
        logo.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(422, "The logo is not a readable image.") from exc
    logo = logo.convert("RGBA")  # keep transparent backgrounds
    logo.thumbnail((800, 800))
    logo.save(LOGO_FILE)
    return _studio_body()


@app.delete("/studio/logo")
def delete_logo():
    LOGO_FILE.unlink(missing_ok=True)
    return _studio_body()


# ---------- quotes ----------


def _quote_path(design_id: str):
    return STORAGE_DIR / design_id / "quote.json"


@app.post("/designs/{design_id}/quote")
def create_quote(design_id: str, refresh: bool = False):
    """Draft a quote from the design's decor list, priced from the studio price list."""
    _load_record(design_id)
    path = _quote_path(design_id)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    items_path = STORAGE_DIR / design_id / "items.json"
    if not items_path.exists():
        raise HTTPException(409, "Make the decor list for this design first, then build the quote.")
    items = json.loads(items_path.read_text(encoding="utf-8"))["items"]
    quote = {"design_id": design_id, **draft_quote(items, _studio()), "updated_at": time.time()}
    path.write_text(json.dumps(quote, indent=2), encoding="utf-8")
    return quote


@app.get("/designs/{design_id}/quote")
def get_quote(design_id: str):
    _load_record(design_id)
    path = _quote_path(design_id)
    if not path.exists():
        raise HTTPException(404, "No quote yet")
    return json.loads(path.read_text(encoding="utf-8"))


@app.put("/designs/{design_id}/quote")
def save_quote(design_id: str, data: dict = Body(...)):
    """Save an edited quote. Totals are always recalculated here, never taken from the browser."""
    _load_record(design_id)
    try:
        quote = finalise_quote(data, _studio().currency)
    except InvalidQuote as exc:
        raise HTTPException(422, str(exc)) from exc
    quote = {"design_id": design_id, **quote, "updated_at": time.time()}
    _quote_path(design_id).write_text(json.dumps(quote, indent=2), encoding="utf-8")
    return quote


@app.get("/designs/{design_id}/proposal")
def proposal(design_id: str):
    """Everything the branded proposal page needs, in one call."""
    record = _load_record(design_id)
    record.pop("prompt", None)
    root = _load_record(_first_original(record))
    folder = STORAGE_DIR / design_id

    def read(name: str):
        p = folder / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    try:
        style_name = get_style(record["mode"], record["style"]).name
    except StyleNotFound:
        style_name = record["style"].replace("_", " ")
    walk = _read_status(design_id)
    return {
        "studio": _studio_body(),
        "design": record,
        "style_name": style_name[0].upper() + style_name[1:],
        "before_url": root["original_url"],
        "items": read("items.json"),
        "quote": read("quote.json"),
        "walkthrough_url": walk.get("video_url") if walk.get("status") == "done" else None,
        "reel_url": f"/files/{design_id}/reel.mp4" if (folder / "reel.mp4").exists() else None,
    }


# ---------- before/after reveal reels ----------


def _first_original(record: dict) -> str:
    """For a refined design, the reel starts from the very first photo, not the previous version."""
    current, seen = record, set()
    while current.get("parent_id") and current["parent_id"] not in seen:
        seen.add(current["id"])
        try:
            current = _load_record(current["parent_id"])
        except HTTPException:
            break
    return current["id"]


@app.post("/designs/{design_id}/reel")
async def reveal_reel(design_id: str, refresh: bool = False):
    """Vertical before/after video for Instagram, TikTok and WhatsApp. Made locally, no model cost."""
    record = _load_record(design_id)
    out = STORAGE_DIR / design_id / "reel.mp4"
    url = f"/files/{design_id}/reel.mp4"
    if out.exists() and not refresh:
        return {"design_id": design_id, "video_url": url}

    root = _first_original(record)
    before = load_image((STORAGE_DIR / root / "original.png").read_bytes(), max_side=2048)
    after = load_image((STORAGE_DIR / design_id / "design.png").read_bytes(), max_side=2048)
    try:
        name = get_style(record["mode"], record["style"]).name
    except StyleNotFound:
        name = record["style"].replace("_", " ")
    title = f"{name} {record['room']}" if record["mode"] == "interior" else name
    title = title[0].upper() + title[1:]
    palette = record.get("palette", "")
    subtitle = "" if not palette or palette == "Auto colours" else palette

    try:
        data = await run_in_threadpool(render_reel, before, after, title, subtitle)
    except ReelError as exc:
        log.exception("Reel failed for %s", design_id)
        raise HTTPException(500, "The reel could not be made. Check that imageio-ffmpeg is installed.") from exc
    out.write_bytes(data)
    return {"design_id": design_id, "video_url": url}


# ---------- walkthrough videos (slow, so they run in the background) ----------

STALE_AFTER_SECONDS = 15 * 60


def _walkthrough_path(design_id: str):
    return STORAGE_DIR / design_id / "walkthrough.json"


def _write_status(design_id: str, **status) -> dict:
    body = {"design_id": design_id, "updated_at": time.time(), **status}
    _walkthrough_path(design_id).write_text(json.dumps(body, indent=2), encoding="utf-8")
    return body


def _read_status(design_id: str) -> dict:
    path = _walkthrough_path(design_id)
    if not path.exists():
        return {"design_id": design_id, "status": "none"}
    body = json.loads(path.read_text(encoding="utf-8"))
    # a job interrupted by a server restart would otherwise look busy forever
    if body.get("status") in {"queued", "running"} and time.time() - body.get("updated_at", 0) > STALE_AFTER_SECONDS:
        body = _write_status(design_id, status="failed", error="The video took too long. Try again.")
    return body


def _run_walkthrough(design_id: str, record: dict, provider: VideoProvider) -> None:
    _write_status(design_id, status="running")
    try:
        image = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
        result = make_walkthrough(image, record["mode"], record["room"], provider)
        (STORAGE_DIR / design_id / "walkthrough.mp4").write_bytes(result.video)
        _write_status(
            design_id,
            status="done",
            video_url=f"/files/{design_id}/walkthrough.mp4",
            provider=result.provider,
            seconds=result.seconds,
        )
    except Exception as exc:  # report every failure to the user, keep details in the log
        log.exception("Walkthrough failed for %s: %s", design_id, exc)
        _write_status(design_id, status="failed", error="The walkthrough could not be made. Please try again.")


@app.post("/designs/{design_id}/walkthrough", status_code=202)
def start_walkthrough(
    design_id: str,
    background: BackgroundTasks,
    refresh: bool = False,
    provider: VideoProvider = Depends(get_video_provider),
):
    """Start a walkthrough video. Poll GET on the same path until status is done or failed."""
    record = _load_record(design_id)
    current = _read_status(design_id)
    if current["status"] in {"queued", "running"}:
        return current
    if current["status"] == "done" and not refresh:
        return current
    status = _write_status(design_id, status="queued")
    background.add_task(_run_walkthrough, design_id, record, provider)
    return status


@app.get("/designs/{design_id}/walkthrough")
def walkthrough_status(design_id: str):
    _load_record(design_id)
    return _read_status(design_id)


@app.get("/designs/{design_id}")
def get_design(design_id: str):
    record = _load_record(design_id)
    record.pop("prompt", None)  # internal prompt wording stays server-side
    return record
