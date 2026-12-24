# Scoring and awards — MVP

All score events are authoritative on the server. Negative totals are allowed (proposed default). No score writes from the client. Record immutable event keys and amounts; enforce uniqueness and transactionally settle each event once. Reversals are separate events, not silent edits. Score = sum of events. Do not duplicate numeric rules in UI.

## Score table

| Event | Points | Status |
|---|---:|---|
| Daily anonymous note sent | +1 | Confirmed |
| Valid mission assigned | +1 | Confirmed base; see eligibility default |
| Mission rated | +1…+5 | Confirmed |
| Completed second review | Difference between original and definitive ratings | Definitive rating averages the two scores, rounding halves up. Original points remain in history. |
| Submitted mission not rated by its deadline (recipient) | +3 | Confirmed |
| Submitted mission not rated after a full evaluation window (sender) | −2 | Confirmed |
| No mission assigned in eligible day | −3 | Proposed amount |
| No mission received | Historical +5 before activation | New days issue compensation missions instead |
| Compensation mission evaluated | +1…+5 | No assignment or reviewer points |
| Compensation photo still unevaluated at its deadline or no eligible reviewer | +3 | Valid evidence only |
| Three ordinary rejections in one day (recipient) | −5 | Both penalized confirmed; amount proposed |
| Three ordinary rejections in one day (sender) | −5 | Both penalized confirmed; amount proposed |
| Accepted but unfinished / unanswered mission | 0 | Accepted unfinished confirmed; unanswered default |
| Correct final guess | +2 × configured days | Confirmed |
| Identity correctly guessed by recipient | −2 × configured days | Confirmed |
| Incorrect/unknown/no guess | 0 | Confirmed |
| Favorite vote, virtual sweet, meeting photo, joke award | 0 | No direct score change |

## Eligibility and settlement defaults

- Award assignment +1 for each valid mission when sent, including ordinary rejected missions. Reverse the point for substantiated misconduct, or a safety-cancelled mission pending review (restore only if cleared). This follows the user's per-mission reward but rejected-mission eligibility was not explicitly finalized.
- Count valid ordinary assignments by their original assignment day, including ordinary declines and unfinished missions. Protected cancellations do not count. Each missing opportunity below three issues one compensation mission for the following day. On the final day a separate batch for missing opportunities is issued six hours before activity cutoff, preserving the previous day's batch. These missions use no ordinary assignment slots. A suspended relationship gets no recurring compensation.
- The sender still loses 3 points for no duty assignment where responsible and eligible. Protected cancellations alone and suspension waive the missed-assignment penalty. The short-final-day waiver also applies when the day opens with a full same-day compensation batch for the recipient. Historical +5 events remain in the ledger.
- Compensation missions give no points for assignment and no penalty for expiration. Their rated completions contribute to final statistics and meaningful activity. They do not qualify as ordinary mission ratings or completions for A1 awards. Compensation missions never count as ordinary assignments, declines or committed days.
- Triple rejection penalty is once per relationship/day per participant role. Protected declines and safety reports never count. Both participants may incur different penalties through their two roles on the same day.
- Unrated-photo fallback is applied once per submitted mission at its individual deadline; no penalty for a mission without submitted evidence. If moderation prevents rating or the final cutoff shortens the 12-hour window, protect the sender from penalty and still give recipient fallback if evidence is valid.
- A player can send 3 completed missions and have 2 rejected attempts, for 5 ordinary attempts, before the three ordinary assignment slots are full. If every valid attempt earns +1, an example regular score is 21 (1 note + 5 assignments + 15 received mission points). Carryover submissions can raise the daily total further. Earlier 19-point maximum estimates assumed no extra rejected attempts. Protected cancellations can require separate adjustments; do not use a hardcoded daily maximum for score validation.
- Guess bonus/penalty uses configured duration, not elapsed calendar days. Example: 5 days → ±10; 7 → ±14; 14 → ±28. Correct guess rewards guesser and penalizes their actual giver in one transaction. No bonus simply for remaining hidden. A suspended/expelled relationship is excluded from guess scoring.
- Keep individual scores private until reveal; no live public leaderboard. Tied scores share rank (competition ranking default: 1, 1, 3).

A second reviewer receives no points. Only completed reviews affect points or the final average rating received. A1 generosity and cruelty use the original manual rating given by the sender. An expired or invalidated review leaves the original score unchanged.

## Example (7-day game)

Player sends 6 notes, assigns 12 valid missions, receives mission ratings totaling 40, misses one assignment day (−3), misses one evaluation (−2), has one triple-rejection penalty (−5), guesses correctly (+14), and is discovered (−14): 6+12+40−3−2−5+14−14 = **48 points**. Rating sum includes any auto-ratings received. This is a scoring illustration, not a complete event timeline.

Finale notes do not award points, consume ordinary note quotas or count toward note awards. The final identity adjustment uses the last ballot saved before the voting close and is applied at revelation.

Host bonus missions award 1–5 points for a manual evaluation or +3 automatically for valid evidence. Assignment and reviewer actions award no points and create no inactivity penalties. Bonus activity is excluded from ordinary statistics, compensation calculations and A1 award eligibility, including reactions on bonus photos. Bonus points still contribute to the final score.

## A1 awards

