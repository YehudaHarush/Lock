-- 008: coins, the money that buys themes. Stars only open vaults.
-- Safe to run on the live database, and safe to run more than once. Nothing existing is deleted.
--  * coin_log holds every payment and purchase; a player's balance is its sum.
--    (player_id, kind, ref) is unique, so nothing is ever paid twice:
--      level   ref = level number   10 per star, best result so far
--      daily   ref = day            100, plus 10 for each earlier day in the streak (up to 50)
--      rank    ref = day            50 / 30 / 20 for places 1-3, once the day is over, if 5 or more solved it
--      random  ref = puzzle seed    10 per star for the first 3 a day, then 10 each
--      buy     ref = theme id       minus the price
--  * Players who already have stars get their level coins now.
--  * A streak survives one missed day a week, here and in the profile and share picture.

create table if not exists public.coin_log (
  player_id  uuid not null references public.players (player_id) on delete cascade,
  kind       text not null check (kind in ('level', 'daily', 'rank', 'random', 'buy')),
  ref        text not null,
  amount     int  not null,
  created_at timestamptz not null default now(),
  primary key (player_id, kind, ref)
);
alter table public.coin_log enable row level security;
revoke all on public.coin_log from anon, authenticated;

-- Theme prices (the game shows the same numbers: SKINS in index.html)
create table if not exists public.skins (id text primary key, price int not null check (price > 0));
insert into public.skins (id, price) values ('neon', 300), ('bank', 700), ('antique', 1200), ('royal', 2000)
on conflict (id) do nothing;
alter table public.skins enable row level security;
revoke all on public.skins from anon, authenticated;

-- Leaderboard prizes start with the day this file first runs, not with older days
alter table public.daily_settings add column if not exists coins_from date;
update public.daily_settings set coins_from = public.il_today() where coins_from is null;

