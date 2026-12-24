# Game rules — MVP

Status: baseline for implementation. Explicit decisions are normative; items marked **default** are proposed resolutions of remaining edge cases and should be reviewed by the owner. Numeric scoring is defined only in SCORING.md.

## Room and participants

- 4–20 participants at start; 5–14 configurable game days. Private invitation link. Joining is closed once the draw starts.
- Creator is host/admin and also a player. Designate a distinct secondary moderator before starting; moderator accepts the role. Both have normal gameplay roles.
- Each participant enters a nickname and emoji avatar; optional gift wishlist. Players can edit their room nickname and save or clear a wishlist of up to 500 characters from their profile, including during play. The wishlist is private to its owner and their assigned giver once play starts.
- Creator sets minimum and maximum physical gift budget and currency before start; visible before joining, frozen at start. **Default:** physical exchange can be disabled; budget required if enabled, 0 ≤ min ≤ max, max > 0. No scoring effect, payment or currency conversion.
- Each player uses one global account with a unique case-insensitive username and a confirmed password of at least eight characters. An account can participate once in each of multiple rooms. Each room retains its own case-insensitive unique nicknames, avatars, wishes and roles. A six-character room code or shared invitation identifies a room for joining. Login never requires an invitation and remains available after the draw.
- Sessions persist until logout, replacement or recovery. Only the account owner uses a private recovery code to replace a forgotten password. Successful recovery replaces the code and revokes the old session without changing room memberships or assignments. Room roles grant no account recovery privileges.
- Admin cannot see all assignments, private notes, private guesses or edit scores arbitrarily.

## Draw and lifecycle

Every player gives to exactly one other player (Secret Friend role) and receives from exactly one other player (Cool Friend role). No self assignment. **Default:** cryptographically secure random permutation with rejection of fixed points (derangement); reciprocal pairs allowed, no single-cycle requirement. Generate once atomically; do not redraw after start. Only show each player their own recipient and recipient wishlist.

Room states: lobby → active → voting → revealed → archived/expired. **Default:** start on a host-selected date at local midnight; start the draw in lobby before that date, freeze membership, expose assignment only at game start. One IANA timezone per room, calendar dates rather than fixed 24-hour intervals. The final day has separate activity cutoff, voting close and reveal times (18:00, 19:00 and 20:00 local in the new room form). Voting opens at local midnight. Require valid times within final day. All prior days close at next local midnight. Last-day penalties are assessed at activity close; display deadlines clearly. No scheduled vote results before close. Backend settles overdue transitions on access and via scheduled job. Meeting uploads open at the final activity cutoff and remain open until the end of the last day (default). Album read access lasts until 30 days after reveal.

## Daily note and sweets

Optional one anonymous note per sender per game day, to assigned Cool Friend only. Non-empty text; optional predefined sweet asset (donut, candy, chocolate, coffee etc.). No extra sweet points. **Default:** max 500 characters, no free-form chat, replies, media attachments, or edits after sending. The one-note limit supersedes earlier brainstorming about chat.

On the final calendar day in the room timezone, each active participant may send up to 50 special notes to other active participants, including repeat recipients. Special notes can carry the same optional virtual gifts as ordinary notes. They have no scoring effect and use a separate quota. They remain anonymous after reveal and follow the same safety-report workflow as ordinary notes.

## Missions

A Secret Friend is expected to assign at least one mission each eligible day. They may choose a predefined mission, request a random catalog mission, or enter a custom challenge. Catalog will contain 100–200 reviewed missions with EN/ES/TR text; example data is for development only. Custom text is displayed as written. **Default:** 300 characters, no repeats of the same catalog mission to the same recipient within a game if alternatives exist; random selection can be previewed before sending.

Each giver has three independent ordinary assignment slots per room-local day. Offered, accepted, submitted, rated and expired missions use a slot on their assignment day. Ordinary rejections and protected cancellations release that day's slot for an eligible replacement. Earlier assignments never use today's slots, even while pending. The third ordinary rejection closes new assignments and further ordinary rejections in that pairing for the day. Already assigned missions may still be completed within their individual deadlines without a daily completion cap, or safely declined. The rejection limit applies on the day of the action. **Default:** cap total assignment attempts including cancelled/reported ones at 8 per day as an abuse guard. All daily limits reset next game day.

