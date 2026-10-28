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
Rectangular rooms only, doors placed by rule and not editable, no windows, ceiling height is one
value for the whole property. Reading accuracy depends on the plan's quality, which is why the
check step is required.
