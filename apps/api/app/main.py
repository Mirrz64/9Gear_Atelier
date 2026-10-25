"""9Gear Atelier API.

Run from apps/api:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

import json
import logging
import os
import re
import uuid
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from atelier_engine import (
    MODES, AllProvidersFailed, Analyst, DesignResult, InvalidImage, InvalidInstruction,
    InvalidRoomType, InventoryError, ModelRouter, NoProvidersConfigured, ProviderError,
    ProviderNotConfigured, StyleNotFound, clean_instruction, generate_design, list_items,
    list_styles, load_image, refine_design, validate_request,
)
from atelier_engine.providers import OpenAIAnalyst

API_DIR = Path(__file__).resolve().parent.parent
load_dotenv(API_DIR / ".env")
logging.basicConfig(level=logging.INFO)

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


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


def _save(result: DesignResult, parent_id: str | None = None) -> dict:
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
    return {
        mode: [{"key": s.key, "name": s.name, "details": s.details} for s in list_styles(mode)]
        for mode in MODES
    }


@app.post("/designs", status_code=201)
async def create_design(
    image: UploadFile = File(..., description="Photo of the room or venue"),
    mode: str = Form(..., description="interior or event"),
    style: str = Form(..., description="Style key from GET /styles"),
    room: str = Form("room", description="Room type for interior mode, e.g. bedroom"),
    router: ModelRouter = Depends(get_router),
):
    try:
        room = validate_request(mode, style, room)
    except (StyleNotFound, InvalidRoomType) as exc:
        raise HTTPException(422, str(exc)) from exc

    data = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Image is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

    try:
        # model calls block for 10-40s, so run them off the event loop
        result = await run_in_threadpool(generate_design, data, mode, style, room, router)
    except InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc
    except AllProvidersFailed as exc:
        raise HTTPException(502, "The design could not be generated. Please try again.") from exc

    return _save(result)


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

    return _save(result, parent_id=design_id)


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


@app.get("/designs/{design_id}")
def get_design(design_id: str):
    record = _load_record(design_id)
    record.pop("prompt", None)  # internal prompt wording stays server-side
    return record
