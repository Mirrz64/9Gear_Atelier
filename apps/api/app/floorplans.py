"""Floor plans: read a plan image into rooms, let the user confirm them, and keep them for 3D.

Reading a plan is a paid AI call, charged up front and refunded on failure like the others.
Confirming or editing the layout afterwards is free. See docs/decisions/003.

Mounted from main.py with:
    app.include_router(build_router(signed_in=signed_in, charge=_charge, storage_dir=STORAGE_DIR))
"""

import json
import os
import re
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from atelier_engine import (
    AllProvidersFailed, Analyst, FloorplanError, InvalidImage, InvalidQuote, InvalidPalette, InvalidRoomType, ModelRouter,
    InvalidVariations, NoProvidersConfigured, ProviderError, ProviderNotConfigured, StyleNotFound, check_layout,
    check_room, check_variations, clean_layout, door_openings, parse_extras, InvalidExtras, plan_event_room, EVENT_ARRANGEMENTS, draft_quote, finalise_quote, door_spots, furnish_from_design, furnish_room, generate_designs, load_image, palette_instruction, read_floorplan, render_topdown, style_room, validate_request,
    TOUR_MAX_STOPS, TourError, TourStop, render_tour,
)
from atelier_engine.providers import OpenAIAnalyst

from app import accounts

COST_KEY = "floorplan"
accounts.COSTS.setdefault(COST_KEY, int(os.getenv("ATELIER_CREDITS_FLOORPLAN", "5")))
FURNISH_KEY = "furnish_room"
accounts.COSTS.setdefault(FURNISH_KEY, int(os.getenv("ATELIER_CREDITS_FURNISH", "4")))
PLACE_KEY = "place_from_design"
accounts.COSTS.setdefault(PLACE_KEY, int(os.getenv("ATELIER_CREDITS_PLACE", "3")))
TOPDOWN_KEY = "topdown_render"
accounts.COSTS.setdefault(TOPDOWN_KEY, int(os.getenv("ATELIER_CREDITS_TOPDOWN", "3")))

MAX_UPLOAD = 15 * 1024 * 1024
MAX_PHOTOS = 60
DESIGN_KEY = "design_option"
_ROOM_PHRASE = {
    "living": "living room", "bedroom": "bedroom", "kitchen": "kitchen", "bathroom": "bathroom",
    "circulation": "hallway", "storage": "storage room", "garage": "garage", "outdoor": "outdoor space",
}


def room_phrase(room) -> str:
    """What to call a plan room in a design prompt: its own name when that is plain words ("Kitchen Diner"),
    otherwise a phrase for its kind."""
    name = re.sub(r"[^A-Za-z '\-]+", " ", room.name or "")
    name = re.sub(r"\s+", " ", name).strip()
    return name[:40] if len(name) >= 3 else _ROOM_PHRASE.get(room.kind, "room")


def room_context(room) -> str:
    return (
        f"This photo shows the {room.name or 'room'} of a home, which measures about {room.w:.1f} m by {room.d:.1f} m. "
        "Keep the room's walls, windows, doors, floor area and the camera angle exactly as in the photo, and "
        "furnish and style the room to fit that size."
    )
_ID = re.compile(r"^[a-f0-9]{32}$")


@lru_cache(maxsize=1)
def _analyst_from_env() -> Analyst:
    # Plans have small print, so this can point at a stronger model than the decor list uses.
    return OpenAIAnalyst(model=os.getenv("OPENAI_FLOORPLAN_MODEL") or None)


def get_plan_analyst() -> Analyst:
    try:
        return _analyst_from_env()
    except ProviderNotConfigured as exc:
        raise HTTPException(503, f"No vision provider configured: {exc}") from exc


@lru_cache(maxsize=1)
def _image_router_from_env() -> ModelRouter:
    return ModelRouter.from_env()


