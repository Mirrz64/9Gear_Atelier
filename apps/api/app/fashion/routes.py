"""HTTP routes for fashion. The caller passes in how to identify the person, and the upload limit.

These use the person's own sign-in, not a team workspace: body photos and wardrobes are not shared
with studio staff."""

import json

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from atelier_engine import InvalidImage, load_image

from app.auth import User
from app.fashion import store


def build_router(person, max_upload_bytes: int) -> APIRouter:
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
                "occasions": store.OCCASIONS}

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

    return router
