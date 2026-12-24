# Secret Friend (working title)

A mobile-first multiplayer social game inspired by Colombian Amigo Secreto and its tradition of anonymous daily surprises (*endulzadas*). Players exchange kindness, challenge each other, protect their identities and create a shared memory album. It is not tied to Christmas or any holiday.

**Status:** P0 complete. P4 voting, reveal, awards and memory album implemented. Local PostgreSQL and manual multiplayer acceptance pending. No deployment. The final product name is undecided.

## MVP experience

- Private rooms for 4–20 players, lasting 5–14 game days.
- One global username and password, owner recovery codes and separate room nicknames and avatars.
- Each participant is both a Secret Friend (giver) and a Cool Friend (recipient).
- One optional anonymous note with an optional emoji gift each day.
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

Use Python 3.12 with venv, Node 24 (the tests run TypeScript directly), npm, OpenSSL and Docker Compose. Run commands from the repository root unless indicated. The API exposes process health at `/health` and room actions under `/api`. Run `alembic upgrade head` before starting the API. Revision `0001_rooms` creates the room tables. Revision `0002_passwords` adds room passwords. Revision `0003_accounts` moves authentication to global accounts and assigns each room a six-character code.

### P0 verification

The local environment uses Python 3.12.16, Node 24.21.0, npm 11.19.0 and Compose 5.6.1.

- Backend pytest passed (1 test) and pip reported no broken requirements. Installed versions include FastAPI 0.115.12, SQLAlchemy 2.0.41, Alembic 1.16.1, psycopg 3.2.9 and Uvicorn 0.34.3.
- All three frontend tests and the TypeScript/Vite production build passed with React 19.3.1, i18next 25.3.2, TypeScript 5.9.3, Tailwind 4.3.5 and Vite 8.4.0.
- Safari showed a live connection at `http://localhost:5173/`. Switching EN → ES → TR → EN changed the title, status and retry button. Tests covered translation key parity, mocked HTTP 503 and malformed health responses. A live outage was not simulated.
- Manual checks confirmed healthy PostgreSQL on port 5432, an Alembic upgrade without reported errors, FastAPI on port 8000, Swagger UI and ReDoc. The owner verified that the backend SQLAlchemy connection returned `1` for `SELECT 1`.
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

In another terminal run the client checks and start Vite. The optional frontend/.env can override API_TARGET as shown in frontend/.env.example. Vite proxies `/health` and `/api` during development. A static build needs same-origin routes for both. Use HTTPS outside loopback development.

```sh
curl -fsS http://127.0.0.1:8000/health
cd frontend
npm install
npm test
npm run build
npm run dev
```

The health check returns status `ok` and a UTC timestamp. It is available directly at `/health`. The landing page no longer displays diagnostics. Stop both servers with Ctrl+C and run `docker compose --env-file backend/.env stop db` from the root to retain local data.

## P1.2 accounts and navigation

- **Join a room** takes a six-character code or invitation link. Opening an invitation fills the code and previews the settings. **Create a room** starts a new room. Both actions resume after login or registration. Pick a nickname, avatar and optional wishlist for each room. A single account can join a room only once.
- **Log in** needs just a username and password. Ordinary login opens a sole room directly. With zero or several rooms, or when revisiting the app while signed in, you see **My rooms**. You can always return there to switch, join or create rooms. Roles, wishes and secret matches are checked separately for every room.
- Usernames are case-insensitive and up to 48 characters. Passwords are 8–1,024 characters. Sessions persist in local storage across visits. Use separate browser profiles for separate players. A new login, logout or recovery revokes the previous bearer session. Use HTTPS outside loopback development.
- Save the private, single-use **recovery code** shown on registration. Use **Forgot your password?** with your username, recovery code and a new password. Save the replacement code. To replace a lost code while signed in, confirm your current password in **My rooms**. Never share the code. Hosts and moderators cannot reset accounts. Without a password or recovery code there is no fallback.
- The backend uses salted scrypt and stores session and recovery token digests. Limits per client address, endpoint and API process are 10 requests per minute for registration, login, recovery and code replacement, and 60 for other POST actions. Keep credentials and request bodies out of logs.