State flow:
- `offered` → `accepted` → `submitted` (one photo) → `rated` (integer 1–5).
- `offered` or `accepted` → `rejected` (ordinary or protected decline); ordinary rejection allows replacement subject to limits. A player may decline without having to justify a safety concern.
- `offered`/`accepted` → `expired` 12 hours after assignment or at the final activity cutoff, whichever comes first. Unfinished and unanswered missions have no completion points or rejection penalty.
- `submitted` → `auto_rated` 12 hours after submission or at the final activity cutoff, whichever comes first. Recipient +3, sender −2 only if the full evaluation window elapsed and moderation did not block access. No rating changes after settlement (default).
- Serious report → `under_review`/`cancelled` as appropriate; see moderation. Do not force an unsafe task to be completed.

Photo evidence is mandatory for completion, one per mission. Sender can see their own recipient's submission and rate it; receiver sees their own rating. An uploader can replace an unrated, unblocked photo before the original completion deadline. This applies to ordinary and compensation missions. Replacement preserves the original submission and evaluation timing. A rating must refer to the current photo. Permanently deleting an unrated photo closes the submission. **Default:** valid evidence earns at least 1 point, no rating 0, no AI verification. Record submission and rating separately. If a mission is not rated by its evaluation deadline, settle it automatically even if nobody is online. Daily notes and assignment attempts still reset at local midnight. Ordinary rejections count on their local rejection day. Carryover, compensation and host bonus submissions never block another upload. Carryover missions leave the new day’s assignment slots available. A recipient can request one second review of a manually rated mission within 12 hours of its rating and before final activity cutoff. The system randomly assigns an active participant other than the giver or recipient. The reviewer sees the mission and photo, with no original rating or identity fields, and has up to 12 hours before the final cutoff. Pending reviews expire without changing the score when access is withdrawn, moderation blocks the photo, or an involved participant is expelled. Reviews do not block or count toward ordinary missions.

## Compensation missions

From the first full room-local game day after activation, replace the former +5 no-mission reward. At closure, count the day's valid ordinary offers once by assignment day, including ordinary declines and unfinished missions. Issue one catalog mission per missing opportunity below three for the following day. Suspended relationships retain their exemptions and receive no recurring compensation.

On the final day generate an extra batch for missing opportunities six hours before activity closes, or at local midnight if the activity window is shorter. Preserve the previous day's batch. Each batch has at most three missions. All three ordinary assignment slots remain available on the final day under the ordinary assignment and rejection rules. Compensation missions use a separate counter, expire at the end of their designated day if unfinished and require photo evidence. The system assigns another active participant to evaluate anonymously within 12 hours or before final cutoff. Valid unevaluated submissions receive +3 at their deadline or immediately if nobody is eligible. Moderated evidence is ineligible while blocked. Compensation evidence remains private to the uploader, assigned reviewer and authorized safety reviewers.

## Host bonus missions

During active gameplay, the host can assign catalog or custom bonus missions to any active member, including themselves. Bonus missions have independent 12-hour completion and evaluation windows, capped at final activity close. They do not use ordinary or compensation quotas. Evidence is required and the host evaluates it. Ratings award 1–5 points, with the existing automatic +3 fallback and no reviewer points or assignment points. Bonus activity and its reactions are excluded from awards and compensation calculations. Photos publish on their submission day under the gallery's existing privacy and moderation rules.

## Daily gallery and memory album

After each activity cutoff, publish ordinary and compensation mission evidence to all active room members, grouped by the room-local date of submission. Pending ratings and second reviews do not delay publication or change who receives gallery entries. The gallery shows **only the uploader's name and avatar** plus the photo. It omits mission text, sender identity, ratings, submission times and review identifiers. Use a stable shuffled order per day. Keep unpublished, reported, removed and expired content hidden. Before publication, evidence access is limited to the mission participants and authorized reviewers. Review screens stay anonymous, but once a photo is published, a reviewer may recognize it in the gallery. Strip EXIF and GPS metadata. Warn users that image content itself may reveal personal information and never require faces, IDs, addresses or intimate images.

