-- How far apart are cheap and dear half hours?
-- Daily spread = average of the 4 dearest minus the 4 cheapest half hours (two hours each way, one full battery).
-- Only days on which every half hour has a price. "days" is used again by the later questions.
CREATE OR REPLACE TABLE days AS
WITH ranked AS (
    SELECT *,
        row_number() OVER (PARTITION BY date ORDER BY price DESC) AS from_top,
        row_number() OVER (PARTITION BY date ORDER BY price)      AS from_bottom
    FROM prices
    WHERE price IS NOT NULL
), spreads AS (
    SELECT
        date,
        avg(price) FILTER (from_bottom <= 4) AS cheapest_4,
        avg(price) FILTER (from_top <= 4)    AS dearest_4,
        count(*)                             AS priced
    FROM ranked
    GROUP BY date
)
SELECT
    date, cheapest_4, dearest_4,
    dearest_4 - cheapest_4 AS spread,
    -- Gross worth of delivering 2 MWh once, after 85% efficiency and 5 GBP/MWh wear; 0 if waiting is better.
    -- It assumes perfect foresight and ignores which came first, so it measures the market, not a strategy.
    greatest(0, 2 * dearest_4 - 2 / 0.85 * cheapest_4 - 2 * 5) AS value_gbp
FROM spreads
JOIN (SELECT date, count(*) AS expected FROM calendar GROUP BY date) USING (date)
WHERE priced = expected;

SELECT
    date_trunc('month', date)::DATE AS month,
    count(*)                        AS days,
    round(median(spread), 1)        AS median_spread,
    round(avg(spread), 1)           AS mean_spread,
    round(max(spread), 1)           AS widest_spread
FROM days
GROUP BY month
ORDER BY month;
