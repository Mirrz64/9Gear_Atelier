"""9Gear Atelier API.

Run from apps/api:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

import json
import logging
import os
import re
import shutil
import time
import uuid
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from atelier_engine import (
    MAX_VARIATIONS, MODES, AllProvidersFailed, Analyst, DesignResult, InvalidImage,
    InvalidInstruction, InvalidPalette, InvalidRoomType, InvalidVariations, InventoryError,
    ModelRouter, NoProvidersConfigured, ProviderError, ProviderNotConfigured, StyleNotFound,
    InvalidQuote, InvalidStudio, ReelError, check_variations, clean_studio, client_view, draft_quote,
    finalise_quote, clean_instruction, extract_palette, generate_designs, list_extras, parse_extras, InvalidExtras, palette_from_text, render_moodboard, get_style,
    list_groups, list_items, render_reel,
    list_palettes, list_styles, load_image, make_walkthrough, palette_instruction, refine_design,
    validate_request,
)
from atelier_engine.colours import colour_name

from app import accounts, contracts, feedback, projects
from app.fashion import routes as fashion_routes, store as fashion
from app.ratelimit import limiter
from app.auth import User, current_user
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
# private data (accounts, credits) lives outside the publicly served storage folder
DATA_DIR = (API_DIR / os.getenv("ATELIER_DATA_DIR", "data")).resolve()


def _production_checks() -> None:
    """Refuse to start a production server with settings that would expose users' data."""
    if os.getenv("ATELIER_ENV", "").lower() != "production":
        return
    from app.auth import auth_mode

    problems = []
    if auth_mode() != "supabase":
        problems.append("ATELIER_AUTH_MODE must be 'supabase' in production (dev mode has no sign-in)")
    if not os.getenv("SUPABASE_URL"):
        problems.append("SUPABASE_URL is not set, so nobody could sign in")
    if DATA_DIR == STORAGE_DIR or STORAGE_DIR in DATA_DIR.parents:
        problems.append("ATELIER_DATA_DIR must not be inside ATELIER_STORAGE_DIR (storage is public)")
    if "localhost" in os.getenv("ATELIER_WEB_URL", "localhost"):
        problems.append("ATELIER_WEB_URL must be the live web address, so checkout returns buyers to it")
    if problems:
        raise RuntimeError("Not safe to start in production:\n- " + "\n- ".join(problems))


_production_checks()
DATA_DIR.mkdir(parents=True, exist_ok=True)
accounts.init(DATA_DIR / "atelier.db")
fashion.init(DATA_DIR)


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def own_signed_in(request: Request, user: User = Depends(current_user)) -> User:
    """The person themselves, even if they belong to a team: make sure they exist (new users get starter credits).

    Free starter credits are an easy thing to farm with throwaway accounts, so when many new accounts
    appear from one address in a day, the extras get only a few credits (ATELIER_STARTER_CREDITS_FLAGGED).
    Shared networks (offices, mobile carriers) hit this too, which is why it reduces rather than refuses."""
    starter = None
    if not accounts.user_exists(user.id):
        wait = limiter.check(f"signup:{_client_ip(request)}", _int_env("ATELIER_SIGNUPS_PER_IP_PER_DAY", 5), 86400)
        if wait is not None:
            starter = _int_env("ATELIER_STARTER_CREDITS_FLAGGED", 3)
            log.warning("Many new accounts from %s today: giving %s starter credits", _client_ip(request), starter)
    accounts.ensure_user(user.id, user.email, starter=starter)
    return user


def signed_in(user: User = Depends(own_signed_in)) -> User:
    """Every signed-in request that works on studio data. A team member works on their studio owner's designs,
    plans, credits and settings, so from here on `user.id` is the owner's id and `user.own_id` is their own."""
    owner = accounts.workspace_of(user.id)
    return user if owner == user.id else User(id=owner, email=user.email, member_id=user.id)


def _charge(user: User, amount: int, reason: str, ref: str | None = None) -> None:
    """Take credits for paid work. Paid work is also rate limited per person, because it costs real money."""
    if amount > 0:
        for window, name, default in ((60, "ATELIER_RATE_AI_PER_MIN", 10), (3600, "ATELIER_RATE_AI_PER_HOUR", 150)):
            wait = limiter.check(f"ai:{window}:{user.id}", _int_env(name, default), window)
            if wait is not None:
                raise HTTPException(
                    429, "You're going a little fast. Please wait a moment and try again.",
                    headers={"Retry-After": str(int(wait) + 1)},
                )
    try:
        accounts.charge(user.id, amount, reason, ref)
    except accounts.InsufficientCredits as exc:
        raise HTTPException(402, str(exc)) from exc

app = FastAPI(title="9Gear Atelier API", version="0.1.0")

_NOT_LIMITED = ("/health", "/files/", "/billing/webhooks/")