Album includes daily galleries and optional final meeting photos, grouped chronologically. Meeting photos carry no points or ratings. **Default:** keep the same minimal attribution after reveal; no automatic mission text disclosure. Private room-only viewing. Players may request removal of their own photos; remove access immediately, delete object through retryable cleanup. No public sharing or export in MVP. At 30 days after reveal, revoke album access and purge image objects and image references; retain minimal non-photo game results only (default). Disclose retention before uploads.

Active room members can leave one changeable reaction (😡 🤮 ❤️ 😂 😕) per visible photo and post anonymous comments of up to 300 characters. Room members see aggregate counts, their own selection and anonymous comment text. Author IDs stay private. Authors can delete their own comments. A safety report hides a comment pending review, and eligible moderators can dismiss the report or remove the comment under the existing conflict rules. Reactions and comments award no points and follow the photo's visibility and retention.

## Voting and reveal

Voting opens at room-local midnight on the final day. Each player can save and change one guess or select ‘I don’t know’, and optionally vote for a favorite friend other than themselves. Answers lock at the voting close, which is independent of the mission activity cutoff. The last saved answers determine results. Missing guesses are unknown and missing favorite votes are abstentions. At the scheduled revelation, settle final scores once and make the ceremony ready for the host. The host publishes the saved results from the ceremony. Until publication, the results screens show a waiting message to other participants. After publication, members can open results and replay the ceremony. Previously finalized rooms remain published. Hosts may edit upcoming deadlines, with revelation after the voting close and activity cutoff. A closed ballot and completed revelation cannot be reopened. Existing rooms retain their previous reveal-time voting close until the host changes it. Expelled or suspended relationships keep their existing exemptions.

## Moderation and safety

- Ordinary decline: dislike, inconvenience or difficulty; counts toward ordinary rejection limit. Optional feedback, not an admin case by default.
- Protected decline/report: coercion, sexual content, harassment, discriminatory requests, privacy invasion, illegal/dangerous activity or other safety concern. No rejection penalty or obligation to provide sensitive evidence. Cancel/block mission immediately for recipient; allow safe replacement where eligible. Reporter may optionally give a brief reason.
- Admin reviews redacted mission text and reason, without sender/reporter names by default. Secondary moderator handles conflicts (admin involved in case); backend checks conflicts before granting access. Never show unrelated conversations or assignments. If both moderators are involved, default: leave report unresolved, protect recipient, block offending content and do not impose discretionary sanctions; escalate to room cancellation if necessary.
- Distinguish ordinary dislike feedback from serious misconduct. A rejected report does not automatically punish someone for making a good-faith safety report. Deliberate abuse of reporting may be reviewed separately; no automatic retaliation.
- **Default moderation actions:** dismiss/resolve report, remove mission or photo, warning, revoke associated assignment reward for substantiated misconduct, expel for serious/repeated misconduct. Audit actor, reason, action and time privately; do not expose audit identities publicly. No arbitrary numeric score editing. Expulsion authority requires confirmation; backend can execute without revealing hidden relationships. Identity may be inferred from content and cannot be guaranteed absolutely.
- Photo reports available from gallery and evidence view. Remove/suppress unsafe content pending review. Private note reporting also supported as a basic safety control (default).
- No AI moderation or public discovery; private trusted groups. Not designed for unsupervised child use. No sexual or dangerous tasks in catalog.

## Expulsion

Confirmed: no redraw. Suspend incoming and outgoing relationships of expelled player, revoke credentials and access. Other players retain unrelated roles. Innocent players are exempt from missing-send/receive and other penalties caused by suspension. **Default:** no recurring compensation for suspended relationships to avoid farming; preserve earned legitimate points; submitted evidence auto-settles fairly without punishing innocent players; expelled participant excluded from standings, votes and awards. If remaining active group falls below 4, admin may end early without identity scoring (default); no automatic reassignment. Clearly mark affected awards/guess options unavailable.

## UI and localization

Mobile-first: join/lobby, home with recipient/wishlist and personal score, notes, missions (assign/receive/rate), daily gallery, admin reports, final voting, reveal/awards, album. EN/ES/TR translation keys for all system strings, error codes, catalog and awards. User-written content is not translated. Keep avatars and sweets as local predefined assets; no need for custom illustration pipeline. Other player scores stay private until reveal.

## Launch gate

Reviewed full mission catalog, multi-player authorization and anonymity tests, retention cleanup, report flow, deadlines and final reveal must pass before inviting real players. Future modes are explicitly deferred.
