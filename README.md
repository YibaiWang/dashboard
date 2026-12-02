# Working sessions dashboard

Static GitHub Pages site that shows a conclusion of each working session.

- Each session writes its own `sessions/<slug>.json` (format and public-page rules in `sessions/SCHEMA.md`).
- `python build.py` merges them into `data.json` (fails and names the file if one is invalid).
- `index.html` renders `data.json`; no external libraries. Preview: `python -m http.server` then open http://localhost:8000.
- Publishing: commit `data.json` and the changed session files through the Github Manager session; Pages serves the repo root of `main`.
