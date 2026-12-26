-- Names for the raw files, plus the calendar everything is checked against.
-- All files in this folder run from the project root, in the order of their numbers.
-- Contains BMRS data (c) Elexon Limited copyright and database right 2026.

SET TimeZone = 'UTC';

CREATE OR REPLACE VIEW raw_prices AS SELECT * FROM 'data/raw/prices.parquet';
CREATE OR REPLACE VIEW raw_demand AS SELECT * FROM 'data/raw/demand/*.parquet';
CREATE OR REPLACE VIEW raw_wind   AS SELECT * FROM 'data/raw/wind/*.parquet';

CREATE OR REPLACE VIEW holidays AS
SELECT CAST(event.date AS DATE) AS date, event.title
FROM (SELECT unnest("england-and-wales".events) AS event FROM read_json('data/raw/bank_holidays.json'));

-- Every half hour that should exist. It is generated, not taken from the data, so gaps cannot hide.
-- Steps of 30 real minutes are laid out in UTC and then labelled with UK clock time.
-- The days with 46 and 50 periods therefore come out by themselves.
CREATE OR REPLACE TABLE calendar AS
WITH half_hours AS (
    SELECT unnest(generate_series(
        TIMESTAMP '2022-01-01 00:00' AT TIME ZONE 'Europe/London',
        (SELECT max(date) + 1 FROM raw_prices)::TIMESTAMP AT TIME ZONE 'Europe/London' - INTERVAL 30 MINUTE,
        INTERVAL 30 MINUTE)) AS start_utc
), labelled AS (
    SELECT start_utc, start_utc AT TIME ZONE 'Europe/London' AS uk_clock
    FROM half_hours
)
SELECT
    start_utc,
    uk_clock,
    CAST(uk_clock AS DATE)                                                    AS date,
    row_number() OVER (PARTITION BY CAST(uk_clock AS DATE) ORDER BY start_utc) AS period,
    strftime(uk_clock, '%H:%M')                                               AS local_time
FROM labelled;

-- The price for each calendar half hour. No traded volume means no usable price, so it becomes NULL.
CREATE OR REPLACE TABLE prices AS
SELECT c.*, r.volume, CASE WHEN r.volume > 0 THEN r.price END AS price
FROM calendar AS c
LEFT JOIN raw_prices AS r USING (start_utc);