### Upgrade existing rooms

Keep any original passwordless sessions open. Back up local data and stop the old API before upgrading. After restart, settlement includes elapsed days in previously drawn rooms, even if those days predate P2. Run the following from the repository root with the local PostgreSQL service running.

```sh
cd backend
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/alembic upgrade head
TEST_POSTGRES=1 .venv/bin/python -m pytest -q
```

Restart the API and Vite with the commands above. PostgreSQL tests create and remove isolated test schemas and require permission to do so.

Revision `0003_accounts` creates **one account per existing participant**. It preserves participant IDs, roles, wishes, assignments, existing password hashes and sessions. Previous invitation links still work. Old admin reset links are invalid. No accounts are merged. For duplicate nicknames, the first participant by ID keeps the name and later ones receive the first free suffix such as `~2`. Existing nicknames are reserved. Check the username shown in My rooms from an existing session. A migrated account receives its first recovery code on password login or can generate one with its current password. Passwordless players must set a password from an existing authenticated session. Without one they cannot establish ownership. Back up local data before upgrading because the migration has no automatic downgrade.

### Verification

The owner previously verified 17 PostgreSQL tests for P1. For P1.2, isolated backend tests passed (20 passed, PostgreSQL concurrency test skipped, one Starlette/AnyIO warning). They include a populated upgrade with duplicate nicknames, global authentication, recovery, cross-room permissions and the private draw. All 11 frontend tests and the production build passed. The P1.2 migration has not been verified on live PostgreSQL.

### Remaining manual four-player check

1. In separate browser profiles, create a room with a future start date and join three players by code and link. Check that registration and login resume the selected action in EN, ES and TR. Verify the budget preview and nickname uniqueness.
2. Log out and log in without an invitation. Confirm direct entry with one room and My rooms with zero or multiple rooms. Reopen while signed in and verify My rooms. Join a second room and check distinct roles and wishes.
3. Use **Refresh** for lobby changes. Have a nominee accept the moderator role. Draw before the selected date. Verify membership locks and private matches remain hidden until room-local midnight.
4. Recover one account using its code. Check that the prior session and code fail, both memberships remain, and each private match stays the same after midnight.

## P2 private daily play

