# 002: Walkthroughs before full 3D

**Date:** October 2026
**Status:** Accepted

## Decision
Walkthroughs are delivered first as AI-generated videos: an image-to-video model on
fal.ai animates a slow camera glide through a finished design. A true 3D room model
(room shell from floor plan, measurements or LiDAR, with real 3D furniture placed in it)
is planned for after the beta.

## Why
- Interviewed decorators and designers named walkthroughs as a key feature.
- A video walkthrough reuses the existing pipeline (design image in, media out) and
  ships in about a week; a true 3D model is a product in its own right.
- Video is good for client presentations and social media, which is how decorators sell.

## Trade-offs
- The video is not explorable and not measurement-accurate. Areas outside the original
  frame are invented by the model; the UI tells users this.
- Video is billed per second of output and costs far more than an image, so credits must
  account for it before the beta.
- Generation takes minutes, so it runs as a background job that the frontend polls.

## Later
Revisit full 3D after beta feedback: explorable rooms, accurate dimensions and floor
layouts with table counts for events.
