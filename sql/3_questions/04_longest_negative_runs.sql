-- The longest unbroken stretches of negative prices.
SELECT first_day, from_time, hours, average_price, lowest_price
FROM negative_runs
ORDER BY hours DESC, first_day
LIMIT 5;
