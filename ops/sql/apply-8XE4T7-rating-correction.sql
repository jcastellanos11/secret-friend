BEGIN;

-- Use the same room lock as the API and settlement worker.
DO $correction$
DECLARE
    target public.rooms%ROWTYPE;
BEGIN
    SELECT * INTO target FROM public.rooms
    WHERE id = 'a14d7d3433e5459d8d3ad9e96ab57b71' AND code = '8XE4T7'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Correction target does not match room 8XE4T7.';
    END IF;
    IF target.drawn_at IS NULL
       OR clock_timestamp() < (target.start_date::timestamp AT TIME ZONE target.timezone)
       OR clock_timestamp() >= ((target.start_date + (target.days - 1) + target.reveal_time) AT TIME ZONE target.timezone)
       OR EXISTS (SELECT FROM public.finals WHERE room_id = target.id) THEN
        RAISE EXCEPTION 'Room 8XE4T7 is outside the allowed correction window.';
    END IF;
END;
$correction$;

WITH inserted AS (
    INSERT INTO public.score_events (room_id, player_id, day, event, amount, created_at)
    SELECT room_id, player_id, day, replace(event, 'missed_rating:', 'rating_adjustment:'),
           3, statement_timestamp()
    FROM public.score_events
    WHERE room_id = 'a14d7d3433e5459d8d3ad9e96ab57b71'
      AND amount = -5 AND starts_with(event, 'missed_rating:')
    ON CONFLICT (room_id, player_id, day, event) DO NOTHING
    RETURNING amount
)
SELECT count(*) AS inserted_adjustments, coalesce(sum(amount), 0) AS points_added FROM inserted;

COMMIT;
