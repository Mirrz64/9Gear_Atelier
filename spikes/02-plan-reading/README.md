# Spike 02: floor plan reading

Question: which method places rooms most accurately? See docs/decisions/003.

## Run it (Git Bash, from the repo root)

```bash
source .venv/Scripts/activate
pip install opencv-python-headless numpy
cd spikes/02-plan-reading
```

Put plan images in `samples/` (git-ignored), then:

```bash
python plan_spike.py samples/*.jpeg
```

Keys come from `apps/api/.env` (`OPENAI_API_KEY`, `GEMINI_API_KEY`). Run one method with
`--methods openai` or `--methods gemini`. Try stronger models with `--openai-model ...` or
`--gemini-model gemini-2.5-pro`.

Open `outputs/<run>/report.html`. Lower scores are better:
- **Shape error**: each box's proportions against the size printed in the room.
- **Scale spread**: how much the implied pixels-per-metre differs between rooms.

Correct boxes drawn by hand on the coloured test plan scored 0.9% and 1.8%; deliberately wrong
boxes scored 254% and 55%.
