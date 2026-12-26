-- The five most and five least valuable days for a 2 MWh battery (perfect foresight, see "days").
WITH ranked AS (
    SELECT *,
        row_number() OVER (ORDER BY value_gbp DESC, spread DESC) AS best,
        row_number() OVER (ORDER BY value_gbp, spread)           AS worst
    FROM days
)
SELECT
    CASE WHEN best <= 5 THEN 'best' ELSE 'worst' END AS "group",
    date, dayname(date) AS weekday,
    round(cheapest_4, 1) AS cheapest_4, round(dearest_4, 1) AS dearest_4,
    round(spread, 1) AS spread, round(value_gbp, 0) AS value_gbp
FROM ranked
WHERE best <= 5 OR worst <= 5
ORDER BY "group", least(best, worst);
