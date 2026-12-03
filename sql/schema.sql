-- Builds the analytical layer from the downloaded files. {data} is replaced by db.py.
create or replace table prices as
select ts, eur_mwh, eur_mwh / 10 as ct_kwh, timezone('Europe/Berlin', ts) as local_ts
from read_parquet('{data}/prices.parquet');

create or replace table weather_forecasts as select * from read_parquet('{data}/weather_forecasts.parquet');
create or replace table berlin_temp as select * from read_parquet('{data}/berlin_temp.parquet');

-- hourly price series (the market moved from 60- to 15-minute products on 1 Oct 2025)
create or replace view prices_hourly as
select date_trunc('hour', ts) as ts, avg(ct_kwh) as ct_kwh, count(*) as n
from prices group by 1;

-- daily shape: how much is there to gain from moving load?
create or replace view daily_shape as
select cast(local_ts as date) as day, count(*) as intervals, avg(ct_kwh) as mean_ct,
       min(ct_kwh) as min_ct, max(ct_kwh) as max_ct, max(ct_kwh) - min(ct_kwh) as spread_ct,
       count(*) filter (where ct_kwh < 0) as neg_intervals,
       arg_min(hour(local_ts), ct_kwh) as cheapest_hour, arg_max(hour(local_ts), ct_kwh) as dearest_hour
from prices group by 1;

-- month view with the previous month alongside (window function)
create or replace view monthly as
select date_trunc('month', day) as month, avg(mean_ct) as mean_ct, median(spread_ct) as median_spread_ct,
       100.0 * sum(neg_intervals) / sum(intervals) as neg_pct,
       avg(mean_ct) - lag(avg(mean_ct)) over (order by date_trunc('month', day)) as change_vs_prev_month
from daily_shape group by 1;