@app.middleware("http")
async def protect(request: Request, call_next):
    """Per-address request limit, and safe default headers. Added before CORS so that CORS wraps it:
    a refused request still carries CORS headers and the web app can show the message."""
    path = request.url.path
    if request.method != "OPTIONS" and path != "/" and not path.startswith(_NOT_LIMITED):
        wait = limiter.check(f"ip:{_client_ip(request)}", _int_env("ATELIER_RATE_IP_PER_MIN", 240), 60)
        if wait is not None:
            return JSONResponse(
                {"detail": "Too many requests. Please slow down and try again shortly."},
                status_code=429, headers={"Retry-After": str(int(wait) + 1)},
            )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("ATELIER_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
class MediaFiles(StaticFiles):
    """Serve only images and videos from storage. Records, quotes and anything else stay private."""

    ALLOWED = (".png", ".jpg", ".jpeg", ".webp", ".mp4")

    async def get_response(self, path, scope):
        if not path.lower().endswith(self.ALLOWED):
            raise HTTPException(404, "Not found")
        return await super().get_response(path, scope)


app.mount("/files", MediaFiles(directory=STORAGE_DIR), name="files")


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


@app.exception_handler(fashion.FashionError)
def fashion_error(request: Request, exc: fashion.FashionError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


app.include_router(fashion_routes.build_router(own_signed_in, MAX_UPLOAD_BYTES, _charge, get_router, get_video_provider))


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


def _save(result: DesignResult, owner: User, parent_id: str | None = None, batch_id: str | None = None) -> dict:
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
        "created_at": time.time(),
    }
    (folder / "design.json").write_text(
        json.dumps({**record, "owner_id": owner.id, "prompt": result.prompt}, indent=2), encoding="utf-8"
    )
    accounts.record_design(record, owner.id)
    return record


def _load_record(design_id: str) -> dict:
    if not DESIGN_ID.match(design_id):
        raise HTTPException(404, "Design not found")
    path = STORAGE_DIR / design_id / "design.json"
    if not path.exists():
        raise HTTPException(404, "Design not found")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_owned(design_id: str, user: User) -> dict:
    """A design only its owner can work on. Others get 'not found', not 'forbidden',
    so nobody can probe which design ids exist."""
    record = _load_record(design_id)
    if record.get("owner_id") != user.id:
        raise HTTPException(404, "Design not found")
    return record


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/me")
def me(user: User = Depends(signed_in)):
    return {"id": user.own_id, "email": user.email, "credits": accounts.balance(user.id), "costs": accounts.COSTS,
            "walkthrough": accounts.walkthrough_options(),
            "team_role": "member" if user.member_id else ("owner" if accounts.team_of(user.id)["members"] else "none")}


@app.get("/designs")
def my_designs(user: User = Depends(signed_in), before: float | None = None):
    """The signed-in user's designs, newest first (60 at a time; pass `before` for more)."""
    designs = accounts.list_designs(user.id, before=before)
    for d in designs:
        d["client"] = feedback.summary(STORAGE_DIR / d["id"])
    return {"designs": designs}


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


@app.get("/extras")
def extras_list():
    """Lighting and drapery add-ons, per mode, grouped for display."""
    return {
        mode: [{"key": e.key, "label": e.label, "group": e.group} for e in list_extras(mode)]
        for mode in MODES
    }


@app.get("/palettes")
def palettes():
    return [
        {"key": p.key, "name": p.name, "colours": [{"name": n, "hex": h} for n, h in p.colours]}
        for p in list_palettes()
    ]


@app.post("/palettes/extract")
async def extract_colours(
    image: UploadFile = File(..., description="Photo of a fabric, e.g. aso-ebi"),
    user: User = Depends(signed_in),
):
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
    extras: str = Form("", description="Comma-separated lighting and drapery add-ons from GET /extras"),
    router: ModelRouter = Depends(get_router),
    user: User = Depends(signed_in),
):
    # check every choice before reading the upload or spending money
    try:
        room = validate_request(mode, style, room)
        check_variations(variations)
        palette_instruction(palette, colours)
        parse_extras(extras, mode)
    except (StyleNotFound, InvalidRoomType, InvalidVariations, InvalidPalette, InvalidExtras) as exc:
        raise HTTPException(422, str(exc)) from exc

    data = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Image is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

    try:
        load_image(data)  # reject a bad photo before charging for it
    except InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc

    batch_id = uuid.uuid4().hex
    cost = accounts.COSTS["design_option"] * variations
    _charge(user, cost, "design", batch_id)
    try:
        # options are generated in parallel; model calls block, so run them off the event loop
        batch = await run_in_threadpool(
            generate_designs, data, mode, style, room, router, variations, palette, colours, "", extras
        )
    except AllProvidersFailed as exc:
        accounts.credit(user.id, cost, "refund", batch_id)
        raise HTTPException(502, "The design could not be generated. Your credits have been refunded.") from exc
    except Exception:
        accounts.credit(user.id, cost, "refund", batch_id)
        raise

    failed = variations - len(batch.designs)
    if failed:
        accounts.credit(user.id, accounts.COSTS["design_option"] * failed, "refund", batch_id)
    return {
        "batch_id": batch_id,
        "designs": [_save(result, user, batch_id=batch_id) for result in batch.designs],
        "failed": failed,
    }


@app.post("/designs/{design_id}/refine", status_code=201)
async def refine(
    design_id: str,
    instruction: str = Form(..., description="The one change to make, e.g. make the sofa emerald green"),
    router: ModelRouter = Depends(get_router),
    user: User = Depends(signed_in),
):
    parent = _load_owned(design_id, user)
    try:
        instruction = clean_instruction(instruction)
    except InvalidInstruction as exc:
        raise HTTPException(422, str(exc)) from exc

    current = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
    cost = accounts.COSTS["refine"]
    _charge(user, cost, "refine", design_id)
    try:
        result = await run_in_threadpool(
            refine_design, current, instruction, parent["mode"], parent["style"], parent["room"], router
        )
    except Exception as exc:
        accounts.credit(user.id, cost, "refund", design_id)
        if isinstance(exc, AllProvidersFailed):
            raise HTTPException(502, "The change could not be applied. Your credit has been refunded.") from exc
        raise

    result.palette = parent.get("palette", result.palette)
    return _save(result, user, parent_id=design_id, batch_id=parent.get("batch_id"))


