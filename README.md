# 9Gear Atelier

AI design tool for interior designers and event decorators, by 9Gear Tech.
Upload a photo of a room or venue, pick a style, and get a designed version
that keeps the real space intact.

## Fashion (in progress)

The home page has two products: fashion (`/fashion`) and interior decor (`/interiors`, shown as
"Coming soon" unless `NEXT_PUBLIC_INTERIORS_OPEN=1`). Fashion has its own code (`apps/api/app/fashion`),
its own database and a private photo folder under `ATELIER_DATA_DIR/fashion`. Include that folder in backups.

## Repo layout

| Folder | What lives there |
| --- | --- |
| `packages/engine` | Python design engine: style library, image prep, model router |
| `apps/api` | FastAPI backend that exposes the engine over HTTP |
| `apps/web` | Next.js frontend: upload, style picker, before/after |
| `spikes/` | Throwaway experiments that answer one question each |
| `docs/decisions` | Short records of key decisions and why |

## Run the API locally (Git Bash on Windows)

From the repo root:

```bash
python -m venv .venv
source .venv/Scripts/activate
cd apps/api
pip install -r requirements.txt
cp .env.example .env          # then add your API keys
pytest                        # API tests (no API calls, no cost)
(cd ../../packages/engine && pytest)   # engine tests
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs, expand `POST /designs`, click
**Try it out**, upload a photo, fill in mode, style and room, and execute.
The response includes `image_url`; open `http://127.0.0.1:8000` plus that
path to see the design.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Health check |
| GET | `/billing/packs` | Credit packs and prices |
| POST | `/billing/checkout` | Start a Stripe or Paystack checkout |
| POST | `/billing/orders/{id}/confirm` | Check a payment and add its credits |
| GET | `/me` | Signed-in user, credit balance and costs |
| GET | `/designs` | The signed-in user's designs |
| GET | `/styles` | All styles for both modes, with their groups |
| GET | `/palettes` | Preset colour palettes |
| POST | `/palettes/extract` | Main colours from a fabric photo (aso-ebi match) |
| POST | `/designs` | Upload a photo and generate 1 to 3 options (default 2), with auto, preset or custom colours |
| POST | `/designs/{id}/refine` | Apply one change to an existing design |
| POST | `/designs/{id}/reel` | Vertical before/after reveal reel (free, made locally) |
| POST | `/designs/{id}/walkthrough` | Start a walkthrough video (runs in the background) |
| GET | `/designs/{id}/walkthrough` | Walkthrough status and video link |
| POST | `/designs/{id}/items` | Itemised decor list for a design (cached; `?refresh=true` to redo) |
| GET | `/designs/{id}` | Fetch a previous design's details |
| GET / PUT | `/studio` | Business details, branding, rates and price list |
| POST / DELETE | `/studio/logo` | Upload or remove the studio logo |
| POST / GET / PUT | `/designs/{id}/quote` | Draft a quote from the decor list, read it, save edits |
| GET | `/designs/{id}/proposal` | Everything for the branded proposal page |

The style library lives in `packages/engine/src/atelier_engine/styles.yaml`.

## Run the web app locally

Needs Node.js 20 or newer. Keep the API running in one terminal, then in a second:

```bash
cd apps/web
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000 for the public homepage. The designer is at /design, studio settings at /studio and proposals at /proposal/<design id>. Homepage reels live in apps/web/public/showcase (list them in apps/web/lib/showcase.ts).

## Accounts and credits

Sign-in uses Supabase. Until it is set up, run in **dev mode**: in `apps/api/.env` set
`ATELIER_AUTH_MODE=dev`, and leave the Supabase values in `apps/web/.env.local` empty.

To switch sign-in on:
1. Create a project at supabase.com.
2. In `apps/web/.env.local`, set `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   (Project Settings > API).
3. In `apps/api/.env`, set `ATELIER_AUTH_MODE=supabase`, `SUPABASE_URL`, and `SUPABASE_JWT_SECRET`
   if your project shows one under Project Settings > JWT.
4. In Supabase, Authentication > URL Configuration: add `http://localhost:3000` as a redirect URL.

Credits are charged before any paid AI call and refunded automatically if it fails.
Admin commands (from `apps/api`): `python -m app.admin users`, `python -m app.admin grant <email> <credits>`,
`python -m app.admin claim <email>`.

## Buying credits

Stripe (pounds) and Paystack (naira). See `docs/decisions/004-payments.md`.

1. Add test keys to `apps/api/.env`: `STRIPE_SECRET_KEY` (sk_test_...) and `PAYSTACK_SECRET_KEY` (sk_test_...).
2. Open **Credits** in the app, choose a pack and pay with a test card
   (Stripe: 4242 4242 4242 4242, any future date and CVC; Paystack shows its test cards on the checkout page).
3. When you return to the app, the payment is checked with the provider and the credits are added.

Webhooks are a backup for buyers who close the tab before returning. Locally, run
`stripe listen --forward-to localhost:8000/billing/webhooks/stripe` and put the whsec_ secret it prints in
`STRIPE_WEBHOOK_SECRET`. Paystack webhooks need a public address, so set them up after deploying:
`https://<your-api>/billing/webhooks/paystack`.

Packs and prices: `ATELIER_PACKS` in `apps/api/.env`, in pounds and naira.

## Deploying

API on Railway, web app on Vercel: follow `docs/deploy.md` step by step.
