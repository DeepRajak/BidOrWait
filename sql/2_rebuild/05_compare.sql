-- Compare the SQL rebuild with the Python table, value by value.
-- A full join keeps half hours that only one side has. Every column becomes rows of (feature, sql, python).
CREATE OR REPLACE TABLE both_sides AS
SELECT
    coalesce(s.start_utc, p.start_utc) AS start_utc,
    coalesce(s.date, p.date)           AS date,
    s.start_utc IS NOT NULL AND p.start_utc IS NOT NULL AS in_both,
    s.demand_mw::DOUBLE AS s_demand_mw, p.demand_mw::DOUBLE AS p_demand_mw,
    s.wind_mw::DOUBLE AS s_wind_mw, p.wind_mw::DOUBLE AS p_wind_mw,
    s.net_mw::DOUBLE AS s_net_mw, p.net_mw::DOUBLE AS p_net_mw,
    s.net_day_mean::DOUBLE AS s_net_day_mean, p.net_day_mean::DOUBLE AS p_net_day_mean,
    s.net_day_min::DOUBLE AS s_net_day_min, p.net_day_min::DOUBLE AS p_net_day_min,
    s.net_day_max::DOUBLE AS s_net_day_max, p.net_day_max::DOUBLE AS p_net_day_max,
    s.net_vs_day::DOUBLE AS s_net_vs_day, p.net_vs_day::DOUBLE AS p_net_vs_day,
    s.net_rank::DOUBLE AS s_net_rank, p.net_rank::DOUBLE AS p_net_rank,
    s.hour::DOUBLE AS s_hour, p.hour::DOUBLE AS p_hour,
    s.weekday::DOUBLE AS s_weekday, p.weekday::DOUBLE AS p_weekday,
    s.month::DOUBLE AS s_month, p.month::DOUBLE AS p_month,
    s.doy_sin::DOUBLE AS s_doy_sin, p.doy_sin::DOUBLE AS p_doy_sin,
    s.doy_cos::DOUBLE AS s_doy_cos, p.doy_cos::DOUBLE AS p_doy_cos,
    s.is_weekend::DOUBLE AS s_is_weekend, p.is_weekend::DOUBLE AS p_is_weekend,
    s.is_holiday::DOUBLE AS s_is_holiday, p.is_holiday::DOUBLE AS p_is_holiday,
    s.price_d2::DOUBLE AS s_price_d2, p.price_d2::DOUBLE AS p_price_d2,
    s.price_d7::DOUBLE AS s_price_d7, p.price_d7::DOUBLE AS p_price_d7,
    s.d1_morning_mean::DOUBLE AS s_d1_morning_mean, p.d1_morning_mean::DOUBLE AS p_d1_morning_mean,
    s.d2_mean::DOUBLE AS s_d2_mean, p.d2_mean::DOUBLE AS p_d2_mean,
    s.d2_min::DOUBLE AS s_d2_min, p.d2_min::DOUBLE AS p_d2_min,
    s.d2_max::DOUBLE AS s_d2_max, p.d2_max::DOUBLE AS p_d2_max,
    s.week_mean::DOUBLE AS s_week_mean, p.week_mean::DOUBLE AS p_week_mean,
    s.price::DOUBLE AS s_price, p.price::DOUBLE AS p_price,
    s.day_complete::DOUBLE AS s_day_complete, p.day_complete::DOUBLE AS p_day_complete,
    s.period::DOUBLE AS s_period, p.period::DOUBLE AS p_period
FROM rebuilt AS s
FULL JOIN 'data/processed/model_table.parquet' AS p USING (start_utc);

CREATE OR REPLACE TABLE compared AS
SELECT *
FROM both_sides
UNPIVOT INCLUDE NULLS ((sql_value, python_value) FOR feature IN (
    (s_demand_mw, p_demand_mw) AS demand_mw,
    (s_wind_mw, p_wind_mw) AS wind_mw,
    (s_net_mw, p_net_mw) AS net_mw,
    (s_net_day_mean, p_net_day_mean) AS net_day_mean,
    (s_net_day_min, p_net_day_min) AS net_day_min,
    (s_net_day_max, p_net_day_max) AS net_day_max,
    (s_net_vs_day, p_net_vs_day) AS net_vs_day,
    (s_net_rank, p_net_rank) AS net_rank,
    (s_hour, p_hour) AS hour,
    (s_weekday, p_weekday) AS weekday,
    (s_month, p_month) AS month,
    (s_doy_sin, p_doy_sin) AS doy_sin,
    (s_doy_cos, p_doy_cos) AS doy_cos,
    (s_is_weekend, p_is_weekend) AS is_weekend,
    (s_is_holiday, p_is_holiday) AS is_holiday,
    (s_price_d2, p_price_d2) AS price_d2,
    (s_price_d7, p_price_d7) AS price_d7,
    (s_d1_morning_mean, p_d1_morning_mean) AS d1_morning_mean,
    (s_d2_mean, p_d2_mean) AS d2_mean,
    (s_d2_min, p_d2_min) AS d2_min,
    (s_d2_max, p_d2_max) AS d2_max,
    (s_week_mean, p_week_mean) AS week_mean,
    (s_price, p_price) AS price,
    (s_day_complete, p_day_complete) AS day_complete,
    (s_period, p_period) AS period
));

-- Equal means: both empty, or within 0.000001 of each other (rounding of long sums).
CREATE OR REPLACE VIEW mismatches AS
SELECT *
FROM compared
WHERE NOT in_both
   OR (sql_value IS NULL) <> (python_value IS NULL)
   OR abs(sql_value - python_value) > 1e-6;

SELECT
    c.feature,
    count(*)                                             AS compared,
    count(m.start_utc)                                   AS mismatches,
    count(DISTINCT m.date)                               AS days_affected,
    count(m.start_utc) FILTER ((m.sql_value IS NULL) <> (m.python_value IS NULL)) AS empty_on_one_side,
    round(max(abs(m.sql_value - m.python_value)), 2)     AS largest_difference
FROM compared AS c
LEFT JOIN mismatches AS m USING (feature, start_utc)
GROUP BY c.feature
ORDER BY mismatches DESC, c.feature;
