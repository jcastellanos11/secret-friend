# Production deployment

## 1. Prepare Supabase

Create a fresh PostgreSQL project for production. In **Integrations → Data API**, disable the Data API so browsers cannot bypass FastAPI's authorization. The app connects directly over PostgreSQL and uses its own accounts. Copy the **Session pooler** connection parameters from **Connect**. Use port 5432, a URL-encoded database password, the SQLAlchemy psycopg scheme and TLS. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Data API settings](https://supabase.com/docs/guides/api/securing-your-api)

Set the following locally using a secure environment input, and separately in Render's environment dashboard:

```text
DATABASE_URL=postgresql+psycopg://postgres.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
```

With the fresh production URL exported, run from the repository root:

```sh
cd backend
python -m alembic upgrade head
python -m alembic current
```

Use the project Python environment with `requirements.txt` installed. The expected revision is `0014_grand_finale`. Apply migrations once before starting the service. The latest revision adds a nullable voting close time, a finale notes table and a new moderation report type. Existing game records are preserved. Use the migration command alone to initialize a new database. Local fixtures and test databases belong in their own environments.

## 2. Configure Render

Use a Python web service with the repository root left blank. Render must include both `backend/` and `data/` in the checkout. The API resolves the catalog path from the repository root even though Uvicorn runs from `backend/`. Use a single process for the in-memory write limits. [Render FastAPI](https://render.com/docs/deploy-fastapi) · [Monorepo root behavior](https://render.com/docs/monorepo-support)

| Render field or variable | Value |
|---|---|
| Build command | `python -m pip install -r backend/requirements.txt` |
| Start command | `cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-access-log` |
| Health check path | `/health` |
| `PORT` | Provided by Render |
| `PYTHON_VERSION` | `3.12.16` |
| `DATABASE_URL` | Private Supabase URL from step 1 |
| `CORS_ORIGINS` | Exact Pages HTTPS origin, e.g. `https://your-project.pages.dev`. Separate multiple approved origins with commas and omit trailing slashes. |
| `MISSION_CATALOG` | `data/missions.production.json` after adding the owner-approved file |

The catalog must contain 100–200 unique IDs, nonempty EN/ES/TR prompts and `reviewed: true` per entry. The checked-in example and seed catalogs are for development. The approved production file is still required. Render's automatic `RENDER=true` setting activates the missing-catalog startup check.

## 3. Configure Cloudflare Pages

Connect the repository with root directory `frontend`, build command `npm ci && npm run build`, and output directory `dist`. Set `NODE_VERSION=24.21.0` and `VITE_API_ORIGIN=https://your-service.onrender.com` in the production build environment. This API origin is public. Database and bucket credentials belong exclusively on the backend. The Pages SPA fallback serves `index.html` for client navigation as long as the output has no root `404.html`. Invitation fragments are handled by the browser. The jar is copied from `frontend/public` into the build. No Pages Function or redirect rule is needed. [Build environment](https://developers.cloudflare.com/pages/configuration/build-image/) · [Routing and fallback](https://developers.cloudflare.com/pages/configuration/serving-pages/)

## 4. Photos and scheduled cleanup

The current persistent storage is PostgreSQL JPEG bytes in `evidence`, `compensation_missions` and `meeting_photos`. FastAPI limits uploads to 5 MB and 24 megapixels, accepts still JPEG/PNG/WebP images, and re-encodes metadata-free JPEGs at up to 1200 px. Mission evidence also stores private 400 px thumbnails. Reads check room membership plus pair, gallery or review permissions, with non-cacheable responses. The [gallery maintenance procedure](ops/gallery-image-optimization.md) previews and optionally processes legacy mission photos. Long-term production storage is pending because bytes count against database and backup capacity, and aggregate upload quotas are absent.

No cloud adapter exists. For production, use a private R2 bucket with bucket-scoped read/write credentials. The smallest integration keeps the existing FastAPI photo endpoints and checks, stores the sanitized bytes under opaque object keys, and stores only those keys in PostgreSQL. Make removal and expiry revoke reads immediately and persist retryable object deletes. Reconcile orphaned uploads after failed database writes. Keep bucket public access disabled. Use the application's scheduled-reveal deadline for retention. Object-age lifecycle rules alone cannot enforce that deadline. No bucket variables are required by the current application. [R2 S3 API](https://developers.cloudflare.com/r2/get-started/s3/) · [R2 lifecycle behavior](https://developers.cloudflare.com/r2/buckets/object-lifecycles/)

The running API wakes every minute to settle rooms and purge both image collections 30 days after scheduled reveal. Relevant reads also catch up. A sleeping free Render service cannot guarantee offline execution. Before launch, choose always-on compute or an approved Render Cron Job with the same build command, repository root and database URL. Schedule `*/5 * * * *` and run `cd backend && python -m app.settle`. Cron requires paid compute. Check Supabase backup retention separately from live row deletion. [Render service behavior](https://render.com/docs/your-first-deploy) · [Render cron jobs](https://render.com/docs/cronjobs)

## 5. Hosted acceptance

After approval and deployment, confirm `/health` loads, then register and open a disposable room from Pages to verify the database and cross-origin calls. Check invitations and all three languages. Use separate test accounts to verify photo privacy, upload compression, moderation, voting and reveal. Verify a scheduled settlement run and image cleanup in an isolated acceptance environment before inviting real players.
