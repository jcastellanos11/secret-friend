# Initial Codex prompt — P0 only

Copy the following prompt into Codex from the repository root after extracting the documentation.

---

You are implementing a small full-stack multiplayer game, working title Secret Friend. Read README.md, AGENTS.md, PLANNING.md, docs/GAME_RULES.md, docs/SCORING.md and docs/ROADMAP.md first. Treat the roadmap as explicitly out of scope. Review data/missions.example.json as unapproved development seed only.

Implement **P0 — Foundation only** from PLANNING.md. Inspect the repository before editing and preserve existing files. Use a simple monorepo: FastAPI/Python, SQLAlchemy/Alembic/PostgreSQL backend; React/TypeScript/Vite/Tailwind/i18next frontend. Prefer minimal dependencies and conventional structure. Set up environment examples without secrets, local PostgreSQL via Docker Compose or documented equivalent, migrations scaffold, `/health` endpoint, frontend shell and typed API health check, EN/ES/TR language switch, and minimal tests. Use versions compatible with the actual environment; record what was installed. Do not implement rooms, authentication, missions, uploads, scoring, moderation or future game modes in this phase. Do not provision cloud resources, deploy or commit automatically.

Run the relevant tests and build locally where possible. Update README with verified commands and mark only completed P0 tasks in PLANNING.md. If a command fails, report the actual error and what remains unverified. At the end, provide changed files, commands, test/build results, manual verification steps and limitations. Stop before P1 and wait for explicit authorization to continue.

---

## Subsequent phase prompt template

Read AGENTS.md and the relevant product rules. Implement only P[n] in PLANNING.md. Preserve previously verified behavior, add targeted tests for the phase's acceptance criteria, report any unresolved defaults or conflicts, update verified documentation, and stop before the next phase. No automatic commit or deployment.
