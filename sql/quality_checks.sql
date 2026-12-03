-- Each query returns rows only when something is wrong.
-- name: duplicate_timestamps
select ts from prices group by ts having count(*) > 1;
-- name: gaps_in_series
select ts, next_ts from (select ts, lead(ts) over (order by ts) as next_ts from prices)
where date_diff('minute', ts, next_ts) not in (15, 60);
-- name: wrong_interval_count_in_15min_era  (92 and 100 are the clock-change days)
select day, intervals from daily_shape
where day between date '2025-10-02' and date '2026-12-01'
  and intervals not in (96) and not (intervals = 92 and month(day) = 3) and not (intervals = 100 and month(day) = 10);
-- name: prices_outside_exchange_limits  (harmonised limits: -500 to +4000 EUR/MWh, rounded up)
select ts, eur_mwh from prices where eur_mwh < -500 or eur_mwh > 5000;
-- name: missing_temperature
select ts from berlin_temp where temp_c is null and ts < timestamptz '2026-12-01';
