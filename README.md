# decor-ai

AI design tool for interior designers and event decorators: upload a photo,
floor plan or scan of a space and get styled designs, mood boards and,
later, 3D walkthroughs.

## Repo layout

| Folder | What lives there |
| --- | --- |
| `apps/web` | Next.js frontend (later) |
| `apps/api` | FastAPI backend (later) |
| `packages/engine` | Shared Python engine: model router, prompts, vision |
| `spikes/` | Throwaway experiments that answer one question each |
| `docs/decisions` | Short notes on key decisions and why |

## Spike 01: model comparison

Which image-editing model keeps the real space intact while applying a style well?

```bash
cd spikes/01-model-comparison
python -m venv .venv
source .venv/Scripts/activate      # Git Bash on Windows
pip install -r requirements.txt
cp .env.example .env               # then add your API keys
python spike.py --list-styles
python spike.py --image samples/your_room.jpg --mode interior --style modern_viking
```

Put test photos in `samples/` (git-ignored). Open `outputs/<run>/compare.html`
to compare results and score them.
