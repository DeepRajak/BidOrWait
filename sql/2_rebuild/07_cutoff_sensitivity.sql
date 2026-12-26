-- How much depends on the exact cut-off? Choose the demand forecast again under three other rules and count
-- the half hours whose value changes. The last rule is a deliberate mistake: forgetting summer time.
WITH rules AS (
    SELECT date, 'stamped up to 09:15 (no time to arrive)' AS rule, cutoff AS latest FROM cutoffs
    UNION ALL
    SELECT date, 'stamped by 08:45 (30 minutes to arrive)', cutoff - INTERVAL 30 MINUTE FROM cutoffs
    UNION ALL
    SELECT date, 'mistake: 09:05 UTC all year', ((date - 1) + TIME '09:05') AT TIME ZONE 'UTC' FROM cutoffs
), chosen AS (
    SELECT r.rule, c.start_utc, c.date, arg_max(f.demand_mw, f.publish_time) AS demand_mw
    FROM raw_demand AS f
    JOIN calendar AS c USING (start_utc)
    JOIN rules AS r ON r.date = c.date AND f.publish_time <= r.latest AND f.demand_mw > 0
    GROUP BY ALL
)
SELECT
    rule,
    count(*) FILTER (chosen.demand_mw <> d.demand_mw)              AS values_changed,
    count(DISTINCT date) FILTER (chosen.demand_mw <> d.demand_mw)  AS days_affected,
    round(avg(abs(chosen.demand_mw - d.demand_mw)) FILTER (chosen.demand_mw <> d.demand_mw), 0) AS mean_change_mw,
    (SELECT count(*) FROM demand_known) - count(*)                 AS half_hours_lost
FROM chosen
JOIN demand_known AS d USING (start_utc)
GROUP BY rule
ORDER BY values_changed;
