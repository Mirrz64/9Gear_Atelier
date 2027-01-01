# Floor plans to 3D

Upload a floor plan image, check the rooms Atelier reads from it, then explore the property in
3D (isometric, dollhouse and 3D plan views). Background: `docs/decisions/003-floor-plan-to-3d.md`.

## What's where
| Part | File |
|---|---|
| Plan reading (prompt, cleaning, validation) | `packages/engine/src/atelier_engine/floorplan.py` |
| Engine tests | `packages/engine/tests/test_floorplan.py` |
| API routes (`/floorplans`) | `apps/api/app/floorplans.py` |
| API tests | `apps/api/tests/test_floorplans.py` |
| API client, room types, layout checks | `apps/web/lib/floorplans.ts` |
| House builder (three.js, no React) | `apps/web/lib/floorplan3d.ts` |
| 3D viewer | `apps/web/components/FloorplanViewer.tsx` |
| Layout editor | `apps/web/components/FloorplanEditor.tsx` |
| Pages | `apps/web/app/floorplans/page.tsx`, `apps/web/app/floorplans/[id]/page.tsx` |

## API
| Method | Path | What it does | Credits |
|---|---|---|---|
| POST | `/floorplans` | Upload a plan image (form fields `image`, `name`) and read it | `ATELIER_CREDITS_FLOORPLAN` (default 2), refunded on failure |
| GET | `/floorplans` | Your plans, newest first | Free |
| GET | `/floorplans/{id}` | One plan with its layout | Free |
| PUT | `/floorplans/{id}` | Save a checked layout (`{"layout": …, "name": …}`), marks it confirmed | Free |
| DELETE | `/floorplans/{id}` | Delete a plan | Free |

## Layout format
Metres. `x` runs left to right and `z` top to bottom as the plan is drawn. All floors share one
origin at the top-left of the ground floor, so a room drawn above another lines up with it in 3D,
even when the upper floor is smaller (over a garage or single-storey extension, for example). Rooms are rectangles: `x`, `z` are the top-left corner, `w` the width
and `d` the depth. Doors join two rooms on the same floor, or a room and `"outside"`.

### Version 2 additions
Layouts saved before version 2 still load and are upgraded on the next save.
- `windows`: `{floor, room, wall, offset, width}`. `wall` is `n`, `s`, `w` or `e` (north is the top of the
  plan). `offset` is metres from the wall's west or north end to the window's centre.
- Doors take optional `wall`, `offset` and `width` too. Without them the 3D view centres the door on the wall
  the two rooms share, as before.
- `furniture`: `{id, room, type, x, z, w, d, rotation, name}`. `x` and `z` are measured from the room's
  top-left corner, so furniture stays put when the whole plan is moved to the origin. `w` and `d` are the
  footprint seen from above, already turned. `rotation` is the way the front faces (0 bottom of plan,
  90 left, 180 top, 270 right). `type` is one of `FURNITURE_TYPES` in `floorplan.py`; unknown types become `other`.
- Cleaning pulls windows and furniture back inside their room and drops anything unusable, so edits can't
  put things outside the walls. The 3D builder and editor don't draw windows or furniture yet.

## Settings (`apps/api/.env`)
- `ATELIER_CREDITS_FLOORPLAN`: credits to read a plan. Default 2.
- `OPENAI_FLOORPLAN_MODEL`: optional stronger vision model for plans. Empty means
  `OPENAI_VISION_MODEL` is used.

## If the wiring script reports "BY HAND"
- `main.py`: append
  ```python
  from app.floorplans import build_router as _floorplans_router  # noqa: E402

  app.include_router(_floorplans_router(signed_in=signed_in, charge=_charge, storage_dir=STORAGE_DIR))
  ```
- `AccountBar.tsx`: add `"floorplans"` to the `current` type and a `<Link href="/floorplans">`
  next to Studio.

## Notes
- Plan images are read at up to 2000 px on the longest side (room photos use 1536 px), because
  plans have small printed measurements.

## Known limits (first version)
Rectangular rooms only, ceiling height is one value for the whole property. Windows, door positions
and furniture are in the format but can't be edited or drawn yet. Reading accuracy depends on the plan's quality, which is why the
check step is required.

