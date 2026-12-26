-- Put the pieces together: one row per half hour, the same columns as data/processed/model_table.parquet.
CREATE OR REPLACE TABLE rebuilt AS
WITH base AS (
    SELECT
        p.date, p.period, p.start_utc, p.local_time, p.uk_clock, p.price,
        d.demand_mw::DOUBLE AS demand_mw,
        w.wind_mw::DOUBLE   AS wind_mw,
        d.demand_mw - w.wind_mw::DOUBLE AS net_mw,
        d2.price AS price_d2,
        d7.price AS price_d7
    FROM prices AS p
    LEFT JOIN demand_known   AS d USING (start_utc)
    LEFT JOIN wind_known     AS w USING (start_utc)
    LEFT JOIN price_by_clock AS d2 ON d2.date = p.date - 2 AND d2.local_time = p.local_time
    LEFT JOIN price_by_clock AS d7 ON d7.date = p.date - 7 AND d7.local_time = p.local_time
)
SELECT
    b.date, b.period, b.start_utc, b.local_time,
    b.demand_mw, b.wind_mw, b.net_mw,
    avg(net_mw) OVER day          AS net_day_mean,
    min(net_mw) OVER day          AS net_day_min,
    max(net_mw) OVER day          AS net_day_max,
    net_mw - avg(net_mw) OVER day AS net_vs_day,
    -- Position within the day from 0 to 1; tied values share their average position.
    CASE WHEN net_mw IS NOT NULL THEN
        (rank() OVER (PARTITION BY b.date ORDER BY net_mw NULLS LAST)
         + (count(*) OVER (PARTITION BY b.date, net_mw) - 1) / 2) / count(net_mw) OVER day
    END                                                  AS net_rank,
    hour(uk_clock) + minute(uk_clock) / 60               AS hour,
    isodow(uk_clock) - 1                                 AS weekday,
    month(uk_clock)                                      AS month,
    sin(2 * pi() * dayofyear(uk_clock) / 365.25)         AS doy_sin,
    cos(2 * pi() * dayofyear(uk_clock) / 365.25)         AS doy_cos,
    (isodow(uk_clock) >= 6)::INT                         AS is_weekend,
    (b.date IN (SELECT date FROM holidays))::INT         AS is_holiday,
    b.price_d2, b.price_d7,
    h.d1_morning_mean, h.d2_mean, h.d2_min, h.d2_max, h.week_mean,
    b.price,
    count(price) OVER day = count(*) OVER day AND count(net_mw) OVER day = count(*) OVER day AS day_complete
FROM base AS b
LEFT JOIN price_history AS h USING (date)
WINDOW day AS (PARTITION BY b.date);

SELECT count(*) AS half_hours, count(DISTINCT date) AS days,
       count(DISTINCT date) FILTER (day_complete) AS complete_days
FROM rebuilt;
