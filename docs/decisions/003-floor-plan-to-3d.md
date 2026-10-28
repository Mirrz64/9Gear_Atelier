# 003: Floor plan to 3D

Status: Accepted (built before the beta, 2026-10-28)
Date: 2026-10-28

## Decision
Add a feature that turns a floor plan image into an explorable 3D model of the property,
with isometric, dollhouse and 3D plan views. Build it **after the beta**, once payments
are live. Until then, keep a standalone prototype to show testers and gather feedback.

This is the "true 3D" phase that decision 002 deferred.

## Why
- Floor plans are easy to get: estate agent listings, landlords and clients already
  have them, and most print room names and measurements.
- A 3D model is measurement-based, so it doesn't invent walls or proportions the way
  image or video models do.
- One model gives several outputs: isometric and dollhouse views for proposals, a 3D
  plan, and fixed camera paths for walkthroughs that stay consistent room to room.
- It's harder to copy than features that sit directly on third-party image models.

## How it would work
1. **Read the plan.** A vision model turns the plan image into structured data:
   rooms, dimensions, walls, doors and windows.
2. **Confirm the layout.** The user checks and fixes the rooms before anything is
   generated. Plans are often marked "not to scale" and the model will make mistakes,
   so this step is required, not optional.
3. **Build the model.** Code extrudes walls from the confirmed data (ceilings default
   to 2.4 m, editable) and renders it in the browser.
4. **Style it (optional).** Views can be passed to the existing design engine to apply
   a style, colours and furniture.

### Where it fits in the stack
- **Engine:** a new plan-reading module using the existing model router and fallback.
- **API:** a FastAPI endpoint that reads the plan, plus one to save confirmed layouts
  to a project. Plan reading is a paid AI call, so it goes through the credits ledger
  with refund on failure, like the others.
- **Web:** a Next.js 3D viewer and a layout editor for the confirm step, styled with the
  existing ink, plaster and brass tokens.

### As built (first version)
- The viewer uses plain three.js inside a React component rather than React Three Fiber.
  Fiber's major versions are tied to specific React versions; plain three.js works with
  whichever React the app is on, and the house builder (`lib/floorplan3d.ts`) has no React
  in it, so walkthrough camera paths can reuse it later.
- Plans are stored like designs: an image and a JSON record per plan under
  `storage/floorplans/<id>/`, owned by the user who uploaded it.
- Rooms are rectangles. L-shaped rooms are approximated, and users can split them by adding
  a room. Doors are placed in the middle of the wall two rooms share. Windows are not
  modelled yet, and doors can't be edited yet.

## Trade-offs
- Plan reading will be wrong sometimes, especially on hand-drawn or low-resolution
  plans. The confirm step adds friction but protects professionals quoting real jobs.
- Floor plans don't include ceiling heights, window heights or wall thickness, so these
  start as defaults.
- A browser 3D view needs more care on older phones than images do.
- This is a larger build than any feature so far, and pulls time from payments and
  beta support if started too early.

## Later
- Event venue layouts with guest counts, table and chair counts feeding the quote
  builder.
- Importing iPhone LiDAR scans (Apple RoomPlan) as a more accurate input than plans.
- Accepting several room photos alongside the plan so styled views match the real space.

## Evidence so far
- A standalone prototype built from a real 4-bed listing plan (two floors, 17 rooms)
  shows the isometric, dollhouse and 3D plan views working in the browser.
- To validate before building: show the prototype to beta decorators and designers and
  record whether they'd use it, and for which jobs.
