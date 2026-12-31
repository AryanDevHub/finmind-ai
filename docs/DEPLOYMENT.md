# FinMind AI V2 — Deployment, Local Setup & Operations Guide (Phase 10)

> **Cost Policy:** Default development, evaluation, and CI run on free/local tooling (`$0` cloud spend). No paid hosting services have been provisioned.
> Last updated: **2026-12-31 (Phase 10)**

---

## 1. Release Profiles & Deployment Decision

| Profile | Description | Status | Hosting Choice |
|---|---|---|---|
| **A — Public Synthetic Demo** | Zero-account recruiter showcase (`Guest Demo Mode`, synthetic data, rate-limited) | **`CONDITIONAL GO`** | Local Vite build/preview (`http://127.0.0.1:4173`). *Hosted static frontend (e.g., Vercel/Cloudflare Pages) is viable later with zero backend DB cost; no live URL claimed yet.* |
| **B — Full Local Developer Stack** | FastAPI + PG 16 (`pgvector`) + Redis 7 + Celery + optional `de_worker` | **`PARTIALLY VERIFIED`** | Windows/Linux/macOS Docker Compose (`docker compose up -d postgres redis` verified; `docker build` blocked locally by host-proxy TLS — see §3). |
| **C — Authenticated Private-Data App** | Real user financial data, real document uploads, live LLM private tool access | **`NO-GO`** | Requires closing `SEC-09`, mature PDF/OCR wheels, CA tax sign-off, `120b` full eval, and Python CVE/SAST scans. |

### Hosting Evaluation Summary (Why No Full-Stack Free Host Was Selected)
- Full-stack hosting requires persistent PostgreSQL 16 + `pgvector`, Redis 7 (pub/sub + queues + blacklist), a Python API, a lean Celery worker, and (for DE) a JVM/PySpark worker — exceeding typical free-tier RAM/always-on worker limits without paid subscriptions or aggressive cold starts.
- Therefore, **no paid service was provisioned** and **no unverified hosted URL is claimed**.

---

## 2. System Requirements & Supported Environments

- **OS:** Windows 10/11 (PowerShell 5.1+ / 7+), Linux, or macOS.
- **Software:** Docker Desktop `29.x` (tested on `29.6.2`, `desktop-linux`), Python `3.11+` (tested locally on `3.13.2`; Docker/CI target `3.11`), Node `22.x` (`v22.14.0`) + npm `10.x`.
- **Resources:** ~`4–6 GB` free RAM (`8+ GB` recommended when running PySpark tests) and ~`6 GB` free disk (images, venv, `node_modules`).
- **Default Safety Gates (all `false` in `.env.example` & `backend/settings.py`):**
  `AGENT_V2_PRIVATE_DATA_ENABLED=false`, `DOCS_REAL_UPLOADS_ENABLED=false`, `DOCUMENT_EXTERNAL_LLM_ENABLED=false`, `DE_EXECUTION_ENABLED=false`.

---

## 3. Diagnosed Docker Build Blocker (TLS Proxy Root Cause — NOT Bypassed)

During Phase 9/10 validation, `docker build -f Dockerfile.data-engineering` failed with:
```text
tls: failed to verify certificate: x509: certificate signed by unknown authority
```
**Root cause verified in Phase 10:**
- Host environment routes traffic through a local TLS-inspecting proxy (`http_proxy` / `https_proxy = http://127.0.0.1:64767`).
- Host CLI tools trust the proxy CA via `GIT_SSL_CAINFO`, `NODE_EXTRA_CA_CERTS`, `PIP_CERT`, and `SSL_CERT_FILE` (`C:\Users\Aryan\AppData\Local\Temp\proxy_cert_*.pem`).
- Docker Desktop's Linux VM (`http.docker.internal:3128`) does **not** inherit that temporary CA certificate.

**Safe developer resolution (never disable TLS verification):**
1. Follow official Docker Desktop documentation to trust your organization/proxy's verified root CA (or run `docker build` outside the inspecting proxy network).
2. Verify connectivity, then build all images:
   ```powershell
   docker build -f Dockerfile.backend -t finmind-backend:local .
   docker build -f Dockerfile.data-engineering -t finmind-data-engineering:local .
   docker build -f web/Dockerfile -t finmind-web:local ./web
   ```

---

## 4. Reproducible Local Setup (Windows PowerShell)

```powershell
# 1. Environment file (placeholders only in .env.example)
Copy-Item .env.example .env
# Generate two DISTINCT 64-hex keys for SECRET_KEY and ENCRYPTION_KEY:
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"

# 2. Start PostgreSQL 16 (pgvector) & Redis 7
docker compose up -d postgres redis
docker ps --format "{{.Names}}`t{{.Status}}"

