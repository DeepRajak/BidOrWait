-- Suspected cause: on the 25-hour day in autumn, 01:00 and 01:30 happen twice. The Python code first averages the two
-- into one value per clock time and then takes the daily figure over 48 clock times. This file uses all 50 half hours.
-- Test: recalculate the Python way. If the suspicion is right, every difference disappears.
CREATE OR REPLACE TABLE history_by_clock AS
WITH clock_days AS (
    SELECT date, avg(price) AS day_mean, min(price) AS day_min, max(price) AS day_max,
           avg(price) FILTER (local_time < '08:00') AS morning_mean
    FROM price_by_clock
    GROUP BY date
), history AS (
    SELECT
        date,
        lag(morning_mean, 1) OVER days AS d1_morning_mean,
        lag(day_mean, 2)     OVER days AS d2_mean,
        lag(day_min, 2)      OVER days AS d2_min,
        lag(day_max, 2)      OVER days AS d2_max,
        CASE WHEN count(day_mean) OVER week >= 4 THEN avg(day_mean) OVER week END AS week_mean
    FROM clock_days
    WINDOW days AS (ORDER BY date),
           week AS (ORDER BY date ROWS BETWEEN 8 PRECEDING AND 2 PRECEDING)
)
SELECT *
FROM history
UNPIVOT INCLUDE NULLS (clock_value FOR feature IN (d1_morning_mean, d2_mean, d2_min, d2_max, week_mean));

CREATE OR REPLACE TABLE explained AS
SELECT
    m.*,
    (SELECT max(date) FROM (SELECT date FROM calendar GROUP BY date HAVING count(*) = 50) AS long_day
     WHERE long_day.date < m.date) AS autumn_change,
    coalesce(abs(h.clock_value - m.python_value) <= 1e-6, false) AS explained
FROM mismatches AS m
LEFT JOIN history_by_clock AS h USING (feature, date);

SELECT
    CASE WHEN explained THEN 'repeated autumn hour averaged first' ELSE 'NOT EXPLAINED' END AS cause,
    feature,
    count(*)                                        AS mismatches,
    count(DISTINCT date)                            AS days_affected,
    min(date - autumn_change)                       AS first_day_after_change,
    max(date - autumn_change)                       AS last_day_after_change,
    round(max(abs(sql_value - python_value)), 2)    AS largest_difference
FROM explained
GROUP BY ALL
ORDER BY cause, feature;
