# Room 8XE4T7 compensation backfill

This one-time exception generates compensation from source Day 2 for play on Day 3 in room `8XE4T7` (`a14d7d3433e5459d8d3ad9e96ab57b71`). The normal rollout uses the first full room-local day after activation, which excluded Day 2. The backfill reuses the ordinary shortfall calculation, reviewed production catalog, offer status and availability notifications. It does not change activation, scores, settlements or ordinary missions.

Run the commands from `backend/` with the project virtual environment installed and the production `DATABASE_URL` securely exported in the shell. The script requires that explicit URL and checks the room ID, code and Istanbul schedule. Preview and verification use read-only transactions. Keep credentials out of command lines and output.

## Preview

```sh
.venv/bin/python -m app.backfill_8xe4t7_compensation preview
```

Check `can_apply`, `blockers`, the per-recipient counts and `expected_total`. The window is December 21, 2026, from 00:00 up to but excluding December 22 at 00:00 Istanbul time. If Day 3 has closed, stop. Day 3 missions would no longer be playable.

## Apply once during Day 3

Use the same reviewed catalog as production. The following command uses the repository's production catalog. If the running service uses a different reviewed catalog, set `MISSION_CATALOG` to that file instead.

```sh
MISSION_CATALOG=data/missions.production.json .venv/bin/python -m app.backfill_8xe4t7_compensation apply
```

The command reacquires the room and recomputes eligibility inside a single transaction. It checks that Day 2 is settled, Day 3 is still open, and Day 2 has no legacy `no_mission` score events. If the Day 2 batch already exists, it does not write anything. The generator creates the batch, `offered` missions and normal availability notifications together. The total is printed after the transaction commits.

## Verify immediately

```sh
.venv/bin/python -m app.backfill_8xe4t7_compensation verify
```

Expect `verified: true`, matching expected and recorded per-recipient totals, and all initial statuses `offered`. Compare `recorded_total` with the apply output. A later verification can show mission progress and can report changed eligibility if normal gameplay or moderation changed the current inputs. Use the apply output as the record of the original counts. A participant who received offers can refresh **Missions → Compensation Missions** to see them during Day 3.
