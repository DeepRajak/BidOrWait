-- For each half hour: the newest forecast that could be read by 09:15 UK time on the day before. A publication
-- stamp is not the moment of arrival, so it must be at least 10 minutes old. Zero demand is a feed error.
-- "AT TIME ZONE" turns 09:15 on the UK clock into the right UTC moment: 09:15 in winter, 08:15 in summer.
CREATE OR REPLACE TABLE cutoffs AS
SELECT DISTINCT date, ((date - 1) + TIME '09:15') AT TIME ZONE 'Europe/London' AS cutoff
FROM calendar;

CREATE OR REPLACE TABLE demand_known AS
SELECT c.start_utc, f.demand_mw, f.publish_time, k.cutoff
FROM raw_demand AS f
JOIN calendar AS c USING (start_utc)
JOIN cutoffs  AS k USING (date)
WHERE f.publish_time <= k.cutoff - INTERVAL 10 MINUTE AND f.demand_mw > 0
QUALIFY row_number() OVER (PARTITION BY c.start_utc ORDER BY f.publish_time DESC) = 1;

-- Wind is forecast per hour, so both half hours of the hour receive the same value.
CREATE OR REPLACE TABLE wind_known AS
SELECT c.start_utc, f.wind_mw, f.publish_time, k.cutoff
FROM raw_wind AS f
JOIN calendar AS c ON f.start_utc = date_trunc('hour', c.start_utc)
JOIN cutoffs  AS k USING (date)
WHERE f.publish_time <= k.cutoff - INTERVAL 10 MINUTE
QUALIFY row_number() OVER (PARTITION BY c.start_utc ORDER BY f.publish_time DESC) = 1;

SELECT 'demand' AS source, count(*) AS half_hours_covered,
       (SELECT count(*) FROM calendar) - count(*) AS half_hours_without,
       round(median(date_diff('minute', publish_time, cutoff)) / 60, 2) AS median_age_hours,
       round(max(date_diff('minute', publish_time, cutoff)) / 60, 2)    AS oldest_hours
FROM demand_known
UNION ALL
SELECT 'wind', count(*), (SELECT count(*) FROM calendar) - count(*),
       round(median(date_diff('minute', publish_time, cutoff)) / 60, 2),
       round(max(date_diff('minute', publish_time, cutoff)) / 60, 2)
FROM wind_known;