@app.post("/designs/{design_id}/items")
async def design_items(
    design_id: str,
    refresh: bool = False,
    analyst: Analyst = Depends(get_analyst),
    user: User = Depends(signed_in),
):
    """Itemised decor list for a design. Saved after the first run, so repeat calls are free."""
    record = _load_owned(design_id, user)
    cache = STORAGE_DIR / design_id / "items.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))

    image = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
    cost = accounts.COSTS["items"]
    _charge(user, cost, "items", design_id)
    try:
        inventory = await run_in_threadpool(list_items, image, record["mode"], record["room"], analyst, [p.name for p in _studio(user.id, _design_studio(user.id, design_id)).price_list])
    except Exception as exc:
        accounts.credit(user.id, cost, "refund", design_id)
        if isinstance(exc, (ProviderError, InventoryError)):
            raise HTTPException(502, "The decor list could not be made. Your credit has been refunded.") from exc
        raise

    body = {"design_id": design_id, **inventory.to_dict()}
    cache.write_text(json.dumps(body, indent=2), encoding="utf-8")
    return body


# ---------- studio settings, price list and logo (one studio per user) ----------

STUDIOS_DIR = STORAGE_DIR / "studios"
STUDIOS_DIR.mkdir(parents=True, exist_ok=True)


def _owner_dir(owner_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "", owner_id)[:64] or "unknown"
    folder = STUDIOS_DIR / safe
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _studio_dir(owner_id: str, studio_id: str = projects.DEFAULT_STUDIO) -> Path:
    """The first studio keeps its original place; others sit under more/<id>."""
    base = _owner_dir(owner_id)
    if studio_id == projects.DEFAULT_STUDIO:
        return base
    folder = base / "more" / studio_id
    if not re.fullmatch(r"[a-f0-9]{32}", studio_id) or not folder.is_dir():
        raise HTTPException(404, "Studio not found.")
    return folder


def _studio(owner_id: str, studio_id: str = projects.DEFAULT_STUDIO):
    folder = _studio_dir(owner_id, studio_id)
    path = folder / "studio.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return clean_studio(data, has_logo=(folder / "logo.png").exists())


def _studio_body(owner_id: str, studio_id: str = projects.DEFAULT_STUDIO) -> dict:
    folder = _studio_dir(owner_id, studio_id)
    body = _studio(owner_id, studio_id).to_dict()
    body["id"] = studio_id
    logo = folder / "logo.png"
    body["logo_url"] = (
        f"/files/{logo.relative_to(STORAGE_DIR).as_posix()}?v={int(logo.stat().st_mtime)}" if logo.exists() else None
    )
    return body


def _studio_ids(owner_id: str) -> list[str]:
    more = _owner_dir(owner_id) / "more"
    found = [f for f in more.iterdir() if f.is_dir()] if more.is_dir() else []
    return [projects.DEFAULT_STUDIO, *(f.name for f in sorted(found, key=lambda f: f.stat().st_ctime))]


def _existing(owner_id: str, project: dict | None) -> str:
    """The project's studio, or the first studio when there is no project (or its studio has gone)."""
    wanted = project["studio_id"] if project else projects.DEFAULT_STUDIO
    return wanted if wanted in _studio_ids(owner_id) else projects.DEFAULT_STUDIO


def _design_studio(owner_id: str, design_id: str) -> str:
    return _existing(owner_id, projects.for_design(_owner_dir(owner_id), STORAGE_DIR, design_id))


def _plan_studio(owner_id: str, plan_id: str) -> str:
    return _existing(owner_id, projects.for_plan(_owner_dir(owner_id), plan_id))


def _chosen_studio(user: User, studio: str | None, design: str | None, plan: str | None) -> str:
    if design:
        _load_owned(design, user)
        return _design_studio(user.id, design)
    if plan:
        return _plan_studio(user.id, plan)
    return studio or projects.DEFAULT_STUDIO


@app.get("/studios")
def my_studios(user: User = Depends(signed_in)):
    return {"studios": [_studio_body(user.id, sid) for sid in _studio_ids(user.id)]}


@app.post("/studios", status_code=201)
def new_studio(data: dict = Body(...), user: User = Depends(signed_in)):
    """A new studio with its own logo and prices. `copy_from` starts it with another studio's settings."""
    label = " ".join(str(data.get("label") or "").split())[:60]
    if not label:
        raise HTTPException(422, "Give the studio a name.")
    if len(_studio_ids(user.id)) >= 20:
        raise HTTPException(409, "You can have up to 20 studios.")
    start = _studio(user.id, str(data["copy_from"])).to_dict() if data.get("copy_from") else {"business_name": label}
    studio = clean_studio({**start, "label": label})
    studio_id = uuid.uuid4().hex
    folder = _owner_dir(user.id) / "more" / studio_id
    folder.mkdir(parents=True)
    (folder / "studio.json").write_text(json.dumps(studio.to_dict(), indent=2), encoding="utf-8")
    return _studio_body(user.id, studio_id)


@app.delete("/studios/{studio_id}", status_code=204)
def delete_studio(studio_id: str, user: User = Depends(signed_in)):
    if studio_id == projects.DEFAULT_STUDIO:
        raise HTTPException(409, "Your first studio can't be deleted.")
    folder = _studio_dir(user.id, studio_id)
    if any(p["studio_id"] == studio_id for p in projects.load(_owner_dir(user.id))):
        raise HTTPException(409, "A project uses this studio. Move the project to another studio first.")
    shutil.rmtree(folder)