At reveal, freeze awards from valid gameplay by active members, then apply +5 for every positive trophy before computing the leaderboard. Use competition ranks per category (1, 1, 3), retain every rank up to 4 and award all first-place ties. Optional joke trophies award zero points and require teasing to be enabled. Preserve earlier final snapshots as stored.

- **Most Committed** ranks by fully fulfilled applicable days after Day 1. Each day requires one ordinary note and one valid ordinary assignment when the outgoing match is available, completion of the actionable ordinary missions received (up to the ordinary assignment quota for that originating day), and timely evaluation where the existing missed-evaluation rule applies. Group duties by the originating mission day. Treat a safety-cancelled offer or moderated note as excused for duty purposes. Suspended duties and unavailable photos are excused.
- **The Favorite** ranks by valid favorite ballots received. **The Joker** and **Most Loved** rank by laughter and heart reactions on visible gallery photos, respectively. **The Puker** ranks by vomiting reactions given. Count one saved reaction per active author and photo at reveal, excluding self-reactions and unavailable photos.
- **Most Generous** and **The Cruel One** rank the highest and lowest exact average of original manual ratings given on valid ordinary photos. Require three such evaluations.
- **The Abandoned** ranks by missing ordinary notes (up to one per day) plus missing ordinary offers (up to three per day) from the player's active assigned sender. Count normally rejected offers and excuse protected offers. Waive remaining mission shortages on days when the recipient reaches three ordinary rejections. Include Day 1. Skip the category if the room had no valid ordinary notes or offers.
- **Most Creative** ranks by valid custom ordinary missions assigned. **The Brave** ranks by number of valid ordinary missions completed, requiring at least one and no normal rejections or unfinished eligible received missions.
- **The Ghost** ranks lowest in meaningful activity. Count valid ordinary notes, ordinary offers, valid ordinary and compensation completions, and valid manual ordinary and compensation evaluations. **The Dry One** ranks by fewest valid ordinary notes. These lowest-activity categories require a difference among eligible players and a nonzero activity baseline. Excuse safety-related losses in the corresponding activity. Ghost also requires active incoming and outgoing matches and at least one actionable received mission. **The Chicken** ranks by ordinary rejections and **The Salty One** by second-review requests on valid evidence.

Skip empty categories and zero-event categories, other than the qualifying lowest-count comparisons. Grand Finale notes do not contribute to A1.

## Legacy awards for previously finalized rooms

These are recognitions, not extra points. Names and translations are proposed display strings; stable identifiers are authoritative. At reveal, calculate from eligible non-expelled players and valid activity. Multiple awards per person and shared ties are allowed. No award when nobody qualifies. Safety-related declines, removed content and suspended periods must not disadvantage innocent players. For comparisons affected by suspension, exclude participants without sufficient opportunity; default: only players with fully eligible role-days qualify for that role's comparative awards, except identity awards and overall score. Offer room-level toggle for teasing awards (default on only if disclosed before joining).

| ID | EN | ES | TR | Criterion |
|---|---|---|---|---|
| golden | Golden Friend | Amigo de oro | Altın Arkadaş | Highest final score |
| favorite | People's Favorite | Favorito del grupo | Grubun Favorisi | Most valid favorite votes, at least 1 |
| brave | The Brave One | El más valiente | En Cesur | Fewest ordinary rejections; at least one completed mission; ties use more completed missions |
| committed | Most Committed | El más comprometido | En Özverili | Most days with both a valid mission sent and a note; at least 1 |
| disguise | Master of Disguise | Maestro del disfraz | Gizlenme Ustası | Eligible identity not discovered (including unknown guess) |
| coolest | Coolest Friend | El amigo más cool | En Havalı Arkadaş | Most completed missions, at least 1 |
| creative | Creative Soul | El más creativo | En Yaratıcı | Highest mean actual rating, at least 1 manually rated mission; exclude fallback ratings |
| sweetest | Sweetest Friend | El más dulce | En Tatlı Arkadaş | Most notes, at least 1 |
| solver | Mystery Solver | Descifrador de secretos | Gizem Çözücü | Correct final guess |
| ghost | The Ghost | El fantasma | Hayalet | Fewest notes, only if below eligible daily maximum |
| lazy | The Lazy Panda | El más perezoso | Tembel Panda | Fewest completed missions, only if below 3/day maximum |
| sleepy | Sleepy Friend | El dormilón | Uykucu Arkadaş | Fewest valid missions assigned, only if below one per eligible day on at least one day (default threshold) |
| busted | Busted! | ¡Descubierto! | Yakalandın! | Identity discovered |
| chicken | The Chicken | El gallina | Korkak Tavuk | Most ordinary rejections, at least 1 |
| procrastinator | Procrastinator | El procrastinador | Ertelemeci | Most accepted missions expired unfinished, at least 1 |
| judge | Missing Judge | El juez desaparecido | Kayıp Hakem | Most missed evaluations, at least 1 |
| too_far | You Went Too Far, Buddy! | ¡Te pasaste, amiguito! | Biraz Abarttın, Dostum! | Most assigned missions ordinarily rejected by recipient, at least 1 |

**Default tie refinement:** suppress comparative teasing awards if every eligible participant has the same value; do not suppress event awards (e.g. Busted). For Brave One, the lowest raw rejection count is requested; minimum completion and tiebreaker are proposed safeguards. Awards are presented only after reveal.