-- Level coins for the stars players already have
insert into public.coin_log (player_id, kind, ref, amount)
select p.player_id, 'level', d.key, 10 * (d.value #>> '{}')::int
from public.players p, jsonb_each(coalesce(p.progress->'done', '{}'::jsonb)) d
where d.value #>> '{}' ~ '^[1-3]$'
on conflict (player_id, kind, ref) do nothing;

-- Streak of solved days as of p_day. One missed day is forgiven if none was in the 7 days before it.
-- cur: the streak still alive; next: what it is (or becomes) with p_day solved; best: the longest so far.
create or replace function public.daily_streak(p_player uuid, p_day date, out cur int, out next int, out best int)
language plpgsql stable set search_path = public as $$
declare x date; prev date; miss date;
begin
  cur := 0; best := 0;
  for x in select day from daily_runs
            where player_id = p_player and finished_at is not null and day <= p_day order by day
  loop
    if x = prev + 1 then cur := cur + 1;
    elsif x = prev + 2 and (miss is null or prev + 1 - miss >= 7) then cur := cur + 1; miss := prev + 1;
    else cur := 1; miss := null;
    end if;
    prev := x; best := greatest(best, cur);
  end loop;
  if prev = p_day then next := cur;
  elsif prev = p_day - 1 or (prev = p_day - 2 and (miss is null or prev + 1 - miss >= 7)) then next := cur + 1;
  else cur := 0; next := 1;
  end if;
end $$;

create or replace function public.daily_coins(p_streak int) returns int
language sql immutable as $$ select 100 + least(50, 10 * (greatest(p_streak, 1) - 1)) $$;

-- Solving the daily puzzle pays right away
create or replace function public.pay_daily() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into coin_log (player_id, kind, ref, amount)
  values (new.player_id, 'daily', new.day::text, daily_coins((daily_streak(new.player_id, new.day)).cur))
  on conflict (player_id, kind, ref) do nothing;
  return null;
end $$;
drop trigger if exists daily_runs_pay on public.daily_runs;
create trigger daily_runs_pay after update of finished_at on public.daily_runs
  for each row when (old.finished_at is null and new.finished_at is not null)
  execute function public.pay_daily();

-- What the game needs to show
create or replace function public.wallet_state(p_player uuid) returns jsonb
language sql stable set search_path = public as $$
  select jsonb_build_object(
    'coins',  coalesce((select sum(amount) from coin_log where player_id = p_player), 0),
    'paid',   coalesce((select jsonb_object_agg(ref, amount / 10) from coin_log where player_id = p_player and kind = 'level'), '{}'::jsonb),
    'own',    coalesce((select jsonb_agg(ref) from coin_log where player_id = p_player and kind = 'buy'), '[]'::jsonb),
    'day',    il_today(),
    'random', (select count(*) from coin_log where player_id = p_player and kind = 'random'
                and (created_at at time zone 'Asia/Jerusalem')::date = il_today()),
    'streak', s.cur,
    'next',   daily_coins(s.next),
    'daily',  (select amount from coin_log where player_id = p_player and kind = 'daily' and ref = il_today()::text))
  from daily_streak(p_player, il_today()) s $$;

-- Pays waiting random challenges ([{"s": seed, "st": stars}]) and leaderboard prizes, returns the wallet.
-- prizes: the ones paid by this call. Only runs finished before midnight compete, so a day's places are final.
create or replace function public.wallet(p_player uuid, p_random jsonb default '[]'::jsonb) returns jsonb
language plpgsql security definer set search_path = public as $$
declare x jsonb; n int; won jsonb;
begin
  perform ensure_player(p_player, null);  -- also locks the player's row

  select count(*) into n from coin_log where player_id = p_player and kind = 'random'
    and (created_at at time zone 'Asia/Jerusalem')::date = il_today();
  if jsonb_typeof(p_random) = 'array' then
    for x in select value from jsonb_array_elements(p_random) limit 50 loop
      continue when coalesce(x->>'s', '') !~ '^[0-9]{1,10}$' or coalesce(x->>'st', '') !~ '^[1-3]$' or n >= 200;
      insert into coin_log (player_id, kind, ref, amount)
      values (p_player, 'random', x->>'s', case when n < 3 then 10 * (x->>'st')::int else 10 end)
      on conflict (player_id, kind, ref) do nothing;
      if found then n := n + 1; end if;
    end loop;
  end if;

  with mine as (
    select day from daily_runs
     where player_id = p_player and finished_at is not null
       and day < il_today() and day >= il_today() - 30
       and day >= (select coins_from from daily_settings where id)
       and not exists (select 1 from coin_log where player_id = p_player and kind = 'rank' and ref = day::text)
  ), t as (
    select r.day, r.player_id, count(*) over (partition by r.day) as solvers,
           row_number() over (partition by r.day order by run_score(r), r.finished_at, r.player_id) as rk
      from daily_runs r
     where r.day in (select day from mine)
       and r.finished_at < (r.day + 1)::timestamp at time zone 'Asia/Jerusalem'
  ), paid as (
    insert into coin_log (player_id, kind, ref, amount)
    select p_player, 'rank', day::text, (array[50, 30, 20])[rk] from t
     where player_id = p_player and rk <= 3 and solvers >= 5
    on conflict (player_id, kind, ref) do nothing
    returning ref, amount
  )
  select coalesce(jsonb_agg(jsonb_build_object('day', ref, 'amount', amount,
                    'rank', array_position(array[50, 30, 20], amount)) order by ref), '[]'::jsonb)
    into won from paid;

  return wallet_state(p_player) || jsonb_build_object('prizes', won);
end $$;

-- Buy a theme. Raises 'not enough'. Buying one you own changes nothing.
create or replace function public.skin_buy(p_player uuid, p_skin text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare cost int;
begin
  perform ensure_player(p_player, null);  -- also locks the player's row, so two taps can't spend the same coins
  select price into cost from skins where id = p_skin;
  if not found then raise exception 'no such theme'; end if;
  if not exists (select 1 from coin_log where player_id = p_player and kind = 'buy' and ref = p_skin) then
    if coalesce((select sum(amount) from coin_log where player_id = p_player), 0) < cost then
      raise exception 'not enough';
    end if;
    insert into coin_log (player_id, kind, ref, amount) values (p_player, 'buy', p_skin, -cost);
  end if;
  return wallet_state(p_player);
end $$;

-- Saving level progress now pays for new stars too. A progress reset keeps the coins,
-- and stars that were already paid for don't pay again.
create or replace function public.progress_save(p_player uuid, p_done jsonb) returns json
language plpgsql security definer set search_path = public as $$
declare merged jsonb; k text; v int; cur jsonb;
begin
  if jsonb_typeof(p_done) <> 'object' then raise exception 'bad progress'; end if;
  perform ensure_player(p_player, null);
  select coalesce(progress->'done', '{}'::jsonb) into cur from players where player_id = p_player;
  merged := cur;
  for k, v in select key, (value #>> '{}')::int from jsonb_each(p_done)
             where key ~ '^[0-9]{1,2}$' and key::int between 1 and 40 and value #>> '{}' ~ '^[1-3]$'
  loop
    if coalesce((merged->>k)::int, 0) < v then merged := merged || jsonb_build_object(k, v); end if;
  end loop;
  update players set progress = jsonb_build_object('done', merged), progress_at = now(), last_seen = now()
   where player_id = p_player;
  insert into coin_log (player_id, kind, ref, amount)
  select p_player, 'level', key, 10 * (value #>> '{}')::int from jsonb_each(merged)
  on conflict (player_id, kind, ref) do update set amount = excluded.amount
    where coin_log.amount < excluded.amount;
  return json_build_object('done', merged);
end $$;

-- Profile and share picture: the same functions as before, with the forgiving streak
create or replace function public.player_profile(p_player uuid) returns json
language plpgsql security definer set search_path = public as $$
declare pl players; st json;
begin
  select * into pl from players where player_id = p_player;
  with mine as (
    select r.day, r.finished_at, run_score(r) as sc from daily_runs r where r.player_id = p_player
  ), solved as (
    select day from mine where finished_at is not null
  ), ranked as (
    select r.player_id, rank() over (partition by r.day order by run_score(r), r.finished_at) as rk
    from daily_runs r
    where r.finished_at is not null and r.day in (select day from solved)
  )
  select json_build_object(
    'played',      (select count(*) from mine),
    'solved',      (select count(*) from solved),
    'wins',        (select count(*) from ranked where player_id = p_player and rk = 1),
    'streak',      s.cur,
    'best_streak', s.best,
    'avg_ms',      (select avg(sc)::bigint from mine where finished_at is not null),
    'best_ms',     (select min(sc) from mine where finished_at is not null)
  ) into st from daily_streak(p_player, il_today()) s;
  return json_build_object(
    'exists', pl.player_id is not null,
    'nickname', pl.nickname,
    'has_code', pl.recovery_hash is not null,
    'stats', st);
end $$;

create or replace function public.daily_share(p_player uuid) returns json
language plpgsql stable security definer set search_path = public as $$
declare
  d date := il_today();
  r daily_runs;
begin
  select * into r from daily_runs where day = d and player_id = p_player and finished_at is not null;
  if not found then return null; end if;
  return json_build_object(
    'day', d,
    'num', d - (select min(day) from daily_runs) + 1,
    'score_ms', run_score(r),
    'wrong', r.wrong,
    'hints', cardinality(r.hints) + cardinality(r.elims),
    'rank', (select count(*) + 1 from daily_runs o
              where o.day = d and o.finished_at is not null
                and (run_score(o) < run_score(r) or (run_score(o) = run_score(r) and o.finished_at < r.finished_at))),
    'solvers', (select count(*) from daily_runs o where o.day = d and o.finished_at is not null),
    'streak', (daily_streak(p_player, d)).cur);
end $$;

revoke all on function public.daily_streak(uuid, date), public.daily_coins(int), public.pay_daily(),
  public.wallet_state(uuid), public.wallet(uuid, jsonb), public.skin_buy(uuid, text) from public, anon, authenticated;
grant execute on function public.wallet(uuid, jsonb)   to anon, authenticated;
grant execute on function public.skin_buy(uuid, text)  to anon, authenticated;
