BEGIN READ ONLY;

SELECT count(*) AS original_penalties,
       count(*) FILTER (WHERE adjustment.amount = 3) AS corrected,
       count(*) FILTER (WHERE adjustment.amount IS DISTINCT FROM 3) AS missing_or_wrong
FROM public.score_events original
JOIN public.rooms r ON r.id = original.room_id AND r.code = '8XE4T7'
LEFT JOIN public.score_events adjustment
  ON (adjustment.room_id, adjustment.player_id, adjustment.day) =
     (original.room_id, original.player_id, original.day)
 AND adjustment.event = replace(original.event, 'missed_rating:', 'rating_adjustment:')
WHERE original.room_id = 'a14d7d3433e5459d8d3ad9e96ab57b71'
  AND original.amount = -5 AND starts_with(original.event, 'missed_rating:');

WITH totals AS (
    SELECT p.id AS player_id, coalesce(sum(e.amount), 0) AS score,
           coalesce(sum(e.amount) FILTER (WHERE starts_with(e.event, 'rating_adjustment:')), 0) AS adjustment
    FROM public.players p
    JOIN public.rooms r ON r.id = p.room_id AND r.code = '8XE4T7'
    LEFT JOIN public.score_events e ON (e.room_id, e.player_id) = (p.room_id, p.id)
    WHERE p.room_id = 'a14d7d3433e5459d8d3ad9e96ab57b71' AND p.expelled_at IS NULL
    GROUP BY p.id
)
SELECT player_id, score - adjustment AS score_without_correction, adjustment, score,
       rank() OVER (ORDER BY score DESC) AS current_rank
FROM totals ORDER BY current_rank, player_id;

COMMIT;
