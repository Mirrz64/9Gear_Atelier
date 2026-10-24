# 001: Model provider strategy

**Date:** October 2026
**Status:** Accepted

## Decision
OpenAI image editing is the primary provider. All model calls go through
`ModelRouter` in `packages/engine`, which tries providers in the order set by
`ATELIER_PROVIDERS` and falls back automatically if one fails.

## Why
- Spike 01 showed OpenAI keeps room architecture well, removes clutter cleanly
  and applies styles convincingly (about 15-17s per image).
- Gemini's free tier allows no image generation, so it was not tested yet.
- Relying on one provider is a risk once customers depend on the product
  (outages, refusals, price changes), so a fallback is added before launch.

## Consequences
- Adding or swapping a provider is a new adapter in `providers/` plus a config
  change, with no changes to the API or frontend.
- Before launch: add a fallback (Seedream via fal.ai is already wired in) and
  record the cost per image to price user credits.
