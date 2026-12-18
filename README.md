# Secret Friend (working title)

A mobile-first multiplayer social game inspired by Colombian Amigo Secreto and its tradition of anonymous daily surprises (*endulzadas*). Players exchange kindness, challenge each other, protect their identities and create a shared memory album. It is not tied to Christmas or any holiday.

**Status:** P0 foundation verified except for the direct database query. No gameplay or deployment. The final product name is undecided.

## MVP experience

- Private rooms for 4–20 players, lasting 5–14 game days.
- Nicknames, emoji avatars and private recovery links; no account registration.
- Each participant is both a Secret Friend (giver) and a Cool Friend (recipient).
- One optional anonymous note with an optional virtual sweet each day.
- Sequential missions, photo evidence, ratings, points and penalties.
- Daily gallery identifying photo uploaders but not mission senders, descriptions or scores.
- Final private guesses, favorite-friend voting, identity reveal, leaderboard and awards.
- Optional physical gift exchange, gift wishes and administrator-set budget range.
- Report review, secondary moderator and participant expulsion safeguards.
- Private memory album with 30-day post-game retention.
- English, Spanish and Turkish from the first release.

## Proposed stack

React + TypeScript + Vite + Tailwind CSS + i18next; FastAPI + SQLAlchemy + Alembic + PostgreSQL; Supabase private object storage; Cloudflare Pages (frontend), Render (API), Supabase (database). One application backend, not microservices. Hosting plans, limits and credentials must be verified during deployment.

## Documentation

| File | Purpose |
|---|---|
| [AGENTS.md](AGENTS.md) | Instructions for coding agents |
| [PLANNING.md](PLANNING.md) | Ordered delivery phases and acceptance tests |
| [Game rules](docs/GAME_RULES.md) | Functional source of truth |
| [Scoring](docs/SCORING.md) | Scoring and awards source of truth |
| [Roadmap](docs/ROADMAP.md) | Explicitly deferred functionality |
| [Mission sample](data/missions.example.json) | Unreviewed development seed only |
| [CODEX_START.md](CODEX_START.md) | Initial phase prompt |

## Repository structure

```text
backend/                 # FastAPI, migrations, tests
frontend/                # React, translations, tests
data/                    # Mission catalog
docs/                    # Product rules
README.md
AGENTS.md
PLANNING.md
CODEX_START.md
```

## Local foundation

Use Python 3.12 with venv, Node 24 (the tests run TypeScript directly), npm, OpenSSL and Docker Compose. Run commands from the repository root unless indicated. The API serves process health only. PostgreSQL is used by Alembic and there are no application tables or revisions yet.

### Verified locally

The local environment uses Python 3.12.16, Node 24.21.0, npm 11.19.0 and Compose 5.6.1.

- Backend pytest passed (1 test) and pip reported no broken requirements. Installed versions include FastAPI 0.115.12, SQLAlchemy 2.0.41, Alembic 1.16.1, psycopg 3.2.9 and Uvicorn 0.34.3.
- All three frontend tests and the TypeScript/Vite production build passed with React 19.3.1, i18next 25.3.2, TypeScript 5.9.3, Tailwind 4.3.5 and Vite 8.4.0.
- Safari showed a live connection at `http://localhost:5173/`. Switching EN → ES → TR → EN changed the title, status and retry button. Tests covered translation key parity, mocked HTTP 503 and malformed health responses. A live outage was not simulated.
- Manual checks confirmed healthy PostgreSQL on port 5432, an Alembic upgrade without reported errors, FastAPI on port 8000, Swagger UI and ReDoc. Direct SQL verification remains pending because the sandbox denied TCP access to port 5432.
- Git was already initialized. Git ignore checks confirmed that local environment files, virtual environments, dependency directories, caches and build output are excluded. Both `.env.example` files and the npm lockfile are eligible for tracking.

### Local setup

The password generation step is for a fresh checkout only. Keep the same password for the lifetime of the database volume.

```sh
(cd backend && python3.12 -m venv .venv)
(cd backend && test ! -e .env && (umask 077; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env))
docker compose --env-file backend/.env config --quiet
```

Start the loopback-only PostgreSQL 16 service and API in one terminal. Alternatively set DATABASE_URL in backend/.env for a dedicated local database and skip Compose. The migration command uses that override if present.

```sh
docker compose --env-file backend/.env up -d --wait db
cd backend
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest
alembic upgrade head
# Check the backend connection independently of /health. Expect 1.
python - <<'PYTHON'
from app.db import database_engine
with database_engine().connect() as conn:
    print(conn.exec_driver_sql("SELECT 1").scalar_one())
PYTHON
python -m uvicorn app.main:app
```

In another terminal run the client checks and start Vite. The optional frontend/.env can override API_TARGET as shown in frontend/.env.example. Vite proxies /health to the API during development. A static build needs a same-origin route for /health.

```sh
curl -fsS http://127.0.0.1:8000/health
cd frontend
npm install
npm test
npm run build
npm run dev
```

Expect JSON with status `ok` and a UTC timestamp. Open the printed Vite URL at mobile width. Confirm the connected label and switch ES → TR → EN by keyboard. Stop the API, retry and check the localized error. Restart the API and retry to confirm recovery. Stop both servers with Ctrl+C and run `docker compose --env-file backend/.env stop db` from the root to retain local data.

Production: build the frontend, deploy the API, apply migrations, configure private object storage, configure exact CORS origins and HTTPS, verify retention cleanup and run a multi-player smoke test. No real player data in development seeds.

## Scope and success

The target is a quickly deployable portfolio prototype, not a production-scale social network. The expanded photo/moderation requirements mean a fully tested MVP may take more than a few hours. First prioritize a playable vertical slice; do not claim completion until the acceptance checks pass.
