# Features added on 1 January 2027

All of these are on branch `feat/furnish-ui`. The API and web parts of each were written together and have had
limited testing: the engine tests and the pure-Python API tests ran, the rest need `pytest` in `apps/api` and
`npm run build` in `apps/web` on a machine with the dependencies.

## Floor plans and rooms
- **Design to plan furniture.** Rooms tab, on a finished design: "Place this furniture on the plan" reads the picture and
  places estimated pieces in that room (3 credits, `ATELIER_CREDITS_PLACE`). Pieces go through the same checks as a
  suggested layout and can be dragged. `POST /floorplans/{id}/photos/{photo}/designs/{design}/place`.
- **Doors and windows.** In the Furnish tab, drag a door or window along its wall, make it wider or narrower, add a
  window to any wall, or remove one. Arrow keys nudge (Shift for bigger steps), + and - change the width.
- **Quote from the plan.** A priced quote for the furniture on a plan, using the studio price list
  (`/floorplans/{id}/quote`). Free.
- **Event hall layouts.** Round tables, banquet tables, theatre rows or church pews for a number of guests, with a
  stage or altar. Plain geometry, so instant and free (`/floorplans/{id}/rooms/{room}/event-layout`). It avoids door
  swings and says how many it can seat when the hall is too small.
- **Hand sketches.** The plan upload takes one known size ("the lounge is 5 m wide") to set the scale when a plan has
  no printed sizes. Phones get a "Take a photo" button.

## Sharing and clients
- **Reveal page.** `/reveal/<design id>` shows the before/after slider, reel and walkthrough without prices. Copy
  links for it and for the proposal sit under each design.
- **Client feedback.** On the proposal page clients (no account) choose between the options made together, comment and
  approve. The designer sees "Approved by client" and new-comment counts on Projects, can reply, and can reopen an
  approval. Limits: `ATELIER_FEEDBACK_PER_HOUR` (20 per address per proposal), 60 comments, 1000 characters.
  Anyone who has the link can comment or approve, the same trust as the proposal link itself.
- **Mood board.** A free one-page PDF per design with the picture, colours and key pieces, with the studio logo.

## Designing
- **Lighting and drapery add-ons.** Up to six from a fixed list (fairy lights, uplighting, chandeliers, ceiling drapes,
  backdrops, curtains, florals and more), added to the design request. `GET /extras`.
- **Version history.** Opening a design from Projects now loads every version made from the same photo, with a compare
  slider. Going back means opening an earlier version and carrying on from it.

## Studio
- **Brand kit.** Logo, colour, tagline, plus a website and a footer note shown on proposals, reveal pages and mood boards.
- **Supplier catalogue.** Each price list item can have a supplier. The decor list uses your item names so quotes match,
  and a quote can be downloaded as a shopping list grouped by supplier (it shows unit prices, not your markup).
- **Teams.** On the Account page an owner makes invite codes (valid 7 days, up to `ATELIER_TEAM_MAX` = 5 people). Members
  work on the owner's designs, plans, studio settings and credits, and keep their own sign-in. Export and account
  deletion always apply to the person's own account, never the studio's.
- **Referrals.** Off until `ATELIER_REFERRAL_CREDITS` is set above 0. A friend enters a code in their first 14 days and,
  on their first purchase, both get that many credits.

## Walkthrough length and tour video (branch `feat/tour-video`)
- **Choose the length.** A walkthrough can be 4, 6 or 8 seconds. Credits scale with length, rounded up
  (`ATELIER_CREDITS_WALKTHROUGH` is the price for 8 s, so 4 s costs half). Veo 3.1 cannot make 5 or 10 seconds;
  another video model could, by changing `ATELIER_WALKTHROUGH_SECONDS` and `FAL_VIDEO_DURATION_FORMAT`.
- **Sound is off by default for Veo**, which halves the fal price. Turn it on in `FAL_VIDEO_ARGS`.
- **Tour video.** On a plan's Rooms tab, one free 1080p video joins every designed room in plan order: a title card,
  then each room's walkthrough if one exists, otherwise a before/after reveal. The floor plan stays on the left, the
  current room lit and finished rooms tinted. Up to 12 rooms. `GET/POST /floorplans/{id}/tour`, built with ffmpeg
  (`imageio-ffmpeg`, already in the Docker build).

## Not built yet
- **Monthly plans.** Left until the pricing decision (credit packs, walkthrough cost and video model) is made.