@app.get("/studio")
def get_studio(studio: str | None = None, design: str | None = None, plan: str | None = None,
               user: User = Depends(signed_in)):
    """One studio: by id, or whichever studio a design or floor plan uses."""
    return _studio_body(user.id, _chosen_studio(user, studio, design, plan))


@app.put("/studio")
def put_studio(data: dict = Body(...), studio: str | None = None, design: str | None = None, plan: str | None = None,
               user: User = Depends(signed_in)):
    studio_id = _chosen_studio(user, studio, design, plan)
    folder = _studio_dir(user.id, studio_id)
    if "label" not in data:  # older callers must not wipe the studio's name
        data = {**data, "label": _studio(user.id, studio_id).label}
    try:
        cleaned = clean_studio(data, has_logo=(folder / "logo.png").exists())
    except InvalidStudio as exc:
        raise HTTPException(422, str(exc)) from exc
    (folder / "studio.json").write_text(json.dumps(cleaned.to_dict(), indent=2), encoding="utf-8")
    return _studio_body(user.id, studio_id)


@app.post("/studio/logo")
async def upload_logo(
    image: UploadFile = File(..., description="Your logo, PNG or JPEG"),
    studio: str = projects.DEFAULT_STUDIO,
    user: User = Depends(signed_in),
):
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
    logo.save(_studio_dir(user.id, studio) / "logo.png")
    return _studio_body(user.id, studio)


@app.delete("/studio/logo")
def delete_logo(studio: str = projects.DEFAULT_STUDIO, user: User = Depends(signed_in)):
    (_studio_dir(user.id, studio) / "logo.png").unlink(missing_ok=True)
    return _studio_body(user.id, studio)


# ---------- quotes ----------


def _quote_path(design_id: str):
    return STORAGE_DIR / design_id / "quote.json"


@app.post("/designs/{design_id}/quote")
def create_quote(design_id: str, refresh: bool = False, user: User = Depends(signed_in)):
    """Draft a quote from the design's decor list, priced from the studio price list."""
    _load_owned(design_id, user)
    path = _quote_path(design_id)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    items_path = STORAGE_DIR / design_id / "items.json"
    if not items_path.exists():
        raise HTTPException(409, "Make the decor list for this design first, then build the quote.")
    items = json.loads(items_path.read_text(encoding="utf-8"))["items"]
    quote = {"design_id": design_id, **draft_quote(items, _studio(user.id, _design_studio(user.id, design_id))), "updated_at": time.time()}
    path.write_text(json.dumps(quote, indent=2), encoding="utf-8")
    return quote


@app.get("/designs/{design_id}/quote")
def get_quote(design_id: str, user: User = Depends(signed_in)):
    _load_owned(design_id, user)
    path = _quote_path(design_id)
    if not path.exists():
        raise HTTPException(404, "No quote yet")
    return json.loads(path.read_text(encoding="utf-8"))


@app.put("/designs/{design_id}/quote")
def save_quote(design_id: str, data: dict = Body(...), user: User = Depends(signed_in)):
    """Save an edited quote. Totals are always recalculated here, never taken from the browser."""
    _load_owned(design_id, user)
    try:
        quote = finalise_quote(data, _studio(user.id, _design_studio(user.id, design_id)).currency)
    except InvalidQuote as exc:
        raise HTTPException(422, str(exc)) from exc
    quote = {"design_id": design_id, **quote, "updated_at": time.time()}
    _quote_path(design_id).write_text(json.dumps(quote, indent=2), encoding="utf-8")
    return quote


@app.get("/designs/{design_id}/proposal")
def proposal(design_id: str):
    """Everything the branded proposal page needs, in one call.

    Public on purpose, so a designer can send the link to a client without the client signing in.
    The 32-character random id is what keeps it private."""
    record = _load_record(design_id)
    record.pop("prompt", None)
    owner_id = record.pop("owner_id", "")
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
    options, chosen = [], None
    for sibling in accounts.batch_designs(record.get("batch_id") or "", owner_id):
        try:
            other = _load_record(sibling["id"])
        except HTTPException:
            continue
        options.append({"id": other["id"], "variant": other.get("variant"), "image_url": other["image_url"]})
        approval = feedback.load(STORAGE_DIR / other["id"])["approval"]
        if approval and chosen is None:
            chosen = {"id": other["id"], "variant": other.get("variant"), "by": approval["name"]}
    if len(options) < 2:
        options = []
    studio_body = _studio_body(owner_id, _design_studio(owner_id, design_id))
    doc = contracts.document(design_id, read("quote.json"), studio_body)
    signed = contracts.history(folder)
    return {
        # What an approval would sign now, and whether a signed agreement exists.
        "contract": {
            "fingerprint": contracts.fingerprint(doc) if doc else None,
            "signed": bool(signed),
        },
        "options": options,
        "chosen": chosen,
        "feedback": feedback.load(folder),
        # Public page: leave out the price list (it holds costs and suppliers) and the quote's private fields.
        "studio": {k: v for k, v in studio_body.items() if k not in ("price_list", "label")},
        "design": record,
        "style_name": style_name[0].upper() + style_name[1:],
        "before_url": root["original_url"],
        "items": read("items.json"),
        "quote": client_view(quote) if (quote := read("quote.json")) else None,
        "walkthrough_url": walk.get("video_url") if walk.get("status") == "done" else None,
        "reel_url": f"/files/{design_id}/reel.mp4" if (folder / "reel.mp4").exists() else None,
    }


def _public_feedback_limit(request: Request, design_id: str) -> None:
    """Anyone with the link can write here, so keep one address from flooding a proposal."""
    wait = limiter.check(f"feedback:{_client_ip(request)}:{design_id}", _int_env("ATELIER_FEEDBACK_PER_HOUR", 20), 3600)
    if wait is not None:
        raise HTTPException(429, "You've sent a lot of messages. Please try again a little later.", headers={"Retry-After": str(int(wait) + 1)})


