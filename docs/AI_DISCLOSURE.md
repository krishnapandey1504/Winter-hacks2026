# AI Tools Disclosure

This project was developed for **Winter Hacks 2026 (Blanket Run challenge)** with the assistance of AI engineering tools.

## Tools Used
- **Antigravity (AI Coding Assistant):** Assisted with scaffolding project structure, authoring Python Lambda handlers, SQLite schema/constraints, React/Vite frontend components, Swiss editorial CSS design tokens, automated pytest suites, documentation, and local pre-submission audit verification.
- **AI Image Generation (`image-generator`):** Generated three illustrative editorial documentary photographs stored locally in `frontend/public/images/`:
  - `hero-relief-depot.jpg`
  - `volunteer-handoff.jpg`
  - `shelter-intake.jpg`
  These images are illustrative visual assets only and do **not** depict real donations, real volunteers, or real-world relief operations.

## Data & Infrastructure Transparency
- **No fabricated real-world impact:** All preloaded records are realistic **demonstration seed data** flagged with `is_demo = 1` in SQLite and visibly labelled `[DEMO]` across the UI.
- **No false AWS deployment claims:** This project is **not deployed to AWS cloud** and requires no AWS access keys. It includes a valid AWS SAM template (`template.yaml`) and local API Gateway proxy adapter (`backend/local_server.py`) for local execution.
