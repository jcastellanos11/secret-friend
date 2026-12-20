BEGIN READ ONLY;

SELECT r.id, r.code,
       r.drawn_at IS NOT NULL
       AND clock_timestamp() >= (r.start_date::timestamp AT TIME ZONE r.timezone)
       AND clock_timestamp() < ((r.start_date + (r.days - 1) + r.reveal_time) AT TIME ZONE r.timezone)
       AND f.room_id IS NULL AS eligible
FROM public.rooms r
LEFT JOIN public.finals f ON f.room_id = r.id
WHERE r.id = 'a14d7d3433e5459d8d3ad9e96ab57b71' AND r.code = '8XE4T7';

SELECT original.player_id, count(*) AS existing_minus_five,
       count(*) FILTER (WHERE adjustment.event IS NULL) AS pending_adjustments,
       3 * count(*) FILTER (WHERE adjustment.event IS NULL) AS pending_points
FROM public.score_events original
JOIN public.rooms r ON r.id = original.room_id AND r.code = '8XE4T7'
LEFT JOIN public.score_events adjustment
  ON (adjustment.room_id, adjustment.player_id, adjustment.day) =
     (original.room_id, original.player_id, original.day)
 AND adjustment.event = replace(original.event, 'missed_rating:', 'rating_adjustment:')
WHERE original.room_id = 'a14d7d3433e5459d8d3ad9e96ab57b71'
  AND original.amount = -5 AND starts_with(original.event, 'missed_rating:')
GROUP BY original.player_id
ORDER BY original.player_id;

COMMIT;
