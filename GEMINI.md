# FinMind AI — Frontend Engineering Rules

## Strict Scope Boundary
- **ALLOWED:** Only modify files inside `web/` and `data_engineering/`, plus Phase 3 backend integration files (`backend/main.py`, `backend/tasks.py`, `backend/de_*.py`, `alembic/versions/`, `tests/test_de_api.py`), and Phase 6 Docker/CI files (`Dockerfile.data-engineering`, `docker-compose.yml`, `.github/workflows/ci.yml`, `.env.example`).
- **FORBIDDEN:** Never touch `ml_models/`, `frontend/`, `scripts/`, `Dockerfile.backend`, `Dockerfile.frontend`, `web/Dockerfile`, or `render.yaml`.
- **CONTRACT PRESERVATION:** Preserve all existing API endpoints, auth tokens, Account Aggregator sync logic, and RAG/SQL Guard data contracts inside `web/`.

## Anti-AI Visual Design System (Precision Swiss Fintech)
- **Forbidden Patterns:** No purple/cyan neon gradients, no heavy drop shadows, no floating 3D blobs, no generic 3-column equal bento grids, and no decorative emojis.
- **Surfaces & Borders:** Deep obsidian canvas (`#09090B`), elevated card surface (`#0C0C0E`), subtle hover surface (`#121215`), and crisp `1px` hairline borders (`#1F1F23`).
- **Typography:** `Inter` for UI labels and `JetBrains Mono` with `tabular-nums` on every currency value, risk score, latency metric, timestamp, and SQL trace.
- **Semantic Accents:** Use Emerald (`#10B981`) for cleared/healthy states, Amber (`#F59E0B`) for velocity warnings, and Crimson (`#EF4444`) for blocked/fraud alerts.
- **Motion:** Use `framer-motion` with tight, damped springs (`stiffness: 420, damping: 34`) and `150ms–200ms` transitions. No bouncy overshoots.
