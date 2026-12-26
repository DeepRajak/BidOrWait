-- How often is electricity given away, and for how long at a stretch?
CREATE OR REPLACE TABLE negative_runs AS
WITH negative AS (
    SELECT *, start_utc - INTERVAL 30 MINUTE * row_number() OVER (ORDER BY start_utc) AS run
    FROM prices
    WHERE price < 0
)
SELECT
    min(date)                      AS first_day,
    arg_min(local_time, start_utc) AS from_time,
    count(*)                       AS half_hours,
    count(*) / 2                   AS hours,
    min(price)                     AS lowest_price,
    round(avg(price), 2)           AS average_price
FROM negative
GROUP BY run;

WITH by_half_hour AS (
    SELECT year(date) AS year,
           count(*) FILTER (price < 0)                                       AS negative_half_hours,
           round(100 * count(*) FILTER (price < 0) / count(price), 2)        AS percent_of_year,
           count(DISTINCT date) FILTER (price < 0)                           AS days_affected,
           round(100 * count(*) FILTER (price < 0 AND hour(uk_clock) BETWEEN 10 AND 16)
                 / count(*) FILTER (price < 0), 0)                           AS percent_between_10_and_17
    FROM prices
    GROUP BY year
), by_run AS (
    SELECT year(first_day) AS year, count(*) AS runs, max(hours) AS longest_run_hours, min(lowest_price) AS lowest_price
    FROM negative_runs
    GROUP BY year
)
SELECT * FROM by_half_hour JOIN by_run USING (year) ORDER BY year;
