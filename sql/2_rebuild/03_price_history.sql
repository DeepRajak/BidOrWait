-- Price features that were already known: nothing after D-2, except D-1 before 08:00.
-- Daily figures are plain statistics over the half hours that really took place.
CREATE OR REPLACE TABLE price_days AS
SELECT
    date,
    avg(price)                                   AS day_mean,
    min(price)                                   AS day_min,
    max(price)                                   AS day_max,
    avg(price) FILTER (local_time < '08:00')     AS morning_mean
FROM prices
GROUP BY date;

-- The calendar has no missing days, so lag(2) is always "two days earlier".
CREATE OR REPLACE TABLE price_history AS
SELECT
    date,
    lag(morning_mean, 1) OVER days AS d1_morning_mean,
    lag(day_mean, 2)     OVER days AS d2_mean,
    lag(day_min, 2)      OVER days AS d2_min,
    lag(day_max, 2)      OVER days AS d2_max,
    CASE WHEN count(day_mean) OVER week >= 4 THEN avg(day_mean) OVER week END AS week_mean
FROM price_days
WINDOW
    days AS (ORDER BY date),
    week AS (ORDER BY date ROWS BETWEEN 8 PRECEDING AND 2 PRECEDING);

-- Price at the same clock time on an earlier day. In autumn 01:00 and 01:30 happen twice: use their average.
CREATE OR REPLACE TABLE price_by_clock AS
SELECT date, local_time, avg(price) AS price
FROM prices
GROUP BY date, local_time;

SELECT * FROM price_history ORDER BY date DESC LIMIT 3;
