# Implementation plan

Status: P0 complete. P1 awaits manual multiplayer verification. P2 through P4 implemented. PostgreSQL and browser acceptance remain pending. Deliver one vertical slice at a time. The original few-hour goal is a prototype target, not a guarantee for the expanded MVP. No phase may silently relax authorization, anonymity, deadline or privacy requirements.

## P0 — Foundation (complete)

Backend pytest (1), frontend tests (3) and the production build passed. Safari confirmed the live API connection and EN → ES → TR → EN switching. Tests cover HTTP errors and malformed responses. PostgreSQL health and Alembic were manually confirmed. The owner ran `SELECT 1` through the backend and confirmed the result was `1`.

- [x] Initialize backend/frontend, Git ignore, environment examples, local PostgreSQL setup, migrations and health endpoint.
- [x] React shell, responsive layout, EN/ES/TR translation bootstrap, API client and error handling.
- [x] Configure test runner, injectable clock and local fixtures. Document actual startup commands.
- Acceptance: clean local setup, API health, frontend communicates with API, three language switches, tests pass; no deployment or gameplay yet.

## P1 — Rooms and identity

Use the documented defaults for case-insensitive nicknames, 500-character wishlists, optional physical gifts, accepted secondary moderator and scheduled midnight start. The draw locks membership before the selected date. Each player can still edit their wishlist until midnight. The API derives activation from the room calendar and the committed draw. Voting and reveal times are configuration only in P1.

- [x] Create/join/lobby, nickname/avatar, wishlist, gift budget/currency, date/timezone and reveal settings, host and secondary moderator.
- [x] Session authentication, shared room invitation and membership lock on draw. P1.2 supersedes the original credentials.
- [x] Transactional derangement and personal dashboard with recipient only.
- Acceptance: four test participants join and log back in, no self/duplicate recipients, unauthorized room access denied, concurrent start/join safe, no hidden giver identifiers in payloads, role conflict checks.

Original P1 verification covered four-player registration and session replacement, stale credentials, role conflicts, invitation isolation, capacity, rollback, private responses across local midnight, room-scoped constraints and randomized draws for sizes 4–20. All six frontend tests and the production build passed. Safari confirmed the translated room forms and Swagger listed the routes.

