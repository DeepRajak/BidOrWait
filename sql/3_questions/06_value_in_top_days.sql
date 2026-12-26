-- How much of each year's value sits in its best 5% of days?
WITH ranked AS (
    SELECT year(date) AS year, value_gbp,
        row_number() OVER (PARTITION BY year(date) ORDER BY value_gbp DESC) AS place,
        count(*)     OVER (PARTITION BY year(date))                         AS days
    FROM days
)
SELECT
    year,
    any_value(days)                                                       AS days,
    count(*) FILTER (place <= ceil(days * 0.05))                          AS top_days,
    round(sum(value_gbp), 0)                                              AS value_gbp,
    round(100 * sum(value_gbp) FILTER (place <= ceil(days * 0.05)) / sum(value_gbp), 1) AS percent_in_top_5pct_days,
    round(100 * max(value_gbp) / sum(value_gbp), 1)                       AS percent_in_best_day,
    count(*) FILTER (value_gbp = 0)                                       AS days_not_worth_trading
FROM ranked
GROUP BY year
ORDER BY year;
