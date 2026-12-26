-- The same questions for the forecasts, where one half hour has many publications.
WITH publications AS (
    SELECT 'demand' AS source, publish_time, start_utc, demand_mw AS mw FROM raw_demand
    UNION ALL
    SELECT 'wind', publish_time, start_utc, wind_mw FROM raw_wind
), per_key AS (
    SELECT source, publish_time, start_utc, count(*) AS copies, count(DISTINCT mw) AS versions,
           count(*) FILTER (mw <= 0) AS not_positive
    FROM publications
    GROUP BY ALL
)
SELECT
    source,
    sum(copies)::BIGINT                                   AS publications,
    sum(copies - 1)::BIGINT                               AS repeated_rows,
    count(*) FILTER (versions > 1)                        AS conflicting_values,
    sum(not_positive)::BIGINT                             AS zero_or_negative_mw,
    count(*) FILTER (publish_time > start_utc)            AS published_after_the_half_hour_began
FROM per_key
GROUP BY source
ORDER BY source;