@app.post("/designs/{design_id}/comments", status_code=201)
def client_comment(design_id: str, request: Request, data: dict = Body(...)):
    """A client's comment on a proposal. Public, like the proposal itself."""
    _load_record(design_id)
    _public_feedback_limit(request, design_id)
    try:
        comment = feedback.add_comment(STORAGE_DIR / design_id, "client", data.get("name"), data.get("text"))
    except feedback.FeedbackError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return {"comment": comment, "feedback": feedback.load(STORAGE_DIR / design_id)}


@app.post("/designs/{design_id}/approve")
def client_approve(design_id: str, request: Request, data: dict = Body(...)):
    """A client approves this design (the option they chose). Public, like the proposal itself."""
    record = _load_record(design_id)
    _public_feedback_limit(request, design_id)
    for sibling in accounts.batch_designs(record.get("batch_id") or "", record.get("owner_id", "")):
        if sibling["id"] != design_id and feedback.load(STORAGE_DIR / sibling["id"])["approval"]:
            raise HTTPException(409, "Another option from this set has already been approved. Ask the designer to reopen it.")
    folder = STORAGE_DIR / design_id
    quote_file = folder / "quote.json"
    quote = json.loads(quote_file.read_text(encoding="utf-8")) if quote_file.exists() else None
    doc = contracts.document(design_id, quote, _studio_body(record.get("owner_id", ""), _design_studio(record.get("owner_id", ""), design_id)))
    if doc:  # a priced quote is signed, not just approved, and only the version the client was shown
        if data.get("agree") is not True:
            raise HTTPException(422, "Tick the box to agree to the quote and terms.")
        if data.get("fingerprint") != contracts.fingerprint(doc):
            raise HTTPException(409, "This proposal has changed since you opened it. Reload the page and check it again.")
    try:
        approval = feedback.approve(folder, data.get("name"), data.get("note"))
    except feedback.FeedbackError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    if doc:
        try:
            contracts.sign(folder, doc, approval["name"])
        except (OSError, ValueError):
            feedback.reopen(folder)  # never leave an approval without its signed copy
            raise
    return {"approval": approval, "feedback": feedback.load(STORAGE_DIR / design_id)}


@app.get("/designs/{design_id}/agreement")
def signed_agreement(design_id: str):
    """The latest signed copy, public like the proposal, so the client can keep it too."""
    record = _load_record(design_id)
    folder = STORAGE_DIR / design_id
    records = contracts.history(folder)
    if not records:
        raise HTTPException(404, "Nothing has been signed yet.")
    quote_file = folder / "quote.json"
    quote = json.loads(quote_file.read_text(encoding="utf-8")) if quote_file.exists() else None
    now = contracts.document(design_id, quote, _studio_body(record.get("owner_id", ""), _design_studio(record.get("owner_id", ""), design_id)))
    latest = records[-1]
    return {**latest, "changed_since": not now or contracts.fingerprint(now) != latest["fingerprint"]}


@app.get("/designs/{design_id}/feedback")
def my_feedback(design_id: str, user: User = Depends(signed_in)):
    """The designer's view of what the client said. Opening it marks the comments as read."""
    _load_owned(design_id, user)
    folder = STORAGE_DIR / design_id
    body = feedback.load(folder)
    feedback.mark_seen(folder)
    return body


@app.post("/designs/{design_id}/feedback/reply", status_code=201)
def reply_to_client(design_id: str, data: dict = Body(...), user: User = Depends(signed_in)):
    _load_owned(design_id, user)
    try:
        feedback.add_comment(STORAGE_DIR / design_id, "designer", "", data.get("text"))
    except feedback.FeedbackError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return feedback.load(STORAGE_DIR / design_id)


@app.post("/designs/{design_id}/feedback/reopen")
def reopen_approval(design_id: str, user: User = Depends(signed_in)):
    """Take an approval back, so the client can choose again."""
    _load_owned(design_id, user)
    contracts.withdraw(STORAGE_DIR / design_id)
    feedback.reopen(STORAGE_DIR / design_id)
    return feedback.load(STORAGE_DIR / design_id)


@app.get("/designs/{design_id}/versions")
def design_versions(design_id: str, user: User = Depends(signed_in)):
    """Every version made from the same photo (the options and each change to them), oldest first, so the
    designer can compare them or go back to an earlier one. Going back just means opening it and carrying on."""
    record = _load_owned(design_id, user)
    ids = [row["id"] for row in accounts.batch_all(record.get("batch_id") or "", user.id)]
    cursor, steps = record, 0
    while cursor.get("parent_id") and steps < 50:  # designs made before batches were recorded: follow the chain up
        steps += 1
        ids.append(cursor["parent_id"])
        try:
            cursor = _load_owned(cursor["parent_id"], user)
        except HTTPException:
            break
    versions = []
    for version_id in dict.fromkeys([*ids, design_id]):
        try:
            item = _load_owned(version_id, user)
        except HTTPException:
            continue
        item.pop("prompt", None)
        item.pop("owner_id", None)
        versions.append(item)
    versions.sort(key=lambda v: v.get("created_at", 0))
    return {"versions": versions}


