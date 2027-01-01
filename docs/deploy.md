# Deploying 9Gear Atelier for the beta

The API runs on **Railway** (with a persistent disk for the database and images) and the web app
runs on **Vercel**. Both deploy automatically from GitHub whenever you `git push` to `main`.

Do the steps in order: the web app needs the API's address, and the API needs the web app's.

## 0. Before you start (on your laptop)

```bash
cd apps/web
npm run build        # must finish with no errors; fix anything it reports before deploying
npm audit            # note any warnings to fix
cd ../..
git push
```

## 1. API on Railway

1. Go to **railway.com**, sign in with GitHub, then **New Project → Deploy from GitHub repo →
   9Gear_Atelier**. Railway reads `railway.json` and builds `apps/api/Dockerfile`.
2. **Add a volume** (the persistent disk): open the service, then **Settings → Volumes** (or
   right-click the service → **Attach volume**). Mount path: **`/data`**. Without this, every
   deploy would wipe designs, accounts and credits.
3. **Region:** in the service settings choose an EU region (for example EU West, Amsterdam), near
   your Supabase project in Ireland.
4. **Variables** (the service's **Variables** tab). Paste the values from your `apps/api/.env`,
   except the ones marked "later":

   | Variable | Value |
   |---|---|
   | `OPENAI_API_KEY` | your key |
   | `OPENAI_IMAGE_MODEL`, `OPENAI_VISION_MODEL` | as in your `.env` |
   | `FAL_KEY`, `FAL_VIDEO_MODEL` | as in your `.env` |
   | `ATELIER_PROVIDERS` | as in your `.env` |
   | `SUPABASE_URL` | `https://jscbfribujvleerfschb.supabase.co` |
   | `STRIPE_SECRET_KEY` | `sk_test_...` for the beta |
   | `PAYSTACK_SECRET_KEY` | `sk_test_...` for the beta |
   | `ATELIER_STARTER_CREDITS` and the `ATELIER_CREDITS_*` costs | as in your `.env` |
   | `ATELIER_PACKS` | your real prices, if you've set them |
   | `ATELIER_WEB_URL` | later: the Vercel address |
   | `ATELIER_CORS_ORIGINS` | later: the Vercel address |
   | `STRIPE_WEBHOOK_SECRET` | later: from step 4 |

   Optional but recommended: `SUPABASE_SERVICE_ROLE_KEY` (Supabase, Project Settings, API keys, the secret key)
   so that "Delete my account" also removes the person's sign-in. Keep it on Railway only, never in Vercel or git.
   The abuse limits (`ATELIER_RATE_*`, `ATELIER_SIGNUPS_PER_IP_PER_DAY`, `ATELIER_STARTER_CREDITS`,
   `ATELIER_STARTER_CREDITS_FLAGGED`) have safe defaults; see `apps/api/.env.example`.

   The Dockerfile already sets `ATELIER_ENV=production`, `ATELIER_AUTH_MODE=supabase` and the
   storage paths on `/data`. Do **not** add `ATELIER_AUTH_MODE=dev`; production refuses to start
   with it.
5. **Public address:** **Settings → Networking → Generate Domain**. You get something like
   `https://9gear-atelier-production.up.railway.app`.

The first deploy will fail its safety check until `ATELIER_WEB_URL` is set (step 3). That is
expected: it is the API refusing to run with checkout pointing at `localhost`.

## 2. Web app on Vercel

1. Go to **vercel.com**, sign in with GitHub, **Add New → Project → import 9Gear_Atelier**.
2. **Root Directory: `apps/web`**. Vercel detects Next.js.
3. **Environment variables:**

   | Variable | Value |
   |---|---|
   | `NEXT_PUBLIC_API_URL` | the Railway address from step 1.5 (no trailing slash) |
   | `NEXT_PUBLIC_SUPABASE_URL` | `https://jscbfribujvleerfschb.supabase.co` |
   | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | your `sb_publishable_...` key |

4. **Deploy.** You get an address like `https://9gear-atelier.vercel.app`.

## 3. Connect them

1. **Railway variables:** set `ATELIER_WEB_URL` and `ATELIER_CORS_ORIGINS` to the Vercel
   address (for example `https://9gear-atelier.vercel.app`). Railway redeploys; check
   `https://<railway address>/health` shows `{"status":"ok"}`.
2. **Supabase → Authentication → URL Configuration:** set **Site URL** to the Vercel address and
   add `https://<vercel address>/**` to **Redirect URLs**. Keep the localhost entries for local
   development.

## 4. Payment webhooks

They make sure credits arrive even if a buyer closes the tab before returning to the app.

- **Stripe** (sandbox): **Developers → Webhooks → Add endpoint**
  - URL: `https://<railway address>/billing/webhooks/stripe`
  - Events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
    `checkout.session.async_payment_failed`, `checkout.session.expired`
  - Copy the **signing secret** (`whsec_...`) into Railway as `STRIPE_WEBHOOK_SECRET`.
- **Paystack** (test mode): **Settings → API Keys & Webhooks → Test Webhook URL**:
  `https://<railway address>/billing/webhooks/paystack`. No extra secret needed.

## 5. Check everything

On the Vercel address, on your phone as well as your laptop:
1. Sign in with your email link.
2. Generate a design, refine it, make a decor list and a quote, open the proposal.
3. Buy a pack with each provider using test cards.
4. Open a proposal link in a private window: it should load without signing in.

## Moving your local work up (optional)

Your laptop's designs and accounts are in `apps/api/storage` and `apps/api/data`. The live server
starts empty. Testers start fresh, which is usually what you want for a beta. If you want your
own designs online too, ask for the copy steps.

## Backups

Everything lives on the Railway volume. Turn on volume backups in Railway if your plan offers
them, and download a copy before big changes. Moving the database to Supabase Postgres and images
to Supabase Storage is the next step after the beta, which also allows more than one API server.

## Custom domain (when ready)

Add `app.9gearatelier.com` in Vercel (**Settings → Domains**) and `api.9gearatelier.com` in
Railway (**Networking → Custom Domain**), add the DNS records they show at your registrar, then
update `NEXT_PUBLIC_API_URL`, `ATELIER_WEB_URL`, `ATELIER_CORS_ORIGINS`, Supabase's URLs and both
webhook URLs to the new addresses.