def get_image_router() -> ModelRouter:
    try:
        return _image_router_from_env()
    except NoProvidersConfigured as exc:
        raise HTTPException(503, f"No image providers configured: {exc}") from exc


def build_router(
    *,
    signed_in: Callable,
    charge: Callable,
    storage_dir: Path,
    analyst_dependency: Callable = get_plan_analyst,
    router_dependency: Callable = get_image_router,
    save_design: Callable | None = None,
    studio_for: Callable | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/floorplans", tags=["floor plans"])
    plans_dir = Path(storage_dir) / "floorplans"
    plans_dir.mkdir(parents=True, exist_ok=True)

    def _path(plan_id: str) -> Path:
        return plans_dir / plan_id / "plan.json"

    def _write(record: dict) -> None:
        _path(record["id"]).write_text(json.dumps(record, indent=2), encoding="utf-8")

    def _public(record: dict) -> dict:
        body = {k: v for k, v in record.items() if k != "owner_id"}
        body["image_url"] = f"/files/floorplans/{record['id']}/plan.png"
        body["photos"] = [
            {**p, "url": f"/files/floorplans/{record['id']}/photo-{p['id']}.png"} for p in record.get("photos", [])
        ]
        return body

    def _load_owned(plan_id: str, user) -> dict:
        if not _ID.match(plan_id) or not _path(plan_id).exists():
            raise HTTPException(404, "Floor plan not found.")
        record = json.loads(_path(plan_id).read_text(encoding="utf-8"))
        if record.get("owner_id") != user.id:
            raise HTTPException(404, "Floor plan not found.")  # don't reveal other people's plans
        return record

    @router.post("")
    async def upload_floorplan(
        image: UploadFile = File(..., description="A floor plan, PNG or JPEG"),
        name: str = Form("", description="Optional name, e.g. the property address"),
        hint: str = Form("", description="Optional: one size you know, e.g. 'the lounge is 5 m wide', for plans with no printed sizes"),
        analyst: Analyst = Depends(analyst_dependency),
        user=Depends(signed_in),
    ):
        data = await image.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Floor plans must be under 15 MB.")
        try:
            # plans have small print, so keep more detail than the 1536px used for room photos
            plan_image = load_image(data, max_side=2000)
        except InvalidImage as exc:
            raise HTTPException(422, "That file isn't a readable image. Upload a PNG or JPEG of the plan.") from exc

        plan_id = uuid.uuid4().hex
        cost = accounts.COSTS[COST_KEY]
        charge(user, cost, COST_KEY, plan_id)
        try:
            layout = await run_in_threadpool(read_floorplan, plan_image, analyst, hint)
        except Exception as exc:
            accounts.credit(user.id, cost, "refund", plan_id)
            if isinstance(exc, FloorplanError):
                raise HTTPException(
                    502, f"{exc} Try a clearer image of the plan. Your credits have been refunded."
                ) from exc
            if isinstance(exc, ProviderError):
                raise HTTPException(502, "The plan could not be read. Your credits have been refunded.") from exc
            raise

        folder = plans_dir / plan_id
        folder.mkdir(parents=True, exist_ok=True)
        plan_image.convert("RGB").save(folder / "plan.png", format="PNG")
        now = time.time()
        record = {
            "id": plan_id,
            "owner_id": user.id,
            "name": re.sub(r"\s+", " ", name).strip()[:80] or "Untitled floor plan",
            "created_at": now,
            "updated_at": now,
            "confirmed": False,
            "layout": layout.to_dict(),
        }
        _write(record)
        return _public(record)

    @router.get("")
    def list_floorplans(user=Depends(signed_in)):
        plans = []
        for path in plans_dir.glob("*/plan.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if record.get("owner_id") == user.id:
                body = _public(record)
                body["room_count"] = len(record["layout"]["rooms"])
                body.pop("layout")
                plans.append(body)
        plans.sort(key=lambda p: p["created_at"], reverse=True)
        return {"floorplans": plans}

    @router.get("/{plan_id}")
    def get_floorplan(plan_id: str, user=Depends(signed_in)):
        return _public(_load_owned(plan_id, user))

    @router.put("/{plan_id}")
    def save_floorplan(plan_id: str, data: dict = Body(...), user=Depends(signed_in)):
        """Save the user's checked layout. Saving marks it confirmed; it's free."""
        record = _load_owned(plan_id, user)
        if "layout" in data:
            try:
                record["layout"] = clean_layout(data["layout"]).to_dict()
            except FloorplanError as exc:
                raise HTTPException(422, f"{exc} Add at least one room before saving.") from exc
            record["confirmed"] = True
        if isinstance(data.get("name"), str) and data["name"].strip():
            record["name"] = re.sub(r"\s+", " ", data["name"]).strip()[:80]
        record["updated_at"] = time.time()
        _write(record)
        return _public(record)

    @router.post("/{plan_id}/rooms/{room_id}/furnish")
    async def furnish(
        plan_id: str,
        room_id: str,
        data: dict = Body(default_factory=dict),
        analyst: Analyst = Depends(analyst_dependency),
        user=Depends(signed_in),
    ):
        """Suggest furniture for one room of a plan. The suggestion is checked against the layout rules and
        retried when it fails, so one call can use several model calls but is charged once. The result is
        saved as a draft the person can edit; whatever problems remain are returned so they can be fixed."""
        record = _load_owned(plan_id, user)
        layout = clean_layout(record["layout"])
        if room_id not in {r.id for r in layout.rooms}:
            raise HTTPException(404, "Room not found in this plan.")
        style = re.sub(r"\s+", " ", str(data.get("style") or "")).strip()[:80] or "modern"

        cost = accounts.COSTS[FURNISH_KEY]
        ref = f"{plan_id}:{room_id}"
        charge(user, cost, FURNISH_KEY, ref)
        try:
            result = await run_in_threadpool(furnish_room, layout, room_id, style, analyst)
        except Exception as exc:
            accounts.credit(user.id, cost, "refund", ref)
            if isinstance(exc, FloorplanError):
                raise HTTPException(502, f"{exc} Your credits have been refunded.") from exc
            if isinstance(exc, ProviderError):
                raise HTTPException(502, "The furniture could not be suggested. Your credits have been refunded.") from exc
            raise

        record["layout"] = result.layout.to_dict()
        record["updated_at"] = time.time()
        _write(record)
        body = _public(record)
        body["issues"] = [vars(i) for i in check_layout(result.layout) if i.piece is None
                          or any(f.id == i.piece and f.room == room_id for f in result.layout.furniture)]
        body["attempts"] = result.attempts
        return body

    def _photo(record: dict, photo_id: str) -> dict:
        for p in record.get("photos", []):
            if p["id"] == photo_id:
                return p
        raise HTTPException(404, "Photo not found in this plan.")

    @router.post("/{plan_id}/rooms/{room_id}/photos", status_code=201)
    async def add_photo(
        plan_id: str,
        room_id: str,
        image: UploadFile = File(..., description="A photo of this room"),
        user=Depends(signed_in),
    ):
        """Attach a photo to one of the plan's rooms. Free. Returns the whole plan."""
        record = _load_owned(plan_id, user)
        _room_of(clean_layout(record["layout"]), room_id)
        if len(record.get("photos", [])) >= MAX_PHOTOS:
            raise HTTPException(400, f"A plan can hold {MAX_PHOTOS} room photos. Remove some first.")
        data = await image.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, f"Image is larger than {MAX_UPLOAD // (1024 * 1024)} MB")
        try:
            photo_image = load_image(data)
        except InvalidImage as exc:
            raise HTTPException(422, str(exc)) from exc
        photo_id = uuid.uuid4().hex
        photo_image.convert("RGB").save(plans_dir / plan_id / f"photo-{photo_id}.png", format="PNG")
        record.setdefault("photos", []).append(
            {"id": photo_id, "room": room_id, "created_at": time.time(), "designs": []}
        )
        _write(record)
        return _public(record)

    @router.delete("/{plan_id}/photos/{photo_id}")
    async def remove_photo(plan_id: str, photo_id: str, user=Depends(signed_in)):
        record = _load_owned(plan_id, user)
        _photo(record, photo_id)
        record["photos"] = [p for p in record["photos"] if p["id"] != photo_id]
        (plans_dir / plan_id / f"photo-{photo_id}.png").unlink(missing_ok=True)
        _write(record)
        return _public(record)

    @router.post("/{plan_id}/photos/{photo_id}/design")
    async def design_photo(
        plan_id: str,
        photo_id: str,
        data: dict = Body(...),
        image_router: ModelRouter = Depends(router_dependency),
        user=Depends(signed_in),
    ):
        """Design the room in a photo, using what the plan knows about the room (its type and size).
        Options are saved as normal designs (so they show in Projects) and linked to the photo here."""
        if save_design is None:
            raise HTTPException(503, "Designing from a plan is not set up on this server.")
        record = _load_owned(plan_id, user)
        photo = _photo(record, photo_id)
        layout = clean_layout(record["layout"])
        room = next((r for r in layout.rooms if r.id == photo["room"]), None)
        if room is None:
            raise HTTPException(409, "This photo's room is no longer in the plan. Remove the photo or add the room back.")
        mode, style = str(data.get("mode") or "interior"), str(data.get("style") or "")
        palette, colours = str(data.get("palette") or "auto"), data.get("colours") or ""
        try:
            variations = check_variations(int(data.get("variations") or 2))
            phrase = validate_request(mode, style, room_phrase(room))
            palette_instruction(palette, colours)
            extras = parse_extras(data.get("extras") or "", mode)
        except (StyleNotFound, InvalidRoomType, InvalidPalette, InvalidVariations, InvalidExtras, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

        batch_id = uuid.uuid4().hex
        cost = accounts.COSTS[DESIGN_KEY] * variations
        charge(user, cost, "design", batch_id)
        source = (plans_dir / plan_id / f"photo-{photo_id}.png").read_bytes()
        try:
            batch = await run_in_threadpool(
                generate_designs, source, mode, style, phrase, image_router, variations, palette, colours,
                room_context(room), extras,
            )
        except AllProvidersFailed as exc:
            accounts.credit(user.id, cost, "refund", batch_id)
            raise HTTPException(502, "The design could not be generated. Your credits have been refunded.") from exc
        except Exception:
            accounts.credit(user.id, cost, "refund", batch_id)
            raise
        failed = variations - len(batch.designs)
        if failed:
            accounts.credit(user.id, accounts.COSTS[DESIGN_KEY] * failed, "refund", batch_id)

        for result in batch.designs:
            saved = save_design(result, user, batch_id)
            photo["designs"].append({k: saved.get(k) for k in (
                "id", "image_url", "original_url", "mode", "style", "variant", "palette", "created_at")})
        record["updated_at"] = time.time()
        _write(record)
        body = _public(record)
        body["failed"] = failed
        return body

    @router.post("/{plan_id}/rooms/{room_id}/event-layout")
    async def event_layout(plan_id: str, room_id: str, data: dict = Body(...), user=Depends(signed_in)):
        """Lay the hall out for a number of guests (round tables, banquet tables, theatre rows or church pews).
        This is plain geometry, so it is free and instant. It replaces the furniture in that room."""
        record = _load_owned(plan_id, user)
        layout = clean_layout(record["layout"])
        _room_of(layout, room_id)
        arrangement = str(data.get("arrangement") or "rounds")
        try:
            guests, seats = int(data.get("guests") or 0), int(data.get("seats") or 10)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, "Guests and seats must be whole numbers.") from exc
        if guests < 1:
            raise HTTPException(422, "Enter how many guests to seat.")
        if arrangement not in EVENT_ARRANGEMENTS:
            raise HTTPException(422, f"Choose one of: {', '.join(EVENT_ARRANGEMENTS)}.")
        plan = plan_event_room(layout, room_id, guests, arrangement, seats, bool(data.get("stage", True)))
        record["layout"] = plan.layout.to_dict()
        record["updated_at"] = time.time()
        _write(record)
        body = _public(record)
        body["seated"], body["guests"], body["notes"] = plan.seated, plan.guests, plan.notes
        body["issues"] = [vars(i) for i in check_room(plan.layout, room_id)]
        return body

    @router.post("/{plan_id}/photos/{photo_id}/designs/{design_id}/place")
    async def place_from_design(
        plan_id: str,
        photo_id: str,
        design_id: str,
        analyst: Analyst = Depends(analyst_dependency),
        user=Depends(signed_in),
    ):
        """Read a finished design of a room and place its furniture on the plan, so the plan matches the design.
        The pieces are estimates from a picture; they replace the furniture in that room and can be dragged
        to the exact spot afterwards."""
        record = _load_owned(plan_id, user)
        photo = _photo(record, photo_id)
        design = next((d for d in photo.get("designs", []) if d.get("id") == design_id), None)
        if design is None:
            raise HTTPException(404, "Design not found for this photo.")
        layout = clean_layout(record["layout"])
        room_id = photo["room"]
        if room_id not in {r.id for r in layout.rooms}:
            raise HTTPException(409, "This photo's room is no longer in the plan.")
        path = (Path(storage_dir) / str(design.get("image_url", "")).removeprefix("/files/")).resolve()
        if not path.is_relative_to(Path(storage_dir).resolve()) or not path.is_file():
            raise HTTPException(404, "The design picture could not be found.")
        try:
            picture = load_image(path.read_bytes())
        except InvalidImage as exc:
            raise HTTPException(422, str(exc)) from exc

        cost = accounts.COSTS[PLACE_KEY]
        ref = f"{plan_id}:{design_id}"
        charge(user, cost, PLACE_KEY, ref)
        try:
            result = await run_in_threadpool(furnish_from_design, layout, room_id, picture, analyst)
        except Exception as exc:
            accounts.credit(user.id, cost, "refund", ref)
            if isinstance(exc, FloorplanError):
                raise HTTPException(502, f"{exc} Your credits have been refunded.") from exc
            if isinstance(exc, ProviderError):
                raise HTTPException(502, "The design could not be read. Your credits have been refunded.") from exc
            raise

        record["layout"] = result.layout.to_dict()
        record.setdefault("placed_from", {})[room_id] = {"photo": photo_id, "design": design_id}
        record["updated_at"] = time.time()
        _write(record)
        body = _public(record)
        body["issues"] = [vars(i) for i in check_layout(result.layout) if i.piece is None
                          or any(f.id == i.piece and f.room == room_id for f in result.layout.furniture)]
        body["attempts"] = result.attempts
        body["room"] = room_id
        return body

    # ---------- a tour video of the whole plan ----------

    TOUR_STALE_SECONDS = 15 * 60

    def _tour_path(plan_id: str) -> Path:
        return plans_dir / plan_id / "tour.json"

    def _tour_write(plan_id: str, **status) -> dict:
        body = {"plan_id": plan_id, "updated_at": time.time(), **status}
        _tour_path(plan_id).write_text(json.dumps(body, indent=2), encoding="utf-8")
        return body

    def _tour_status(plan_id: str) -> dict:
        path = _tour_path(plan_id)
        if not path.exists():
            return {"plan_id": plan_id, "status": "none"}
        body = json.loads(path.read_text(encoding="utf-8"))
        if body.get("status") in {"queued", "running"} and time.time() - body.get("updated_at", 0) > TOUR_STALE_SECONDS:
            body = _tour_write(plan_id, status="failed", error="The tour took too long. Try again.")
        if body.get("status") == "done":
            body["video_url"] = f"/files/floorplans/{plan_id}/tour.mp4"
        return body

    def _tour_sources(record: dict) -> list[dict]:
        """One entry per room that has a design: its walkthrough if one was made, else the latest design
        as a before/after reveal. Rooms in plan order; rooms with no design are left out."""
        layout = clean_layout(record["layout"])
        out: list[dict] = []
        for room in layout.rooms:
            def usable(d: dict) -> bool:
                folder = Path(storage_dir) / d["id"]
                return (folder / "walkthrough.mp4").exists() or (
                    (folder / "design.png").exists() and (folder / "original.png").exists()
                )

            designs = [
                d for photo in record.get("photos", []) if photo["room"] == room.id for d in photo.get("designs", [])
                if usable(d)
            ]
            if not designs:
                continue
            designs.sort(key=lambda d: d.get("created_at") or 0)
            walked = next((d for d in reversed(designs) if (Path(storage_dir) / d["id"] / "walkthrough.mp4").exists()), None)
            chosen = walked or designs[-1]
            out.append({
                "room": room.id, "name": room.name, "design_id": chosen["id"],
                "kind": "walkthrough" if walked else "reveal",
            })
        return out

    def _run_tour(plan_id: str, record: dict, sources: list[dict], title: str, subtitle: str, footer: str) -> None:
        _tour_write(plan_id, status="running", stops=sources)
        try:
            layout = clean_layout(record["layout"])
            stops = []
            for src in sources:
                folder = Path(storage_dir) / src["design_id"]
                if src["kind"] == "walkthrough":
                    stops.append(TourStop(src["room"], src["name"], clip=(folder / "walkthrough.mp4").read_bytes()))
                else:
                    original = folder / "original.png"
                    stops.append(TourStop(
                        src["room"], src["name"],
                        before=load_image(original.read_bytes(), max_side=1600),
                        after=load_image((folder / "design.png").read_bytes(), max_side=1600),
                    ))
            data = render_tour(layout, stops, title, subtitle, footer)
            (plans_dir / plan_id / "tour.mp4").write_bytes(data)
            _tour_write(plan_id, status="done", stops=sources)
        except Exception as exc:  # report every failure to the user, keep details in the log
            import logging

            logging.getLogger("atelier").exception("Tour failed for %s: %s", plan_id, exc)
            _tour_write(plan_id, status="failed", stops=sources, error="The tour video could not be made. Please try again.")

    @router.get("/{plan_id}/tour")
    def tour_status(plan_id: str, user=Depends(signed_in)):
        """What a tour would contain right now, and the state of the last one."""
        record = _load_owned(plan_id, user)
        return {**_tour_status(plan_id), "sources": _tour_sources(record), "max_rooms": TOUR_MAX_STOPS}

    @router.post("/{plan_id}/tour", status_code=202)
    async def make_tour(
        plan_id: str, background: BackgroundTasks, refresh: bool = False, user=Depends(signed_in)
    ):
        """Join the rooms' walkthroughs (or before/after reveals) into one video with the plan beside it.
        Free, because it only joins pictures and clips that already exist. Poll GET until done or failed."""
        record = _load_owned(plan_id, user)
        current = _tour_status(plan_id)

        def full(status: dict) -> dict:
            return {**status, "sources": _tour_sources(record), "max_rooms": TOUR_MAX_STOPS}

        if current["status"] in {"queued", "running"}:
            return full(current)
        if current["status"] == "done" and not refresh:
            return full(current)
        sources = _tour_sources(record)
        if len(sources) < 2:
            raise HTTPException(409, "Design at least two rooms first. A tour needs a design in each room it shows.")
        if len(sources) > TOUR_MAX_STOPS:
            raise HTTPException(400, f"A tour can hold {TOUR_MAX_STOPS} rooms. This plan has {len(sources)} with designs.")
        studio = studio_for(user.id, plan_id) if studio_for is not None else None
        brand = studio.business_name if studio and studio.business_name != "Your studio" else ""
        footer = f"{brand}  ·  Made with 9Gear Atelier" if brand else "Made with 9Gear Atelier"
        status = _tour_write(plan_id, status="queued", stops=sources)
        background.add_task(
            _run_tour, plan_id, record, sources, record.get("name") or "Home tour", brand or "Room tour", footer
        )
        return full(status)

    # ---------- a quote for the furniture on the plan ----------

    def _quote_path(plan_id: str) -> Path:
        return plans_dir / plan_id / "quote.json"

    def _need_studio():
        if studio_for is None:
            raise HTTPException(503, "Quotes are not set up on this server.")

    @router.post("/{plan_id}/quote")
    async def make_quote(plan_id: str, refresh: bool = False, user=Depends(signed_in)):
        """Price the furniture placed on the plan using the studio's price list. Free. One line per kind of piece
        in each room, with the room as the category, so the designer can edit it like any other quote."""
        _need_studio()
        record = _load_owned(plan_id, user)
        path = _quote_path(plan_id)
        if path.exists() and not refresh:
            return json.loads(path.read_text(encoding="utf-8"))
        layout = clean_layout(record["layout"])
        names = {r.id: r.name for r in layout.rooms}
        counts: dict[tuple[str, str], int] = {}
        for piece in layout.furniture:
            label = (piece.name or piece.type.replace("_", " ")).strip().capitalize()
            key = (names.get(piece.room, piece.room), label)
            counts[key] = counts.get(key, 0) + 1
        if not counts:
            raise HTTPException(409, "Place some furniture on the plan first, then build the quote.")
        items = [{"name": label, "category": room, "quantity": n} for (room, label), n in counts.items()]
        quote = {"plan_id": plan_id, **draft_quote(items, studio_for(user.id, plan_id)), "updated_at": time.time()}
        path.write_text(json.dumps(quote, indent=2), encoding="utf-8")
        return quote

    @router.get("/{plan_id}/quote")
    def get_quote(plan_id: str, user=Depends(signed_in)):
        _load_owned(plan_id, user)
        path = _quote_path(plan_id)
        if not path.exists():
            raise HTTPException(404, "No quote yet")
        return json.loads(path.read_text(encoding="utf-8"))

    @router.put("/{plan_id}/quote")
    def save_quote(plan_id: str, data: dict = Body(...), user=Depends(signed_in)):
        """Save an edited quote. Totals are always recalculated here, never taken from the browser."""
        _need_studio()
        _load_owned(plan_id, user)
        try:
            quote = finalise_quote(data, studio_for(user.id, plan_id).currency)
        except InvalidQuote as exc:
            raise HTTPException(422, str(exc)) from exc
        quote = {"plan_id": plan_id, **quote, "updated_at": time.time()}
        _quote_path(plan_id).write_text(json.dumps(quote, indent=2), encoding="utf-8")
        return quote

    @router.post("/{plan_id}/rooms/{room_id}/check")
    async def check(plan_id: str, room_id: str, data: dict = Body(default_factory=dict), user=Depends(signed_in)):
        """Check a room's furniture as the person has it on screen (saved or not). Free, saves nothing.
        Returns the problems plus where the doors and windows are, in the room's own coordinates."""
        _load_owned(plan_id, user)
        try:
            layout = clean_layout(data.get("layout") or {})
        except FloorplanError as exc:
            raise HTTPException(422, str(exc)) from exc
        room = _room_of(layout, room_id)
        return {
            "issues": [vars(i) for i in check_room(layout, room_id)],
            "doors": [{"index": i, "wall": w, "offset": o, "width": wd} for i, w, o, wd in door_openings(layout, room)],
            "windows": [{"index": i, "wall": w.wall, "offset": w.offset, "width": w.width}
                        for i, w in enumerate(layout.windows) if w.room == room_id],
        }

    def _room_of(layout, room_id: str):
        for room in layout.rooms:
            if room.id == room_id:
                return room
        raise HTTPException(404, "Room not found in this plan.")

    def _stamped(url: str, path: Path) -> str:
        return f"{url}?v={int(path.stat().st_mtime)}"  # so the browser shows the new picture after a redraw

    @router.post("/{plan_id}/rooms/{room_id}/sketch")
    def draw_sketch(plan_id: str, room_id: str, user=Depends(signed_in)):
        """Draw the room from above exactly as the saved layout says. Free, and no AI is involved."""
        record = _load_owned(plan_id, user)
        layout = clean_layout(record["layout"])
        _room_of(layout, room_id)
        path = plans_dir / plan_id / f"sketch-{room_id}.png"
        render_topdown(layout, room_id).save(path, format="PNG")
        return {"sketch_url": _stamped(f"/files/floorplans/{plan_id}/sketch-{room_id}.png", path)}

    @router.post("/{plan_id}/rooms/{room_id}/render")
    async def render_room(
        plan_id: str,
        room_id: str,
        data: dict = Body(...),
        image_router: ModelRouter = Depends(router_dependency),
        user=Depends(signed_in),
    ):
        """Dress the drawn room in a style with the image model. The layout is kept by instruction only,
        so the plain drawing comes back too, to compare against. Charged up front, refunded on failure."""
        record = _load_owned(plan_id, user)
        layout = clean_layout(record["layout"])
        _room_of(layout, room_id)
        mode, style = str(data.get("mode") or "interior"), str(data.get("style") or "")
        palette, colours = str(data.get("palette") or "auto"), data.get("colours") or ""
        try:  # check every choice before spending anything
            validate_request(mode, style, "room")
            palette_instruction(palette, colours)
        except (StyleNotFound, InvalidRoomType, InvalidPalette) as exc:
            raise HTTPException(422, str(exc)) from exc

        reference = None
        chosen = (record.get("placed_from") or {}).get(room_id)
        if chosen:  # the room has a design in use: draw the top view from it, in its style
            designs = [d for p in record.get("photos", []) for d in p.get("designs", [])]
            used = next((d for d in designs if d.get("id") == chosen.get("design")), None)
            if used:
                path = (Path(storage_dir) / str(used.get("image_url", "")).removeprefix("/files/")).resolve()
                if path.is_relative_to(Path(storage_dir).resolve()) and path.is_file():
                    reference = load_image(path.read_bytes())

        cost = accounts.COSTS[TOPDOWN_KEY]
        ref = f"{plan_id}:{room_id}"
        charge(user, cost, TOPDOWN_KEY, ref)
        try:
            result = await run_in_threadpool(style_room, layout, room_id, mode, style, image_router, palette, colours, reference)
        except Exception as exc:
            accounts.credit(user.id, cost, "refund", ref)
            if isinstance(exc, AllProvidersFailed):
                raise HTTPException(502, "The picture could not be made. Your credits have been refunded.") from exc
            raise

        folder = plans_dir / plan_id
        sketch, styled = folder / f"sketch-{room_id}.png", folder / f"render-{room_id}.png"
        result.sketch.save(sketch, format="PNG")
        result.image.convert("RGB").save(styled, format="PNG")
        base = f"/files/floorplans/{plan_id}"
        return {
            "from_design": reference is not None,
            "sketch_url": _stamped(f"{base}/sketch-{room_id}.png", sketch),
            "image_url": _stamped(f"{base}/render-{room_id}.png", styled),
            "provider": result.provider,
            "seconds": round(result.seconds, 1),
        }

    @router.delete("/{plan_id}", status_code=204)
    def delete_floorplan(plan_id: str, user=Depends(signed_in)):
        _load_owned(plan_id, user)
        folder = plans_dir / plan_id
        for child in folder.iterdir():
            child.unlink()
        folder.rmdir()

    return router