@app.get("/designs/{design_id}/moodboard")
async def moodboard(design_id: str, user: User = Depends(signed_in)):
    """A one-page PDF mood board: the design, its colours and its key pieces. Made locally, so it's free."""
    record = _load_owned(design_id, user)
    picture = load_image((STORAGE_DIR / design_id / "design.png").read_bytes(), max_side=2048)
    try:
        style_name = get_style(record["mode"], record["style"]).name
    except StyleNotFound:
        style_name = record["style"].replace("_", " ")
    title = f"{style_name} {record['room']}" if record["mode"] == "interior" else style_name
    items_path = STORAGE_DIR / design_id / "items.json"
    items = []
    if items_path.exists():
        for it in json.loads(items_path.read_text(encoding="utf-8")).get("items", []):
            qty = int(it.get("quantity") or 1)
            items.append(f"{it.get('name', '')}" + (f" x{qty}" if qty > 1 else ""))
    studio_id = _design_studio(user.id, design_id)
    studio = _studio(user.id, studio_id)
    logo_path = _studio_dir(user.id, studio_id) / "logo.png"
    logo = load_image(logo_path.read_bytes(), max_side=600) if logo_path.exists() else None
    palette = record.get("palette", "")
    pdf = await run_in_threadpool(
        render_moodboard, picture, title[:1].upper() + title[1:], "" if palette == "Auto colours" else palette.split(":")[0][:60],
        palette_from_text(palette, colour_name), items, studio.business_name, studio.brand_colour, logo,
        " | ".join(x for x in (studio.website, studio.email, studio.phone, studio.footer_note) if x),
    )
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="moodboard-{design_id[:8]}.pdf"'})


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
async def reveal_reel(design_id: str, refresh: bool = False, user: User = Depends(signed_in)):
    """Vertical before/after video for Instagram, TikTok and WhatsApp. Made locally, no model cost."""
    record = _load_owned(design_id, user)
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


def _run_walkthrough(
    design_id: str, record: dict, provider: VideoProvider, user_id: str = "", cost: int = 0, seconds: int | None = None
) -> None:
    _write_status(design_id, status="running", clip_seconds=seconds)
    try:
        image = load_image((STORAGE_DIR / design_id / "design.png").read_bytes())
        result = make_walkthrough(image, record["mode"], record["room"], provider, seconds)
        (STORAGE_DIR / design_id / "walkthrough.mp4").write_bytes(result.video)
        _write_status(
            design_id,
            status="done",
            video_url=f"/files/{design_id}/walkthrough.mp4",
            provider=result.provider,
            seconds=result.seconds,
            clip_seconds=seconds,
        )
    except Exception as exc:  # report every failure to the user, keep details in the log
        log.exception("Walkthrough failed for %s: %s", design_id, exc)
        if user_id and cost:
            accounts.credit(user_id, cost, "refund", design_id)
        _write_status(
            design_id, status="failed", clip_seconds=seconds,
            error="The walkthrough could not be made. Your credits have been refunded. Please try again.",
        )


@app.post("/designs/{design_id}/walkthrough", status_code=202)
def start_walkthrough(
    design_id: str,
    background: BackgroundTasks,
    refresh: bool = False,
    seconds: int | None = None,
    provider: VideoProvider = Depends(get_video_provider),
    user: User = Depends(signed_in),
):
    """Start a walkthrough video. Poll GET on the same path until status is done or failed.
    `seconds` picks the clip length from the allowed options; the price scales with it."""
    if seconds is None:
        seconds = accounts.WALKTHROUGH_DEFAULT_SECONDS
    if seconds not in accounts.WALKTHROUGH_SECONDS:
        allowed = ", ".join(str(s) for s in accounts.WALKTHROUGH_SECONDS)
        raise HTTPException(422, f"Choose a length of {allowed} seconds.")
    record = _load_owned(design_id, user)
    current = _read_status(design_id)
    if current["status"] in {"queued", "running"}:
        return current
    if current["status"] == "done" and not refresh:
        return current
    cost = accounts.walkthrough_cost(seconds)
    _charge(user, cost, "walkthrough", design_id)
    status = _write_status(design_id, status="queued", clip_seconds=seconds)
    background.add_task(_run_walkthrough, design_id, record, provider, user.id, cost, seconds)
    return status


@app.get("/designs/{design_id}/walkthrough")
def walkthrough_status(design_id: str, user: User = Depends(signed_in)):
    _load_owned(design_id, user)
    return _read_status(design_id)


@app.get("/designs/{design_id}")
def get_design(design_id: str, user: User = Depends(signed_in)):
    record = _load_owned(design_id, user)
    record.pop("owner_id", None)
    record.pop("prompt", None)  # internal prompt wording stays server-side
    return record


# ---------- buying credits (Stripe for GBP, Paystack for NGN) ----------

from app.billing import build_router as _billing_router  # noqa: E402

app.include_router(_billing_router(signed_in=signed_in))


# ---------- floor plans to 3D (decision 003) ----------
from app.floorplans import build_router as _floorplans_router  # noqa: E402

app.include_router(
    _floorplans_router(
        signed_in=signed_in, charge=_charge, storage_dir=STORAGE_DIR, router_dependency=get_router,
        save_design=lambda result, user, batch_id: _save(result, user, batch_id=batch_id),
        studio_for=lambda owner_id, plan_id: _studio(owner_id, _plan_studio(owner_id, plan_id)),
    )
)


# ---------- projects: one studio, with floor plans and photo designs ----------


