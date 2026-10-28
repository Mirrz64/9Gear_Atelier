# 9Gear Atelier

AI design tool for interior designers and event decorators, by 9Gear Tech.
Upload a photo of a room or venue, pick a style, and get a designed version
that keeps the real space intact.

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

Open http://localhost:3000. Studio settings live at /studio and proposals at /proposal/<design id>.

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