## Furnishing a room
| Method | Path | What it does | Credits |
|---|---|---|---|
| POST | `/floorplans/{id}/rooms/{room_id}/furnish` | Suggest furniture for one room (`{"style": "Scandinavian"}`), check it and save it as a draft | `ATELIER_CREDITS_FURNISH` (default 2), refunded on failure |

Code: `packages/engine/src/atelier_engine/furnishing.py`. The model only suggests positions. Each suggestion is
cleaned, then checked for pieces outside the room, overlaps, door swings (90 cm), tall pieces over windows,
50 cm walkways between doors, cut-off floor and bed access. Failed checks go back to the model, up to two
more tries, and the best attempt is kept. One call is charged once however many tries it takes. Problems that
remain come back in `issues` so they can be fixed by hand. Rooms in the same plan keep their own furniture.

## Top-down pictures
Code: `packages/engine/src/atelier_engine/topdown.py`.
- `render_topdown(layout, room_id)` draws the room exactly as the data says: walls, door gaps, windows and every
  piece of furniture, with a darker band on the back of beds, sofas and chairs. No AI, no cost.
- `style_room(layout, room_id, mode, style, router)` sends that drawing through the normal image router with the
  `topdown` template in `styles.yaml`, which tells the model to keep every piece where it is drawn and to
  remove the labels. It returns the drawing and the styled picture together.
The model can still drift from the layout, since the instruction is a request and not a guarantee. Always show
the drawing next to the styled picture, and don't present the styled one as measured.

### Routes for the top-down pictures
| Method | Path | What it does | Credits |
|---|---|---|---|
| POST | `/floorplans/{id}/rooms/{room_id}/sketch` | Draw the room from above exactly as saved; no AI | free |
| POST | `/floorplans/{id}/rooms/{room_id}/render` | `{"mode": "interior", "style": "scandinavian"}`: dress the drawing in a style | `ATELIER_CREDITS_TOPDOWN` (default 2), refunded on failure |

Pictures are saved in the plan's folder as `sketch-<room>.png` and `render-<room>.png` (one of each per room, replaced
when redrawn) and are deleted with the plan. The web app shows both next to each other on the plan's **Furnish** tab.

## Moving furniture by hand

The Furnish tab draws the room as an interactive picture (`RoomEditor`). Drag a piece to move it; it snaps to
walls and to the edges of other pieces (hold Alt to turn snapping off). Select a piece, then use the arrow keys
to nudge it (Shift for bigger steps), `R` to turn it a quarter-turn and Delete to remove it. "Add a piece" puts
a new one in the middle of the room. Edits are unsaved until Confirm layout is pressed.

`POST /floorplans/{id}/rooms/{room_id}/check` takes `{"layout": ...}` and returns the layout problems for that
room plus where its doors and windows are. It is free and saves nothing; the page calls it a moment after each
change so pieces with a problem get a red outline.

## Reading plans by boxes, and tracing by hand

AI models are poor at giving room positions in metres but decent at drawing a box around a room on the picture.
The reader now asks for a `box` per room ([left, top, right, bottom], 0 to 1000 across the image). When a floor
has two or more boxes, `_place_from_boxes` works out positions from them: the scale is the median of printed size
divided by box size, each floor starts at 0, 0, and wall edges within 25 cm are snapped onto one line so neighbours
touch. Rooms without boxes keep the model's own x and z.

In the Check layout tab the room preview is now a canvas: drag a room to move it, drag the square handles to
resize it, arrow keys nudge. "Trace over your plan" shows the uploaded picture under the rooms (move it, set its
width, change how see-through it is).

## Rooms tab: photos linked to plan rooms

The Rooms tab holds the photos of each space. Pick which plan room a photo is of when adding it (several at once
is fine). Photos are stored in the plan's folder and listed in `plan.photos` (`id`, `room`, `url`, `designs`).

- `POST /floorplans/{id}/rooms/{room_id}/photos` adds a photo (free). `DELETE /floorplans/{id}/photos/{photo_id}` removes it.
- `POST /floorplans/{id}/photos/{photo_id}/design` with `{mode, style, variations}` designs the room. It charges
  per option and refunds failures, like `/designs`. The prompt carries the plan's room type (from its name or kind)
  and size, and asks to keep walls, windows, doors and the camera angle. Each option is saved as a normal design
  (so it appears in Projects) and linked to the photo.

Direction of sync (chosen by the owner): the room design leads. The next step is to read a finished room design and
place its furniture on the plan as an estimate that can be dragged to correct; that is not built yet.
