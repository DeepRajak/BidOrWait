-- Cut-off and number of periods around every clock change.
WITH days AS (
    SELECT date, count(*) AS periods, any_value(cutoff) AS cutoff
    FROM calendar JOIN cutoffs USING (date)
    GROUP BY date
)
SELECT
    date AS delivery_day,
    periods,
    strftime(cutoff, '%Y-%m-%d %H:%M')                              AS cutoff_in_utc,
    strftime(cutoff AT TIME ZONE 'Europe/London', '%Y-%m-%d %H:%M') AS cutoff_on_uk_clock
FROM days
QUALIFY periods <> 48 OR lag(periods) OVER (ORDER BY date) <> 48
ORDER BY date;