def _project_error(exc: projects.ProjectError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


def _project_body(owner_id: str, project: dict, full: bool = False) -> dict:
    studio = _studio_body(owner_id, _existing(owner_id, project))
    body = {**{k: project[k] for k in ("id", "name", "status", "created_at", "updated_at")},
            "studio": {"id": studio["id"], "name": studio["label"] or studio["business_name"]}}
    designs, plans = [], []
    wanted = list(project["designs"])
    for plan_id in project["plans"]:
        record = _read_json(STORAGE_DIR / "floorplans" / plan_id / "plan.json")
        if not record or record.get("owner_id") != owner_id:
            continue
        layout = record.get("layout") or {}
        plans.append({"id": plan_id, "name": record.get("name") or "Floor plan",
                      "image_url": f"/files/floorplans/{plan_id}/plan.png", "room_count": len(layout.get("rooms", []))})
        wanted += [d.get("id") for p in record.get("photos", []) for d in p.get("designs", [])]
    for design_id in dict.fromkeys(wanted):
        record = _read_json(STORAGE_DIR / str(design_id) / "design.json")
        if record and record.get("owner_id") == owner_id:
            designs.append({k: record.get(k) for k in ("id", "image_url", "mode", "style", "room", "palette", "created_at")})
    body["design_count"], body["plan_count"] = len(designs), len(plans)
    body["cover_url"] = designs[-1]["image_url"] if designs else plans[-1]["image_url"] if plans else None
    if full:
        body["designs"] = sorted(designs, key=lambda d: d["created_at"] or 0, reverse=True)
        body["plans"] = plans
    return body


def _check_studio(owner_id: str, studio_id: str) -> str:
    if studio_id not in _studio_ids(owner_id):
        raise HTTPException(422, "Choose one of your studios.")
    return studio_id


@app.get("/projects")
def my_projects(user: User = Depends(signed_in)):
    rows = projects.load(_owner_dir(user.id))
    return {"projects": [_project_body(user.id, p) for p in sorted(rows, key=lambda p: p["updated_at"], reverse=True)]}


@app.post("/projects", status_code=201)
def new_project(data: dict = Body(...), user: User = Depends(signed_in)):
    studio_id = _check_studio(user.id, str(data.get("studio_id") or projects.DEFAULT_STUDIO))
    try:
        project = projects.create(_owner_dir(user.id), data.get("name"), studio_id)
    except projects.ProjectError as exc:
        raise _project_error(exc) from exc
    return _project_body(user.id, project, full=True)


@app.get("/projects/containing")
def containing_project(design: str | None = None, plan: str | None = None, user: User = Depends(signed_in)):
    """The project a design or floor plan belongs to, if any."""
    folder = _owner_dir(user.id)
    found = None
    if design:
        _load_owned(design, user)
        found = projects.for_design(folder, STORAGE_DIR, design)
    elif plan:
        found = projects.for_plan(folder, plan)
    return {"project": _project_body(user.id, found) if found else None}


@app.get("/projects/{project_id}")
def get_project(project_id: str, user: User = Depends(signed_in)):
    try:
        project = projects.find(projects.load(_owner_dir(user.id)), project_id)
    except projects.ProjectError as exc:
        raise _project_error(exc) from exc
    return _project_body(user.id, project, full=True)


@app.patch("/projects/{project_id}")
def change_project(project_id: str, data: dict = Body(...), user: User = Depends(signed_in)):
    studio_id = _check_studio(user.id, str(data["studio_id"])) if data.get("studio_id") else None
    try:
        project = projects.update(_owner_dir(user.id), project_id, name=data.get("name"),
                                  studio_id=studio_id, status=data.get("status"))
    except projects.ProjectError as exc:
        raise _project_error(exc) from exc
    return _project_body(user.id, project, full=True)


@app.post("/projects/{project_id}/items")
def add_to_project(project_id: str, data: dict = Body(...), user: User = Depends(signed_in)):
    design_id, plan_id = str(data.get("design_id") or ""), str(data.get("plan_id") or "")
    if design_id:
        _load_owned(design_id, user)
        kind, item = "designs", design_id
    else:
        record = _read_json(STORAGE_DIR / "floorplans" / plan_id / "plan.json") if re.fullmatch(r"[a-f0-9]{32}", plan_id) else None
        if not record or record.get("owner_id") != user.id:
            raise HTTPException(404, "Floor plan not found.")
        kind, item = "plans", plan_id
    try:
        project = projects.add(_owner_dir(user.id), project_id, kind, item)
    except projects.ProjectError as exc:
        raise _project_error(exc) from exc
    return _project_body(user.id, project, full=True)


@app.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, user: User = Depends(signed_in)):
    """Removes the project only. Its designs and floor plans stay."""
    try:
        projects.delete(_owner_dir(user.id), project_id)
    except projects.ProjectError as exc:
        raise _project_error(exc) from exc


# ---------- your own data: download it, or delete your account ----------


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _my_folders(user_id: str) -> tuple[list[tuple[Path, dict]], list[tuple[Path, dict]]]:
    """The design folders and floor plan folders this person owns, each with its record."""
    designs, plans = [], []
    for child in STORAGE_DIR.iterdir():
        if child.is_dir() and DESIGN_ID.match(child.name):
            record = _read_json(child / "design.json")
            if record and record.get("owner_id") == user_id:
                designs.append((child, record))
    plans_root = STORAGE_DIR / "floorplans"
    if plans_root.is_dir():
        for child in plans_root.iterdir():
            record = child.is_dir() and _read_json(child / "plan.json")
            if record and record.get("owner_id") == user_id:
                plans.append((child, record))
    return designs, plans


def _studio_folder(owner_id: str) -> Path:
    return STUDIOS_DIR / (re.sub(r"[^A-Za-z0-9_-]", "", owner_id)[:64] or "unknown")