Use the [upgrade commands](#upgrade-existing-rooms) before restarting the API. Revision `0004_gameplay` adds notes, missions, private JPEG evidence, score events and day settlements. It has no automatic downgrade.

- **Dashboard** shows progress, your score, your match and shortcuts for pending actions. Use **Refresh** to see other players' changes.
- **Notes → Received** fills the Surprise Jar from the bottom up. Choose any gift or use **Note history** in chronological order to open the letter, see its day or report it. Unopened gifts glow. Opened gifts stay in the jar. Only opened days are saved locally for this room membership, so another browser has its own read status.
- **Notes → Sent** keeps your history and lets you send one anonymous note per day with an optional gift from Sweets, Drinks, Food or Other. Notes without a gift appear as 💌. Restart the API alongside the frontend for the expanded gift list. No new migration is needed.
- **Missions** has Received for accepting, declining or submitting evidence, and Assigned for creating missions and rating evidence.
- **Event** contains settings, gift budget, participants, invitations and role-specific controls. **Gallery** opens the daily photo gallery. Waiting rooms open on Event. Active rooms open on Home.
- Select the avatar in the header to view your room profile, change your room display name or avatar, save or clear wishes during play, manage recovery codes or log out. Room display names are separate from login usernames. Your assigned Secret Friend sees wishlist updates after refreshing.
- The server uses the eight unreviewed development entries in `data/missions.example.json`. Catalog prompts are saved in all three languages and excluded from selection until the catalog is exhausted. Custom prompts and notes stay as written. Replace the seed with an approved catalog before release.
- The backend accepts one still JPEG, PNG or WebP up to 5 MB and 24 megapixels per accepted mission. Pillow applies orientation, strips metadata, and encodes JPEGs up to 1200 pixels at quality 75 without upscaling. Ordinary and compensation evidence also stores a private 400-pixel preview at quality 70. Responses are non-cacheable. Use disposable evidence and avoid personal information.
- The API checks overdue rooms every minute while running and catches up on dashboard access and gameplay writes. To run one pass independently use `(cd backend && .venv/bin/python -m app.settle)`. Room locks and per-day settlement records protect retries. Cutoffs follow local midnight, except on the final day when activity ends at the configured voting time.
- Gallery, image and inbox reads use a consistent authorization snapshot without taking room write locks. Gameplay writes and deadline settlement retain their transaction locks. To verify PostgreSQL concurrency locally, run `(cd backend && TEST_POSTGRES=1 .venv/bin/python -m pytest -q tests/test_game.py tests/test_rooms.py -k 'concurrent or simultaneous or do_not_wait')` against an isolated local test database.
- See [scoring](docs/SCORING.md) for values. The proposed inactivity, compensation and triple-decline defaults are active. Ordinary declines keep the assignment point. A protected cancellation reverses it. If only protected cancellations occurred, the recipient gets compensation and the sender gets no inactivity penalty because responsibility has not been established.

### P2 verification

Isolated backend tests passed (24 passed, two PostgreSQL concurrency tests skipped, one Starlette/AnyIO warning). All 12 frontend tests and the production build passed. Alembic rendered the PostgreSQL revision SQL offline. Pillow 13.0.0 was installed from a local runtime copy because pip could not fetch it from the registry. The live migration and multiplayer browser flow remain unverified.

After the four-player check, send a note and mission, refresh the recipient, accept and submit a test photo. Rate it from the sender profile. Verify the score and next assignment, retry a duplicate action, check privacy from an unrelated profile and confirm the final-day cutoff. The isolated tests use an injected clock to cross deadlines.

## P3 daily gallery and moderation

**Before upgrading**, check the existing P2 test photos. Revision `0005_moderation` gives them independent random gallery IDs. After restart, eligible photos from closed days become visible to active room members. The settlement job also deletes expired photos. Back up the database, stop the old API and follow [Upgrade existing rooms](#upgrade-existing-rooms). No new dependencies or storage services are required.

- Open the **Gallery** tab and select a day. Valid ordinary and compensation submissions appear once their room-local submission day closes, including at the final day's earlier cutoff. Ratings and reviews do not delay publication. The gallery refreshes while open. Stable random order and separate IDs keep timing and mission references out of gallery entries. Only the uploader's room nickname and avatar accompany the image.
- On the final day, the feed, thumbnails, full images and reactions become available at the configured activity cutoff. Visibility is based on the clock, so it is effective before the next settlement job runs. The job still settles mission ratings and freezes awards at reveal. Favorite ballots use the separate voting deadline.
- Home requests `GET /api/me?include_gallery=false`. The gallery loads its own feed and uses `/api/gallery/{photo_id}/thumbnail` for previews. Every thumbnail and full-image request checks membership and visibility. Reports immediately block new gallery requests. The next gallery refresh also evicts the affected previews and full images from memory.
- **Received** offers an ordinary decline, a penalty-free safety cancellation and a separate safety report for open or safety-cancelled missions. Report a note in the inbox, or a photo from the evidence or gallery view. The optional reason is a category. A reported mission stays cancelled even after dismissal. Dismissal before reveal restores its assignment point once. A photo still under review at its evaluation deadline receives the normal fallback without a missed-rating penalty. Removing unrated evidence closes that submission without points. Existing ratings stay final.
- **Safety reports** shows the host only eligible cases. The accepted secondary moderator handles host conflicts. If both are involved the content stays blocked without discretionary action. Review exposes the category and reported content with room nicknames masked in text. Dismiss, remove, warn or confirm expulsion. Warnings and expulsions also remove the content. The audit records the reviewer and time privately.
- Expulsion revokes the current session. After signing in again, the account retains its other rooms. Both affected relationships stop without a redraw, inactivity penalties or recurring compensation. An innocent participant's pending submission receives the fallback rating.
- Uploaders can delete their own photos from received missions. Deleting a stored JPEG removes the gallery reference in the same transaction. The existing periodic job and on-request checks purge remaining images 30 days after the room's scheduled reveal time.

The focused SQLite gallery and finale run passed 13 tests with one PostgreSQL-only skip. The final-day regression covers 18:00 and 17:45 in Istanbul, just before, exactly at and after publication, and repeated scheduled settlement. For a hosted check, open Gallery as an unrelated room member just before the final activity cutoff and check the feed again at the cutoff while voting remains open.

### Carousel, reactions and comments

Choose a day and open a preview to browse the carousel. Swipe or use the arrows or keyboard to move, or open the selected image in full screen. The grid and neighboring carousel entries load previews. Only the selected carousel photo requests the full JPEG. Both variants use the private room-session cache. See [Gallery image optimization](ops/gallery-image-optimization.md) for the migration and optional maintenance pass for existing photos.

Select a reaction again to remove it. Reactions and 300-character comments are anonymous and carry no points. Authors can delete their own comments. Reporting a comment hides it until an eligible moderator dismisses or removes it. Revision `0011_gallery_social` adds the interaction tables and enables comment reports, preserving existing gallery and moderation data. Apply it with the local [upgrade command](#upgrade-existing-rooms) or the [production migration command](DEPLOYMENT.md#1-prepare-supabase).

### P3 verification

The isolated backend suite passed 31 tests with two PostgreSQL-only skips and one Starlette/AnyIO deprecation warning. All 12 frontend tests and the production build passed. The PostgreSQL upgrade SQL rendered offline. Live PostgreSQL and browser acceptance remain pending.

1. Run the upgrade and PostgreSQL tests above. Restart the app and use separate browser profiles with disposable images. Compare access before and after cutoff, including a different room. Confirm earlier days stay accessible in EN, ES and TR.
2. Report a mission and check the safe replacement and personal scores. Report a photo, refresh other profiles and check that saved URLs fail. Test dismissal, removal, a warning and a conflict involving the host.
3. Confirm expulsion in a test room. Verify session revocation, continued access to other rooms after login, unchanged unrelated assignments and no inactivity penalties for suspended roles.

## P4 voting, reveal and memory album

Stop the API and back up the local database before [upgrading](#upgrade-existing-rooms). Revision `0006_finale` adds private ballots, one final snapshot per room, meeting JPEGs, a room setting for humorous awards and mission acceptance tracking. No new packages are needed. From the repository root with PostgreSQL running, use

```sh
cd backend
.venv/bin/alembic upgrade head
TEST_POSTGRES=1 .venv/bin/python -m pytest -q
```

Restart the API and frontend. Previously drawn rooms already past reveal settle on the next scheduled pass or access. Missing ballots count as unknown and abstention. Expired images are purged. Previously expired missions have no reliable acceptance history, so they do not count for Procrastinator. Existing rooms keep humorous awards off. The new room form enables them by default, lets the host turn them off and discloses the setting before joining.

- **Home → Final vote** opens the private ballot at midnight on the last room-local day. Save or update choices until voting closes. Hosts can change upcoming voting close and reveal times from Event. Existing rooms keep voting open until their original reveal time unless the host changes the schedule. A participant can skip either choice. Self-votes and votes for nonmembers are invalid. A suspended incoming match disables guessing. Favorite voting remains independent.
- **The big reveal** shows the player's giver, eligible assignments and competition-ranked standings. Expand each player to see statistics. Correct guesses transfer two points per configured day from the actual giver to the guesser. Missing and incorrect guesses, favorite votes and meeting photos give no direct points. At reveal, each A1 positive trophy adds five points. Only aggregate vote totals and earned recognition appear in results. Individual ballots stay private.
- The existing periodic job and request catch-up settle daily activities first. Identity events and the final snapshot commit together once under the room lock. Later moderation can hide images and revoke access without reopening scores. Expelled members are omitted. Suspended roles do not compete in affected comparisons. The A1 awards use room-wide activity totals and freeze ranked nominees, winners and metrics in the same snapshot. Previously finalized rooms retain the trophies already saved.
- **Memory album** reuses the room gallery with days in chronological order followed by **Final gathering**. Optional meeting photos are accepted from the final activity cutoff until local midnight, including after reveal. They appear immediately with uploader nickname and avatar. The same size, format, metadata, reporting, removal and review protections apply. Use photos everyone agrees to share. Mission and meeting images expire 30 days after the scheduled reveal, independent of when settlement first ran.
- The authenticated dashboard includes `play.finale` from final-day midnight. `POST /api/vote` accepts the caller's guess and favorite. `POST /api/meeting` accepts one image per request. The browser requests updates at phase boundaries. Use **Refresh** after another player's changes or if a device was asleep.

### A1 awards

Unfinalized rooms use the new award categories at reveal, including room `8XE4T7` if its snapshot has not been written. Positive awards create individual score events and the leaderboard includes the bonuses. The top four competition ranks are nominated, including ties. Enable teasing to include the zero-point joke categories. The full formulas are in [Scoring](docs/SCORING.md#a1-awards).

The existing JSON snapshot and score ledger store A1 data. No database migration or backfill is required. To verify concurrent reveal locally against an isolated PostgreSQL test database, use

```sh
cd backend
TEST_POSTGRES=1 .venv/bin/python -m pytest -q tests/test_game.py -k concurrent_award_finalization
```

SQLite verification passed 90 gameplay and room tests with seven PostgreSQL-only skips. The final focused award, scoring and gallery run passed 15 tests with one PostgreSQL-only skip. All 22 frontend tests, the production build and EN/ES/TR award render checks passed. The live PostgreSQL attempt was blocked by localhost socket permissions.

For browser acceptance, open a fresh revealed room and compare award ranks, bonuses and score-history entries. Reload after a late reaction change and check that the saved awards and leaderboard are stable.

### Host bonus missions

During active gameplay, the host can open **Missions → Assigned → Assign bonus mission** even at 3/3, or **Event → Assign bonus mission**, choose any active member and use the existing catalog or custom prompt form. Bonus missions and host evaluations appear under **Missions → Bonus Mission** and have their own notifications and pending tasks.

There is no daily completion cap. Each mission has 12 hours for photographic completion and 12 hours for host evaluation, capped at final activity close. Manual ratings award 1–5 points and valid unevaluated evidence falls back to +3. Assignment and evaluation give the host no points or inactivity penalty. Bonus activity and reactions on bonus photos are excluded from awards, ordinary statistics and compensation calculations. The existing gallery, private evidence replacement, deletion, reporting and retention flows apply.

Apply the additive table migration before restarting the backend.

```sh
cd backend
.venv/bin/alembic upgrade 0017_bonus_missions
```

On Render, use `python -m alembic upgrade 0017_bonus_missions` from the backend service directory with its configured production database.

Focused verification passed 23 SQLite regressions with two PostgreSQL-only skips, 28 frontend tests and the production build. The migration rendered PostgreSQL SQL offline. Live migration and multiplayer browser checks remain pending.

### Host ceremony and Trophy Room

At the scheduled revelation time, the final snapshot becomes ready for the host. The host opens the ceremony from Home and uses **Finish ceremony and publish results** on the final slide. Skip advances to that slide. Closing the ceremony returns the host to Home without publishing.

Participants see a waiting screen until publication, with status refreshed every eight seconds while visible and on return to the tab. After publication, all participants can open the Trophy Room and replay the ceremony. Award bonuses are +5 and nominations cover the top four competition positions, including ties, for newly finalized rooms. Joke awards give zero points. Historical snapshots retain their saved scores and nominations.

Apply revision `0016_final_publication` before restarting the updated backend. It adds a publication timestamp and marks existing finalized rooms as already published.

```sh
cd backend
.venv/bin/alembic upgrade 0016_final_publication
```

On Render, run `python -m alembic upgrade 0016_final_publication` from the backend service directory with its configured production database.

This phase implements frontend result hiding. Authenticated API responses still include finalized results before the host publishes them. Comprehensive backend filtering is deferred as requested.

Focused SQLite regression tests passed 11 tests with one PostgreSQL-only skip. Frontend tests passed 28 tests and the production build. Offline PostgreSQL migration SQL and SQLite historical-snapshot compatibility passed. Live PostgreSQL application and browser acceptance remain pending.

For acceptance, open the room in host and participant browsers after revelation. Check waiting, start the host ceremony, publish, and confirm that participants gain access after polling. Retry publication and verify that the saved bonuses and scores stay stable.

### The Grand Finale

- On the final room-local day, each active player can send up to 50 anonymous finale notes to other active players, including repeat recipients. The notes stay anonymous after the reveal. They can include any optional virtual gift from the ordinary note picker. Gifts appear in the Sweet Jar, the letter, and both note histories. Older finale notes use the envelope icon and can still be reported. From the finale onward, the jar uses one private inbox for both note types. Every received gift appears in one jar with a total above it. The chronological note history gives each gift a full-size selection target. Share My Jar includes every visible received gift from both note types, including repeated emojis and unread notes. The preview and both export formats fit the gifts to the glass. The jar loads the existing inbox pages automatically, and the export reuses the loaded collection without another request.
- Finale notes have no scoring impact and no effect on ordinary note quotas. The vote and the reveal have separate deadlines. Changes to those deadlines leave the activity cutoff and existing ballots unchanged.
- Home has separate progress, score and recipient cards. The score and recipient start hidden and can be revealed independently. Score history remains available. On the final day, use the Home shortcuts for voting and special notes.

Apply the migration before restarting the backend. Revision `0014_grand_finale` added the independent voting close and finale notes. Revision `0015_finale_note_gifts` adds a nullable gift field and preserves older notes.

```sh
cd backend
.venv/bin/alembic upgrade 0015_finale_note_gifts
TEST_POSTGRES=1 .venv/bin/python -m pytest -q tests/test_game.py -k 'finale or ballot'
```

On Render, run `python -m alembic upgrade 0015_finale_note_gifts` from the backend service directory with its configured `DATABASE_URL`.

Verification used `TEST_POSTGRES=0 .venv/bin/python -m pytest -q tests/test_game.py tests/test_rooms.py` (78 passed, 6 PostgreSQL-only skips, 1 existing Starlette warning), `npm test` (18 passed), `npm run build` and static EN/ES/TR render checks. PostgreSQL migration SQL rendered offline. A live PostgreSQL attempt failed with `Operation not permitted` on localhost, so migration and row-lock acceptance are pending.

The gift refinement passed 3 focused SQLite tests (1 PostgreSQL-only skip), 18 frontend tests, the production build, and EN/ES/TR picker and light/dark contrast checks. The migration preserved an existing note in SQLite and rendered PostgreSQL SQL offline.

For manual acceptance, use a room on its final local day with at least two signed-in members. Check that Home hides both private values independently, save and edit a vote before closing, and confirm that results stay hidden until reveal. Send repeated finale notes with and without gifts. Compare the sender’s Sent view with the recipient’s jar and letter, check the coral accent and form contrast in both color schemes, and confirm that sender labels stay anonymous after reveal. As host, adjust the upcoming schedule and confirm that it cannot reopen voting after the close.

For browser acceptance, open an inbox with more than 14 mixed notes and repeated emojis. Open gifts directly and through Note history on a narrow screen, and verify that reduced motion stops the floating effects. Compare Square and Story previews with the downloaded PNG and the native share sheet where supported. Individual gift exclusions still apply.

On December 24 and 25 in the room timezone, entering Home plays a four-second Christmas animation. It respects the device’s reduced-motion setting and uses local emoji and CSS.

Focused verification covered a 29-note mixed inbox, moderation, calendar boundaries, reduced-motion rendering, and the frontend production build. For browser acceptance, page between both note types, reread an opened note, and check Home entry and re-entry in both color schemes on an eligible room date.

### Home, awards and daily gallery

Home opens final results in a separate view. The Gallery tab opens to the latest published day and lets members browse or enlarge photos. Award tiles explain eligibility and show winner statistics, with all player statistics available through **Detailed information**. The first results visit celebrates once per room membership in this browser and respects reduced motion. Event retains voting and moderation, and the Memory album includes gathering photos.

### P4 verification

The isolated backend suite passed 36 tests with two PostgreSQL-only skips and one Starlette/AnyIO deprecation warning. The PostgreSQL upgrade SQL rendered offline. All 12 frontend tests and the production build passed. A temporary static rendering check covered 27 combinations of language, phase and view.

Live PostgreSQL and interactive acceptance remain pending. In separate profiles, edit a vote, leave another blank, check privacy before reveal, then verify ranks, assignment visibility and unchanged scores after refresh. Try a gathering upload before and after reveal, room isolation, reporting, withdrawal and the midnight cutoff. The injected-clock tests cover the 30-day purge without a public clock control.

Production: build the frontend, deploy the API, apply migrations, configure private object storage, configure exact CORS origins and HTTPS, verify retention cleanup and run a multi-player smoke test. No real player data in development seeds.

## Scope and success

The target is a quickly deployable portfolio prototype, not a production-scale social network. The expanded photo/moderation requirements mean a fully tested MVP may take more than a few hours. First prioritize a playable vertical slice; do not claim completion until the acceptance checks pass.

## In-app notifications

The header bell combines notifications from your active room memberships. It shows the latest 50 events and the total unread count. It refreshes every 30 seconds while the app is visible and on return. Use the message to open its room and view, or mark it as read without navigating. Events contain no note text, mission text or sender identity. Notifications begin with activity recorded after the update.

Revision `0007_notifications` adds the inbox table. Apply it before releasing the updated backend and frontend.

## Mission deadlines and score auditing

Missions have 12 hours from assignment to submit and another 12 hours from photo submission to evaluate. Both windows end no later than the final activity cutoff. Each giver can use three independent ordinary slots per room-local day. Unresolved missions can carry over and retain their deadlines without using the next day's slots. Eligible ordinary rejections and protected cancellations release a slot on the original assignment day. Automatic evaluation earns the recipient +3. The sender loses 2 points only after a full evaluation window with access to the photo.

Home and the Assigned tab use the server’s occupied-slot count and blocking reason. Ordinary rejections free their slot. The regular counter is separate from compensation progress on every day. The third ordinary rejection in the same pairing on the same local day closes new assignments and applies the existing −5 to each player once. The separate eight-attempt safety cap still applies.

The eligibility update required no migration. Seven focused SQLite tests, 22 frontend tests, static EN/ES/TR checks for Home and Assigned, and the frontend production build passed. Two PostgreSQL-only tests were skipped. For manual acceptance, leave one mission awaiting evaluation, reject another, and check that both screens show an open replacement slot until the rejection limit is reached.

Revision `0013_parallel_missions` replaces the unique pending-mission index with a non-unique lookup index. Apply it before starting the updated API with `(cd backend && .venv/bin/alembic upgrade 0013_parallel_missions)`. In production, run `(cd backend && python -m alembic upgrade 0013_parallel_missions)` with the intended production `DATABASE_URL` already configured. The change applies to ongoing rooms without rewriting missions, assignments, settlements, or historical scores.

Use **Replace photo** on a submitted ordinary or compensation mission while it is unrated, unblocked and still within its original completion window. The original photo stays until the new upload succeeds. Replacement keeps the original submission date and evaluation deadline. If the reviewer had the previous version open, refresh the room before rating. **Delete my photo** still permanently closes an unrated submission.

Existing pending missions keep their original assignment and submission timestamps. The first settlement under the updated API applies the new deadlines to those timestamps. Already elapsed deadlines settle at that pass. Existing resolved missions, ratings and posted score events retain their historical values. Revision `0008_mission_resolution` adds a nullable resolution timestamp. Historical rows without a rejection timestamp use their original assignment day for ordinary-rejection counting.

Select the score on Home to view earned points, penalties and the event ledger. Room hosts can select another room participant. Audit rows show event types and times without actor, counterparty, mission or note details.

### One-time correction for room 8XE4T7

Apply this separately from the schema migration. Release the updated API first so new missed evaluations already cost 2 points. The correction is allowed from the room's start through the voting window, before reveal. It locks that room and adds +3 for every original −5 missed-evaluation event that lacks a corresponding adjustment. Original events stay intact, so the Missing Judge statistic still counts the missed evaluations. The reveal sums all events to compute standings and score-based awards.

Run from the repository root using a securely configured PostgreSQL service named `secret-friend-prod`. Preview must show `eligible = true` before execution. Verify `missing_or_wrong = 0` after execution. The verification rank uses current scores before final identity points.

```sh
PGSERVICE=secret-friend-prod psql -X -v ON_ERROR_STOP=1 -f ops/sql/preview-8XE4T7-rating-correction.sql
PGSERVICE=secret-friend-prod psql -X -v ON_ERROR_STOP=1 -f ops/sql/apply-8XE4T7-rating-correction.sql
PGSERVICE=secret-friend-prod psql -X -v ON_ERROR_STOP=1 -f ops/sql/verify-8XE4T7-rating-correction.sql
```

## Second Reviews

In Received Missions, a manual rating can be sent for one anonymous second review within 12 hours. The randomly selected reviewer finds the prompt and photo in the purple **Second Reviews** tab. Both windows close by the final activity cutoff. The definitive rating is the average of the two ratings, with half points rounded up. Score history shows any difference as a separate adjustment. Creative Soul uses the definitive manual rating. Reviewers earn no points.

Review screens have no attribution fields. Once the submission day closes, the reviewer can recognize the photo in the same attributed gallery that other room members see. Safety reports, withdrawals, suspension and expulsion revoke pending review access and preserve the original rating.

Revision `0009_second_reviews` adds the review table. Apply it before releasing the updated backend.

## Compensation missions

The **Compensation Missions** tab gives players a separate set of scoring opportunities when they received fewer than three valid ordinary offers. Ordinary rejections and unfinished offers count once, on their assignment day. Protected cancellations do not count. The old +5 reward remains in historical score events. The new rule starts on the first full room-local game day after revision `0010_compensation_missions` is applied. Apply the migration immediately before updating the API and restarting any settlement worker.

Up to three missions are issued per qualifying day, for the next day. The final day's extra batch opens six hours before activity cutoff, or at midnight if the final window is shorter. These missions leave all three regular slots available under the ordinary assignment and rejection rules. The previous day's batch remains available. Valid photos earn 1–5 points from an anonymous evaluator, or +3 if the deadline elapses or nobody is eligible. A blocked photo cannot be evaluated. A report that is dismissed after the review deadline can still allow automatic evaluation before final activity closes. Pending reports at that cutoff receive no reward.

The independent quota is covered by regression tests with one, two, and three pending final-day compensation missions, and with a compensation photo awaiting review. The focused SQLite run passed 24 tests with one PostgreSQL-only skip. All 22 frontend tests, EN/ES/TR counter render checks, and the production build passed. For manual verification, open Assigned on the final day after compensation opens and assign through 3/3 while the recipient still has pending compensation missions.

Until the submission day closes, evidence is private to the uploader, the assigned evaluator and authorized moderation reviewers. Eligible photos then appear in the room gallery and are purged with existing photo retention. Compensation completions count toward completion and performance awards. They do not affect ordinary mission limits, rejections or commitment statistics.

See [Production deployment](DEPLOYMENT.md) for hosting configuration and remaining launch gates.
