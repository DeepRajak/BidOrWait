-- One line per check on the price file.
SELECT 'half hours expected by the calendar' AS "check", count(*) AS found FROM calendar
UNION ALL
SELECT 'rows received', count(*) FROM raw_prices
UNION ALL
SELECT 'duplicate timestamps', count(*) - count(DISTINCT start_utc) FROM raw_prices
UNION ALL
SELECT 'expected half hours with no row', count(*) FROM calendar ANTI JOIN raw_prices USING (start_utc)
UNION ALL
SELECT 'rows outside the calendar', count(*) FROM raw_prices ANTI JOIN calendar USING (start_utc)
UNION ALL
SELECT 'date or period label disagrees with the UK clock', count(*)
FROM raw_prices AS r JOIN calendar AS c USING (start_utc)
WHERE r.date <> c.date OR r.period <> c.period
UNION ALL
SELECT 'zero-volume rows', count(*) FROM raw_prices WHERE volume = 0
UNION ALL
SELECT 'zero-volume rows with a price other than 0', count(*) FROM raw_prices WHERE volume = 0 AND price <> 0
UNION ALL
SELECT 'empty price or volume', count(*) FROM raw_prices WHERE price IS NULL OR volume IS NULL;
