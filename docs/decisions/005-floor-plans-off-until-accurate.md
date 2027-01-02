# 005: Floor plans stay off until they are accurate enough

Status: Superseded on 2 January 2027. Floor plans are always on, labelled "preview", and the on/off settings are gone.
The accuracy bar below still applies before dropping the "preview" label.
Date: 2026-10-29

## Decision
Switch the floor plan feature off for the beta (`ATELIER_FEATURE_FLOORPLANS` and
`NEXT_PUBLIC_FEATURE_FLOORPLANS`, both off by default). The code stays in the project.

## Why
- The first version asked an AI to write room positions in metres. On a real plan the layout
  came out scrambled: rooms overlapping, turned sideways or missing.
- Spike 02 compared methods on two real plans. OpenAI models read every room name and printed
  size correctly but placed boxes badly, many outside the building. Image processing placed
  about 80% of rooms correctly on a clean coloured plan, but struggled with watermarks, glass
  walls and glazed doors between posts. Gemini could not be tested (connection failures).
- Showing beta testers an unreliable feature would undermine trust in the rest of the product.

## Bar for switching it back on
A hybrid reader (image processing places the rooms, AI names them and reads printed sizes,
missed rooms flagged for checking) is measured on a test set of at least 10 varied plans:
- at least 85% of labelled rooms placed correctly, and
- the rest fixable in under two minutes in the layout check screen.

Also ask beta testers whether they would use floor plans, and for which jobs.
If the bar is not met, or nobody needs it, the feature stays off.
