-- Every stretch without a usable price, longest first ("gaps and islands").
-- Within an unbroken stretch, start time minus 30 minutes x row number stays constant, so it can be grouped on.
WITH missing AS (
    SELECT
        p.start_utc, p.date, p.local_time,
        CASE WHEN r.start_utc IS NULL THEN 'no row' ELSE 'zero volume' END AS reason
    FROM prices AS p
    LEFT JOIN raw_prices AS r USING (start_utc)
    WHERE p.price IS NULL
), stretches AS (
    SELECT *, start_utc - INTERVAL 30 MINUTE * row_number() OVER (ORDER BY start_utc) AS stretch
    FROM missing
)
SELECT
    min(date)                              AS date,
    arg_min(local_time, start_utc)         AS first_half_hour,
    arg_max(local_time, start_utc)         AS last_half_hour,
    count(*)                               AS half_hours,
    count(*) FILTER (reason = 'no row')      AS no_row,
    count(*) FILTER (reason = 'zero volume') AS zero_volume
FROM stretches
GROUP BY stretch
ORDER BY half_hours DESC, date;
