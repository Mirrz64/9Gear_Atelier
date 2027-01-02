"""HTTP routes for fashion. The caller passes in how to identify the person, and the upload limit.

These use the person's own sign-in, not a team workspace: body photos and wardrobes are not shared
with studio staff."""

import json
import os

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from atelier_engine import InvalidImage, load_image

from app import accounts
from app.auth import User
from app.fashion import looks, store, stylist

LOOK_COST = int(os.getenv("ATELIER_CREDITS_LOOK", "5"))
MAX_AT_ONCE = 3


def get_stylist():
    try:
        return stylist.OpenAIStylist()
    except stylist.StylistError as exc:
        raise HTTPException(503, f"The stylist is not set up: {exc}") from exc


def build_router(person, max_upload_bytes: int, charge, image_router, video_provider) -> APIRouter:
    router = APIRouter(prefix="/fashion", tags=["fashion"])

    async def read_photo(upload: UploadFile):
        data = await upload.read(max_upload_bytes + 1)
        if len(data) > max_upload_bytes:
            raise HTTPException(413, f"Image is larger than {max_upload_bytes // (1024 * 1024)} MB")
        try:
            return load_image(data)
        except InvalidImage as exc:
            raise HTTPException(422, str(exc)) from exc

    def send_photo(user: User, record_id: str) -> FileResponse:
        path = store.photo_path(user.id, record_id)
        if not path.exists():
            raise HTTPException(404, "No photo yet.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})

    @router.get("/options")
    def options(user: User = Depends(person)):
        return {"categories": store.CATEGORIES, "ranges": store.RANGES, "shoe_systems": store.SHOE_SYSTEMS,
                "occasions": store.OCCASIONS, "moods": stylist.MOODS, "styles": stylist.STYLES,
                "colours": stylist.COLOURS, "look_cost": LOOK_COST, "spin": accounts.walkthrough_options()}

    @router.get("/profiles")
    def profiles(user: User = Depends(person)):
        return {"profiles": store.list_profiles(user.id)}

    @router.post("/profiles", status_code=201)
    def create_profile(data: dict = Body(...), user: User = Depends(person)):
        return store.create_profile(user.id, data)

    @router.get("/profiles/{profile_id}")
    def profile(profile_id: str, user: User = Depends(person)):
        return {**store.get_profile(user.id, profile_id), "wardrobe": store.list_items(user.id, profile_id)}

    @router.put("/profiles/{profile_id}")
    def update_profile(profile_id: str, data: dict = Body(...), user: User = Depends(person)):
        return store.update_profile(user.id, profile_id, data)

    @router.delete("/profiles/{profile_id}", status_code=204)
    def delete_profile(profile_id: str, user: User = Depends(person)):
        store.delete_profile(user.id, profile_id)

    @router.post("/profiles/{profile_id}/photo")
    async def set_profile_photo(profile_id: str, image: UploadFile = File(...), user: User = Depends(person)):
        store.get_profile(user.id, profile_id)
        store.save_photo(user.id, profile_id, await read_photo(image))
        return store.get_profile(user.id, profile_id)

    @router.get("/profiles/{profile_id}/photo")
    def profile_photo(profile_id: str, user: User = Depends(person)):
        store.get_profile(user.id, profile_id)
        return send_photo(user, profile_id)

    @router.post("/profiles/{profile_id}/items", status_code=201)
    async def add_item(
        profile_id: str,
        image: UploadFile = File(...),
        details: str = Form(..., description="JSON: name, category, colour, brand, size, occasions, notes"),
        user: User = Depends(person),
    ):
        try:
            data = json.loads(details)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise HTTPException(422, "The details of the piece could not be read.")
        return store.add_item(user.id, profile_id, data, await read_photo(image))

    @router.put("/items/{item_id}")
    def update_item(item_id: str, data: dict = Body(...), user: User = Depends(person)):
        return store.update_item(user.id, item_id, data)

    @router.delete("/items/{item_id}", status_code=204)
    def delete_item(item_id: str, user: User = Depends(person)):
        store.delete_item(user.id, item_id)

    @router.get("/items/{item_id}/photo")
    def item_photo(item_id: str, user: User = Depends(person)):
        store.get_item(user.id, item_id)
        return send_photo(user, item_id)

    # ---------- looks ----------

    @router.get("/profiles/{profile_id}/looks")
    def profile_looks(profile_id: str, user: User = Depends(person)):
        store.get_profile(user.id, profile_id)
        return {"looks": looks.listing(user.id, profile_id)}

    @router.post("/profiles/{profile_id}/looks", status_code=201)
    async def suggest_looks(
        profile_id: str,
        background: BackgroundTasks,
        data: dict = Body(...),
        user: User = Depends(person),
        who=Depends(get_stylist),
        drawer=Depends(image_router),
    ):
        profile = store.get_profile(user.id, profile_id)
        if not profile["photo_version"]:
            raise HTTPException(422, "Add a full-length photo to this profile first.")
        if data.get("share_photo") is not True:
            raise HTTPException(422, "Please agree to the photo being sent to the AI service that draws the look.")
        brief = stylist.clean_brief(data)
        wanted = data.get("options", 1)
        if type(wanted) is not int or not 1 <= wanted <= MAX_AT_ONCE:
            raise HTTPException(422, f"Choose 1 to {MAX_AT_ONCE} options.")
        if looks.count(user.id) + wanted > looks.MAX_LOOKS:
            raise HTTPException(409, "You have a lot of saved looks. Delete some first.")
        wardrobe = store.list_items(user.id, profile_id)
        made: list[dict] = []
        for _ in range(wanted):
            look_id = looks.new_id()
            charge(user, LOOK_COST, "look", look_id)
            try:
                suggestion = await run_in_threadpool(
                    stylist.suggest, who, profile, brief, wardrobe, [m["title"] for m in made]
                )
                made.append(looks.create(user.id, profile_id, look_id, brief, suggestion, LOOK_COST))
            except Exception as exc:
                accounts.credit(user.id, LOOK_COST, "refund", look_id)
                if made:
                    break  # keep the ones that worked
                if isinstance(exc, stylist.StylistError):
                    raise HTTPException(
                        502, "The stylist could not come up with a look. Your credits were refunded."
                    ) from exc
                raise
            background.add_task(looks.draw, user.id, look_id, drawer)
        return {"looks": made}

    @router.get("/looks/{look_id}")
    def one_look(look_id: str, user: User = Depends(person)):
        return looks.get(user.id, look_id)

    @router.post("/looks/{look_id}/spin", status_code=202)
    def make_spin(
        look_id: str,
        background: BackgroundTasks,
        data: dict = Body(default_factory=dict),
        user: User = Depends(person),
        provider=Depends(video_provider),
    ):
        look = looks.get(user.id, look_id)
        if look["pictures"]["status"] != "done":
            raise HTTPException(409, "Wait for the picture to be ready first.")
        if look["spin"]["status"] in ("working", "done"):
            return look
        seconds = data.get("seconds", accounts.WALKTHROUGH_SECONDS[-1])
        if seconds not in accounts.WALKTHROUGH_SECONDS:
            raise HTTPException(422, "Choose one of the offered lengths.")
        cost = accounts.walkthrough_cost(seconds)
        charge(user, cost, "spin", look_id)
        if looks.start_spin(user.id, look_id, cost):
            background.add_task(looks.spin, user.id, look_id, provider, seconds)
        else:
            accounts.credit(user.id, cost, "refund", look_id)
        return looks.get(user.id, look_id)

    @router.delete("/looks/{look_id}", status_code=204)
    def delete_look(look_id: str, user: User = Depends(person)):
        looks.delete(user.id, look_id)

    @router.get("/looks/{look_id}/media/{name}")
    def look_media(look_id: str, name: str, user: User = Depends(person)):
        looks.get(user.id, look_id)
        if name not in {"worn.jpg", "spin.mp4", *(f"{n}.jpg" for n in range(stylist.MAX_PIECES))}:
            raise HTTPException(404, "Not found")
        path = looks.folder(user.id, look_id) / name
        if not path.exists():
            raise HTTPException(404, "Not ready yet.")
        return FileResponse(path, media_type="video/mp4" if name.endswith("mp4") else "image/jpeg",
                            headers={"Cache-Control": "private, no-store"})

    return router