@app.get("/me/export")
def export_my_data(user: User = Depends(own_signed_in)):
    """Everything we hold about you, as one JSON file: account, credit history, orders, designs with their
    quotes, floor plans and studio settings. Images are listed by link and stay available while the account exists."""
    designs, plans = _my_folders(user.id)
    body = accounts.export_user(user.id)
    body["exported_at"] = time.time()
    body["design_records"] = [
        {**{k: v for k, v in record.items() if k not in ("owner_id", "prompt")}, "quote": _read_json(folder / "quote.json"),
         "signed_agreements": contracts.history(folder)}
        for folder, record in designs
    ]
    body["floor_plans"] = [
        {**{k: v for k, v in record.items() if k != "owner_id"}, "image_url": f"/files/floorplans/{folder.name}/plan.png"}
        for folder, record in plans
    ]
    studio = _read_json(_studio_folder(user.id) / "studio.json")
    body["studio"] = studio
    body["other_studios"] = [_read_json(f / "studio.json") for f in (_studio_folder(user.id) / "more").glob("*")]
    body["projects"] = _read_json(_studio_folder(user.id) / "projects.json") or []
    body["fashion_profiles"] = fashion.export_owner(user.id)
    return JSONResponse(body, headers={"Content-Disposition": 'attachment; filename="9gear-atelier-my-data.json"'})


def _remove_sign_in(user_id: str) -> bool:
    """Delete the person's sign-in from Supabase, if this server has the admin key for it."""
    url, key = os.getenv("SUPABASE_URL", "").rstrip("/"), os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key or not re.fullmatch(r"[0-9A-Fa-f-]{36}", user_id):
        return False
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        f"{url}/auth/v1/admin/users/{user_id}", method="DELETE", headers={"apikey": key, "Authorization": f"Bearer {key}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return True
    except (urllib.error.URLError, OSError) as exc:
        log.warning("Could not remove sign-in for a deleted account: %s", exc)
        return False


@app.delete("/me")
def delete_my_account(data: dict = Body(default_factory=dict), user: User = Depends(own_signed_in)):
    """Delete this account's designs, floor plans, photos, studio settings and email. Payment records are kept
    (without the email) because they have to be. Send {"confirm": "DELETE"}."""
    if str(data.get("confirm") or "").strip().upper() != "DELETE":
        raise HTTPException(422, 'To delete your account, confirm by sending {"confirm": "DELETE"}.')
    designs, plans = _my_folders(user.id)
    for folder, _ in designs + plans:
        shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(_studio_folder(user.id), ignore_errors=True)
    fashion_removed = fashion.erase_owner(user.id)
    accounts.erase_user(user.id)
    log.info("Deleted account %s: %d designs, %d floor plans", user.id, len(designs), len(plans))
    return {
        "deleted": True,
        "designs_removed": len(designs),
        "floor_plans_removed": len(plans),
        "fashion_profiles_removed": fashion_removed,
        "sign_in_removed": _remove_sign_in(user.id),
        "note": "Payment records are kept for accounting, without your email address.",
    }


# ---------- teams ----------


def _team_body(person: User) -> dict:
    """What the Team section on the Account page shows, from the point of view of this person."""
    if person.member_id:
        owner = accounts.find_user(person.id)
        return {"role": "member", "owner_email": (owner or {}).get("email", ""), "members": [], "invites": [], "max": accounts.TEAM_MAX}
    team = accounts.team_of(person.id)
    return {"role": "owner" if team["members"] else "none", "owner_email": "", **team}


@app.get("/team")
def my_team(user: User = Depends(signed_in)):
    return _team_body(user)


@app.post("/team/invites", status_code=201)
def invite_to_team(user: User = Depends(signed_in)):
    """A code to give a colleague. They enter it on their Account page to join this studio. Valid for 7 days."""
    if user.member_id:
        raise HTTPException(403, "Only the studio owner can invite people.")
    try:
        code = accounts.create_invite(user.id)
    except accounts.TeamError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return {"code": code, **_team_body(user)}


@app.delete("/team/invites/{code}")
def cancel_invite(code: str, user: User = Depends(signed_in)):
    if user.member_id:
        raise HTTPException(403, "Only the studio owner can cancel invites.")
    accounts.revoke_invite(user.id, code)
    return _team_body(user)


@app.post("/team/join")
def join_team(data: dict = Body(...), person: User = Depends(own_signed_in)):
    """Join a studio with an invite code. You then work on that studio's designs, plans and credits."""
    try:
        accounts.redeem_invite(str(data.get("code") or ""), person.id)
    except accounts.TeamError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return _team_body(signed_in(person))


@app.delete("/team/members/{member_id}")
def remove_team_member(member_id: str, user: User = Depends(signed_in)):
    if user.member_id:
        raise HTTPException(403, "Only the studio owner can remove people.")
    if not accounts.remove_member(user.id, member_id):
        raise HTTPException(404, "That person isn't on your team.")
    return _team_body(user)


@app.post("/team/leave")
def leave_team(person: User = Depends(own_signed_in)):
    """Leave the studio you joined. You go back to your own designs and credits."""
    owner = accounts.workspace_of(person.id)
    if owner == person.id:
        raise HTTPException(409, "You're not a member of another studio's team.")
    accounts.remove_member(owner, person.id)
    return _team_body(person)


# ---------- referrals ----------


@app.get("/referral")
def referral(user: User = Depends(signed_in)):
    return accounts.referral_status(user.id)


@app.post("/referral/redeem")
def redeem_referral(data: dict = Body(...), user: User = Depends(signed_in)):
    """Enter a friend's code. When you first buy credits, you both get a bonus."""
    try:
        accounts.redeem_referral(str(data.get("code") or ""), user.id)
    except accounts.ReferralError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return accounts.referral_status(user.id)