# 3. Verify or create an isolated test database (NEVER overwrite existing app DB!)
docker exec finmind-postgres-1 psql -U finmind -d postgres -c "CREATE DATABASE finmind_test;"
$env:DATABASE_URL="postgresql://finmind:finmind_dev_password@127.0.0.1:5432/finmind_test"
$env:REDIS_URL="redis://127.0.0.1:6379/15"
.\venv\Scripts\alembic.exe upgrade head

# 4. Run Backend API (Terminal 1)
.\venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000

# 5. Run Frontend Guest Demo / Dev Server (Terminal 2)
npm --prefix web ci
npm --prefix web run dev
# Or production preview:
Set-Location web; npx vite preview --host 127.0.0.1 --port 4173 --strictPort

# 6. Optional Celery workers (separate terminals; DE worker is isolated!)
.\venv\Scripts\celery.exe -A backend.celery_app worker -Q celery --loglevel=info --pool=solo
.\venv\Scripts\celery.exe -A data_engineering.worker worker -Q data_engineering --loglevel=info --pool=solo
```

**Health checks:** `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/ready` (`200`).

---

## 5. Safe Existing Application Database Upgrade (`finmind` at `0002_bank_sync_rls`)

Read-only check confirmed **`finmind` is still at `0002_bank_sync_rls`** while **`finmind_test` is at `0009_phase6_ml_lifecycle`**. **Do NOT upgrade `finmind` directly without authorization.** Execute this rehearsal first:

```powershell
# 1. Create a verified backup (gitignored via *.dump)
docker exec finmind-postgres-1 pg_dump -U finmind -Fc finmind > finmind_backup_pre_v2.dump
Get-Item finmind_backup_pre_v2.dump | Select-Object Name, Length

# 2. Restore into an isolated rehearsal database
docker exec finmind-postgres-1 psql -U finmind -d postgres -c "CREATE DATABASE finmind_rehearsal;"
Get-Content -Encoding Byte finmind_backup_pre_v2.dump | docker exec -i finmind-postgres-1 pg_restore -U finmind -d finmind_rehearsal --no-owner

# 3. Rehearse upgrade on the restored copy (NEVER run downgrades on live app DB!)
$env:DATABASE_URL="postgresql://finmind:finmind_dev_password@127.0.0.1:5432/finmind_rehearsal"
.\venv\Scripts\alembic.exe upgrade head
docker exec finmind-postgres-1 psql -U finmind -d finmind_rehearsal -c "SELECT count(*) FROM users; SELECT count(*) FROM transactions;"

# 4. Only after verifying row counts, auth, and explicit approval, run upgrade head on `finmind`
```

---

## 6. Test Execution, Shutdown & Troubleshooting

```powershell
# Live PG/Redis integration tests (uses finmind_test + Redis db15 — never touches db0!)
$env:TEST_DATABASE_URL="postgresql://finmind:finmind_dev_password@127.0.0.1:5432/finmind_test"
$env:TEST_REDIS_URL="redis://127.0.0.1:6379/15"
$env:DATABASE_URL=$env:TEST_DATABASE_URL
$env:REDIS_URL=$env:TEST_REDIS_URL
$env:ENVIRONMENT="test"
.\venv\Scripts\python.exe -m pytest tests/test_phase1_1_integration.py tests/test_security.py tests/test_api.py tests/test_agent.py tests/test_bank_sync.py tests/test_alerts.py -q --tb=short

# Offline backend unit tests (use OPENBLAS_NUM_THREADS=1 on memory-tight Windows hosts)
$env:OPENBLAS_NUM_THREADS="1"
.\venv\Scripts\python.exe -m pytest tests/test_sql_guard.py tests/test_phase1_security.py tests/test_de_api.py tests/test_phase2_documents.py tests/test_phase2_1_hardening.py tests/test_phase3_tax_engine.py tests/test_phase3_knowledge_and_api.py tests/test_phase4_eval_harness.py tests/test_phase5_planning.py tests/test_phase6_ml_lifecycle.py tests/test_phase7_data_engineering.py tests/test_phase9_release_checks.py -q --tb=short

# Frontend tests & production build
npm --prefix web test -- --run
npm --prefix web run build

# Safe shutdown (preserves database & Redis volumes!)
docker compose stop
```

**Production Checklist:** Keep PG (`:5432`) and Redis (`:6379`) private, set `ENVIRONMENT=prod`, `COOKIE_SECURE=true`, distinct `SECRET_KEY` and `ENCRYPTION_KEY` (`>=32` chars), HTTPS reverse proxy, and rotate any keys used during local development (`GROQ_API_KEY`, `ENCRYPTION_KEY`).
