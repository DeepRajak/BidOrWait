-- What does an average day look like, and how has it changed? Average price by UK clock hour and year.
PIVOT (SELECT year(date) AS year, hour(uk_clock) AS hour, price FROM prices)
ON year
USING round(avg(price), 1)
GROUP BY hour
ORDER BY hour;