- [x] The owner applied `0001_rooms` locally with Alembic. All 17 PostgreSQL room tests passed in 1.46 seconds, including concurrent join and draw, with one non-blocking deprecation warning.
- [ ] Complete the [manual four-player check](README.md#remaining-manual-four-player-check) in separate browser profiles. Verify invitation preview, joining, login, moderator acceptance, draw locking and private matches at room-local midnight.

## P1.1 — Room authentication refinement (superseded)

Revision `0002_passwords` introduced room passwords. P1.2 replaces those credentials and the administrative reset flow. Keep this revision in the migration chain.

## P1.2 — Global accounts and room navigation

- [x] Global username/password, owner-only recovery codes, persistent session, logout and multiple room memberships. Each legacy player retains a distinct identity.
- [x] Join-first landing page, header login, six-character room codes, invitation autofill and contextual login/registration. Ordinary login opens a sole room. Returning authenticated visitors see My rooms. The public connection diagnostic is removed.
- [x] Isolated backend tests passed (20 passed, one PostgreSQL-only skip, one deprecation warning). All 11 frontend tests and the production build passed. Populated migration coverage includes colliding nicknames and assignment preservation.
- [ ] [Apply revision 0003_accounts and run PostgreSQL tests](README.md#upgrade-existing-rooms). The developer must confirm the live result.
- [ ] Complete [manual four-player checks](README.md#remaining-manual-four-player-check) including multi-room navigation, recovery and role isolation.

## P2 — Playable core
- [x] Daily note and sweets, mission catalog (seed initially), random/selected/custom missions.
- [x] Sequential mission state machine, ordinary/protected declines, photo upload, evidence rating and score ledger.
- [x] Day cutoff settlement and limits, expiry and fallback ratings.
- Acceptance: one note/day; three ordinary assignment slots per day, no daily completion limit; three ordinary declines block further assignments; mixed five-attempt case works; outstanding ratings do not block assignment; unfinished mission earns zero; fallback +3/−2 with exemptions; duplicate calls/concurrent writes do not duplicate rewards; photo access limited to pair before cutoff.

P2 uses the development seed, PostgreSQL-backed private JPEGs and the documented scoring defaults. A protected cancellation reverses the assignment point and never counts as an ordinary decline. When no valid assignment remains after protected cancellations, compensate the recipient without attributing responsibility to the sender pending review. The API checks deadlines every minute and catches up on access.

- [x] Isolated backend suite passed 24 tests, with two PostgreSQL-only skips and one deprecation warning. Coverage includes mixed attempts, ordinary and protected declines, metadata removal, pair and room authorization, duplicate writes, repeated settlement, expiration and the final-day cutoff. All 12 frontend tests and the production build passed.
- [ ] [Apply revision 0004_gameplay and run PostgreSQL tests](README.md#upgrade-existing-rooms), including concurrent ratings and join/draw. Only offline SQL generation and isolated migration fixtures have been verified for P2.
- [ ] Complete [manual P2 multiplayer verification](README.md#p2-verification) in separate browser profiles.

## P3 — Daily experience and moderation

Use independent random photo IDs for stable daily ordering. Apply the documented retention default from the scheduled local reveal time. Safety reports use optional categories, with anonymous review and confirmed expulsion. Existing global accounts retain access to other rooms after signing in again.

- [x] Daily gallery, uploader attribution only; private photos and metadata stripping.
- [x] Report queue, conflict routing, warning/removal/expulsion and relationship suspension.
- [x] Minimal scheduled settlement and retention cleanup plus catch-up on request.
- [x] Isolated backend suite passed 31 tests with two PostgreSQL-only skips and one deprecation warning. All 12 frontend tests and the production build passed. Alembic rendered the PostgreSQL SQL offline.
- [ ] Apply revision `0005_moderation`, run the live PostgreSQL tests and finish [manual multiplayer checks](README.md#p3-verification).
- Acceptance: gallery hidden until cutoff; no sender, mission text, rating or timestamps exposed; cross-room access denied; safety declines penalty-free; moderator cannot rule on own report; expelled token revoked; innocent roles protected.

## Game navigation refinement

Keep the four game sections separate from the room profile. Show each participant their own sent notes and allow avatar changes within the selected room. The profile supports room display-name changes, 16 avatars and wishlist edits during play. Targeted room tests and the frontend production build passed.

The mobile bottom bar and desktop navigation are implemented in EN/ES/TR. The isolated backend suite passed 31 tests with two PostgreSQL skips. All 12 frontend tests, the production build and 21 static room view and language checks passed. Browser layout and interaction checks remain manual.

## Surprise Jar

- [x] Received notes use the supplied transparent jar with 14 responsive positions, a letter dialog, local opened days per room membership and a chronological alternative. Sent notes support 32 optional emoji gifts. The existing API and database column are reused.
- [x] Production build and 12 frontend tests passed. Isolated gameplay tests passed 11 with one PostgreSQL-only skip. Static rendering checks passed for 0–14 gifts across EN/ES/TR and three membership contexts, including repeated gifts and non-overlapping positions.
- [ ] On mobile and desktop, open repeated gifts by touch and keyboard, close with Escape, refresh to check read status and try the history and report controls.

## P4 — Final experience

Use the configured final-day activity cutoff for voting and meeting uploads. Freeze scores and awards at the scheduled reveal. Keep meeting uploads open until local midnight. Use the documented award thresholds, shared ranks and room setting for humorous awards (off for existing rooms, enabled by default and disclosed before joining in the new room UI). The original mission records did not distinguish unanswered from accepted expirations, so only recorded acceptances count for Procrastinator.

- [x] Final voting window, guess/unknown and optional favorite vote, reveal transaction, leaderboard and 17 awards.
- [x] Optional meeting photo upload and chronological private album; 30-day expiry.
- [x] Isolated backend suite passed 36 tests with two PostgreSQL-only skips and one deprecation warning. Verified deadline boundaries, ballot edits and privacy, once-only scoring, all 17 award IDs, ties, suspension, meeting photo access and expiry. Alembic rendered the PostgreSQL upgrade SQL offline. All 12 frontend tests, 27 static EN/ES/TR view checks and the production build passed.
- [ ] Apply revision `0006_finale`, run the PostgreSQL suite and finish [manual multiplayer verification](README.md#p4-verification).
- Acceptance: no early voting/results; guesses private until reveal; correct guess applies ±2×days once; no guess/abstention no penalty; ties and award eligibility tested; meeting photo no points; expiration revokes access and cleans storage.

## P4.1 — Home, awards and daily gallery

- [x] Home hosts the daily gallery and the shortcut to the dedicated results view. Added award details, first-visit celebration, and photo enlargement.
- [x] Production build, 12 frontend tests and static EN/ES/TR render checks passed. Interactive gallery and modal checks remain manual.

## Compensation missions

Revision `0010_compensation_missions` records when the new rule activates. The application generates system missions for daily shortages, issues an extra final-day batch and uses private anonymous photo evaluation. Previously settled +5 rewards remain in score history.

### Daily gallery follow-up

- Verified existing final-day publication at 18:00 and 17:45 room-local time through the gallery feed, image endpoints, reactions, repeat settlement and final awards. Focused SQLite verification passed 13 tests with one PostgreSQL-only skip. No runtime change or migration was required.

- [x] Closed-day gallery entries are shared across active room members and include valid ordinary and compensation evidence regardless of ratings or reviews. Dates use the room's local submission day.
- [x] Isolated tests verified a 27-photo Day 2 fixture across multiple viewers, compensation evidence, cross-room access and moderation. Targeted backend tests, frontend tests and the production build passed. Hosted verification for room `8XE4T7` remains pending.
- [x] Added a carousel with adjacent preloading, authenticated room-memory caching and anonymous reactions and comments. Verified with 28 targeted backend tests and 16 frontend tests. The production build and offline PostgreSQL migration rendering passed. Live migration and browser checks remain pending.

## P5 — Release verification

Deployment setup is documented in [DEPLOYMENT.md](DEPLOYMENT.md). Pages uses a public API origin and Render allows exact frontend origins. Release still requires an approved catalog, private object storage integration, offline cleanup scheduling and hosted acceptance.
- [ ] Complete and review 100–200 translated missions; replace seed with approved catalog (owner review required).
- [ ] Complete localization, responsive checks, accessibility basics, error/loading states and essential integration tests.
- [ ] Verify current hosting limits, cost, secrets, database/storage backups as appropriate, CORS, HTTPS, scheduled cleanup support; deploy only with user approval.
- [ ] Smoke test a complete room with four simulated users and injected dates; test real production access with separate disposable room. Verify image cleanup and no public buckets.
- Acceptance: owner approves catalog; all critical tests pass; actual working URLs and setup instructions recorded; no production demo bypass. If deployment blocked, report exact blocker, do not claim release.

## P6.1 — Backend performance

- Read-only gallery, image and inbox requests use a consistent authorization snapshot without taking gameplay row locks. Dashboard reads reuse mission and note data, moderation loads report content in batches, and rollover inserts compensation, notifications and daily score events in batches.
- The 20-player SQLite benchmark measured 32 → 21 SQL statements for a warm player dashboard, 43 → 24 for a host with eight pending reports, and 142 → 34 on the first request after rollover. PostgreSQL lock and concurrency verification remains pending because local socket access was blocked.

## P6.2 — Gallery isolation and photo optimization

- The Gallery tab owns its feed and image requests. The grid loads private thumbnails and the carousel loads the selected full image. Revision `0012_gallery_thumbnails` adds nullable storage fields. The optional maintenance pass defaults to preview and backs up original JPEGs before replacing them.
- Verified with 28 targeted SQLite tests, 18 frontend tests, the production build and offline PostgreSQL migration rendering. Live migration and hosted image sizes remain unverified.

## Independent ordinary mission slots

- Three ordinary assignment slots per room-local day can be used in parallel. Earlier pending missions retain their deadlines and leave the new day's slots available. Assignment still uses the room lock and unique attempt IDs. Revision `0013_parallel_missions` removes the former single-pending constraint without rewriting data.
- Verified with 26 focused SQLite tests, 18 frontend tests, static EN/ES/TR progress checks and the production build. The PostgreSQL migration SQL rendered offline. Live migration and row-lock concurrency tests remain pending.

- Mission assignment writes and both frontend views now share the same eligibility reasons. Rejected missions release ordinary slots after the final-day compensation checkpoint. Verified with seven focused SQLite tests, 22 frontend tests, EN/ES/TR render checks and the production build. Two PostgreSQL-only tests were skipped. No migration was required.

- Final-day compensation batches and ordinary assignment slots are independent. Regression tests cover one, two, and three pending compensation missions, the ordinary quota and the rejection limit. Verified with 24 focused SQLite tests, 22 frontend tests, EN/ES/TR render checks and the production build. One PostgreSQL-only test was skipped. No migration was required.

## The Grand Finale

- Implemented final-day anonymous notes with a 50-note transactionally enforced quota, a paginated Sweet Jar and existing moderation and notifications. Ordinary note quotas, scores and assignments are preserved.
- Added editable final-day ballots, host controls for upcoming closing and reveal times, and compact private Home cards. Revision `0014_grand_finale` preserves the legacy voting close for existing rooms and leaves the activity cutoff unchanged.
- Verified 78 SQLite tests, 18 frontend tests, the frontend production build, EN/ES/TR static renders and offline PostgreSQL migration SQL. Live PostgreSQL migration, the concurrent final-slot test and manual multiplayer checks are [pending](README.md#the-grand-finale).

- The finale note form now shares the ordinary gift picker. Gift IDs appear in private sent and received histories, with an envelope fallback for existing notes. Revision `0015_finale_note_gifts` passed the SQLite compatibility check and PostgreSQL offline SQL rendering. Focused verification passed 3 SQLite tests, 18 frontend tests, EN/ES/TR picker and contrast checks, and the production build.

## Sweet Jar and Christmas Home

- The combined private inbox keeps both note types accessible with newest-first pagination, preserved read keys and the existing moderation filters. Home reuses the confetti effect for Christmas on December 24–25 in the room timezone.
- Four focused SQLite tests and 18 frontend tests passed. The PostgreSQL-only concurrency test was skipped. The production build and static timezone and reduced-motion checks passed. Browser acceptance is pending. No schema change was needed.

- Share My Jar exports gifts from the complete combined inbox and packs larger collections inside the original artwork. Verified in 20 frontend tests and the production build, including a 964-gift layout and repeated emojis drawn in both formats. The focused SQLite test verified exact gift projection and moderation for 29 mixed notes. Native browser sharing remains a manual check.

- The interactive jar now lays out the full mixed inbox at once with the same packing used by exports. Existing API pages load four at a time in the background, and the chronological history remains a full-size selection alternative. Verified in 22 frontend tests, EN/ES/TR static rendering, and the production build. Manual browser interaction remains pending.

## A1 awards engine

- Finalization aggregates room activity, ranks nominees and ties, posts positive bonuses, and writes the ranked leaderboard and award results in the existing snapshot transaction. Previously finalized rooms retain their saved awards. No migration is needed.
- Definitions for commitment, missing opportunities and meaningful activity are recorded in [Scoring](docs/SCORING.md#a1-awards).
- Verified 90 SQLite gameplay and room tests, 15 focused regressions, 22 frontend tests, the production build and EN/ES/TR result rendering. The rollback regression confirmed that a failed reveal preserves no partial award events. PostgreSQL concurrency remains pending because the sandbox denied the local connection.


## A2 The Grand Ceremony

- The fullscreen reveal story consumes the saved A1 snapshot. It separates nominations, winners, joke awards and the final leaderboard, with playback controls and a Trophy Room handoff.
- Verified in 25 frontend tests and the production build, including EN/ES/TR render checks and saved ties, scores and nominations. Interactive browser acceptance remains pending because the managed browser was unavailable. No API or schema change was needed.

## A3 The Trophy Room

- Home opens the permanent results view after reveal. The saved leaderboard, shared podium, personal trophies and award details use the A1 snapshot. The ceremony can be replayed and the existing score audit opens on demand.
- Verified with 27 frontend tests and the production build, including EN/ES/TR rendering, shared ranks, saved award points and the Home reveal gate. Browser interaction remains a manual check. No API or schema change was needed.

## Host ceremony publication refinement

- New finalizations award +5 per positive trophy and nominate through competition rank 4. Historical snapshots retain their saved scores and nominations.
- Only the host can start the unpublished ceremony. Participants wait until the host publishes, then gain replay and Trophy Room access. Revision `0016_final_publication` preserves access to previously finalized rooms. Backend result filtering remains deferred.
- Eleven focused SQLite regressions passed with one PostgreSQL-only skip. Twenty-eight frontend tests, the build, offline PostgreSQL migration SQL and SQLite legacy-publication compatibility passed. Live migration and interactive acceptance remain pending.

## Host bonus missions

- Missions → Assigned now exposes the host form at 3/3. All valid uploads remain available through their own deadlines. Verified with 11 focused SQLite regressions, EN/ES/TR component rendering checks and the frontend production build. No additional migration.

- Hosts can assign multiple independent missions using catalog or custom prompts. Shared evidence and rating handlers preserve private access, replacement, moderation, fallback scoring and gallery publication. Bonus missions are excluded from ordinary limits, compensation and award statistics.
- Revision `0017_bonus_missions` adds a separate table. The focused run passed 23 SQLite tests with two PostgreSQL-only skips. All 28 frontend tests and the production build passed. Live migration and browser acceptance remain pending.

## Minimal implementation design (proposed)

Use SQLAlchemy models and Alembic migrations. Keep services focused on rooms/auth, missions, scoring/settlement, moderation and results. No generic game engine.

| Entity | Responsibility / constraints |
|---|---|
| rooms | invite code, state, duration, timezone, dates, budget, admin/moderator |
| accounts | unique username, password hash, session and recovery digests |
| participants | account, room, nickname, avatar, wishlist, role, unique membership per room |
| assignments | room, giver, recipient, suspended; unique giver and recipient per room |
| notes | assignment, game day, text, sweet; unique assignment/day |
| missions | assignment, game day, text snapshot, catalog ID, status, rating, timestamps; single unresolved mission per assignment/day |
| photos | room, uploader, mission or meeting, private object key, publication/removal/expiry |
| score_events | room, participant, event key, amount, day; unique idempotency key |
| votes | participant, suspect, favorite; unique participant per room |
| reports | room, target, reason, state, moderator action, private audit fields |

Use composite room-scoped foreign keys or equivalent validated constraints to prevent cross-room references. Use row locks/transactions for game start, mission transitions and settlement. Keep tokens and private object keys out of public serializers. Use stable error codes translated in frontend.

Suggested REST groups: `/rooms` (create/preview/join/start), authentication (registration, login, logout, owner recovery), `/game/me`, `/game/notes`, `/game/missions` (list/assign/accept/decline/submit/rate), `/game/gallery`, `/game/reports`, `/game/vote`, `/game/results`, `/game/album`, `/health`. Derive participant from authenticated session, never from arbitrary actor IDs. Exact endpoint shapes can be determined in each phase and documented via OpenAPI.

Photo limits (proposed): JPEG/PNG/WebP input, max 5 MB uploaded, re-encode to JPEG or WebP max 1600 px long edge; one evidence photo per mission and max 10 meeting photos per participant. Validate decoded dimensions and enforce storage quota, clean orphan uploads. Use short-lived signed URLs, max 5 minutes, never extending beyond access deadline. Restrict CORS to approved origins. Development uses local storage adapter or isolated private bucket; production uses Supabase private storage. No video or arbitrary files.

## Verification matrix

- Draw invariant for 4 and 20 players; randomized runs and reciprocal-pair possibility.
- Global login, owner recovery and session revocation, invite vs participant access; request authorization for every object.
- Day boundary and timezone including DST; final-day shorter activity window; no clients online at cutoff; retries and concurrent settlement.
- Mission transition tests: ordinary rejection replacement, 3 rejections, 3 completions, mixed 5 attempts, protected cancellation, accepted expiry, unrated evidence, rating race.
- Ledger exact amounts and idempotency; negative totals; suspended exceptions; guess scoring for 5/7/14 days.
- Gallery and report privacy; image validation and stripping; signed URL access; removal and 30-day purge.
- Final votes, unknown, abstention, ties, award eligibility and no premature disclosure.
- EN/ES/TR key parity and basic mobile keyboard/touch flow.

## Owner review items (nonblocking defaults unless stated)

The numeric values −3 / +5 / −5 for missed assignment, no received mission, and triple rejection are proposed; +3/−2 applies after the full evaluation window. Assignment reward on ordinary rejected missions, final-day schedule, start timing, gift-exchange toggle, award thresholds, storage limits and moderation edge cases are defaults documented in the rules. Review before P2/P3 as relevant. Complete catalog approval is a release blocker, not a P0 blocker.
