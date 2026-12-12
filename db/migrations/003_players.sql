-- 003: players. One row per player with a nickname that is theirs alone, their saved
-- progress, and a recovery code (stored only as a hash).
-- Safe to run on the live database, and safe to run more than once.
--  * Everyone who already played the daily puzzle gets a player row with their latest
--    nickname. If two players used the same name, the one who joined first keeps it and
--    the other gets a number added (for example "דני2").
--  * Renaming updates the name everywhere, older leaderboards included.
--  * Nothing in daily_runs is deleted; scores and times stay as they are.

create table if not exists public.players (
  player_id     uuid primary key,
  nickname      text check (nickname is null or char_length(nickname) between 2 and 16),
  created_at    timestamptz not null default now(),
  last_seen     timestamptz not null default now(),
  recovery_hash bytea,
  progress      jsonb not null default '{"done": {}}'::jsonb,
  progress_at   timestamptz
);
create unique index if not exists players_name on public.players (lower(nickname));
create unique index if not exists players_recovery on public.players (recovery_hash);
alter table public.players enable row level security;
revoke all on public.players from anon, authenticated;

-- Names are now unique per player for good, so the per-day name rule is no longer needed
drop index if exists public.daily_runs_name;

-- Backfill: everyone who played the daily puzzle, earliest player first
do $$
declare r record; nm text; k int;
begin
  for r in
    select player_id,
           (array_agg(nickname order by started_at desc))[1] as nickname,
           min(started_at) as first_at, max(started_at) as last_at
    from public.daily_runs
    where player_id not in (select player_id from public.players)
    group by player_id
    order by min(started_at)
  loop
    nm := r.nickname; k := 1;
    while exists (select 1 from public.players where lower(nickname) = lower(nm)) loop
      k := k + 1; nm := left(r.nickname, 14) || k;
    end loop;
    insert into public.players (player_id, nickname, created_at, last_seen)
    values (r.player_id, nm, r.first_at, r.last_at);
    update public.daily_runs set nickname = nm where player_id = r.player_id and nickname <> nm;
  end loop;
end $$;

-- Find or create a player (with a name if given). Raises 'name taken'.
create or replace function public.ensure_player(p_player uuid, p_name text) returns public.players
language plpgsql security definer set search_path = public as $$
declare pl players; nm text := nullif(left(btrim(coalesce(p_name, '')), 16), '');
begin
  select * into pl from players where player_id = p_player for update;
  if not found then
    begin
      insert into players (player_id, nickname) values (p_player, nm) returning * into pl;
    exception when unique_violation then
      raise exception 'name taken';
    end;
  else
    if pl.nickname is null and nm is not null then
      begin
        update players set nickname = nm where player_id = p_player returning * into pl;
      exception when unique_violation then
        raise exception 'name taken';
      end;
    end if;
    update players set last_seen = now() where player_id = p_player returning * into pl;
  end if;
  return pl;
end $$;

-- Daily start now takes the name from the player row
create or replace function public.daily_start(p_player uuid, p_name text) returns json
language plpgsql security definer set search_path = public as $$
declare d date := il_today(); r daily_runs; s text; cl jsonb; st daily_settings; pl players;
begin
  select secret, clues into s, cl from daily_puzzles where day = d;
  if s is null then raise exception 'no puzzle for %', d; end if;
  pl := ensure_player(p_player, p_name);
  if pl.nickname is null then raise exception 'need name'; end if;
  select * into st from daily_settings where id;
  insert into daily_runs (day, player_id, nickname, max_hints, hint_pen_ms, wrong_pen_ms)
  values (d, p_player, pl.nickname, st.max_hints, st.hint_pen_ms, st.wrong_pen_ms)
  on conflict (day, player_id) do nothing;
  select * into r from daily_runs where day = d and player_id = p_player;
  return (run_state(r, s)::jsonb || jsonb_build_object('clues', cl, 'nickname', pl.nickname))::json;
end $$;

-- Leaderboard shows each player's current name
create or replace function public.daily_board(p_player uuid, p_day date) returns json
language sql stable security definer set search_path = public as $$
  with t as (
    select coalesce(p.nickname, r.nickname) as nickname, run_ms(r) as ms, run_score(r) as score_ms, r.wrong,
           cardinality(r.hints) + cardinality(r.elims) as hints,
           r.player_id = p_player as me,
           rank() over (order by run_score(r), r.finished_at) as rank
    from daily_runs r left join players p using (player_id)
    where r.day = p_day and r.finished_at is not null
  )
  select json_build_object(
    'day', p_day,
    'players', (select count(*) from daily_runs where day = p_day),
    'rows', coalesce((select json_agg(t order by rank) from t where rank <= 50 or me), '[]'::json))
$$;

-- Profile: name, whether a recovery code exists, and daily stats
create or replace function public.player_profile(p_player uuid) returns json
language plpgsql security definer set search_path = public as $$
declare pl players; st json;
begin
  select * into pl from players where player_id = p_player;
  with mine as (
    select r.day, r.finished_at, run_score(r) as sc from daily_runs r where r.player_id = p_player
  ), solved as (
    select day from mine where finished_at is not null
  ), runs as (
    select day, max(day) over () as last_day,
           day - (row_number() over (order by day))::int as grp
    from solved
  ), groups as (
    select count(*) as len, max(day) as last from runs group by grp
  ), ranked as (
    select r.player_id, rank() over (partition by r.day order by run_score(r), r.finished_at) as rk
    from daily_runs r
    where r.finished_at is not null and r.day in (select day from solved)
  )
  select json_build_object(
    'played',      (select count(*) from mine),
    'solved',      (select count(*) from solved),
    'wins',        (select count(*) from ranked where player_id = p_player and rk = 1),
    'streak',      coalesce((select len from groups where last >= il_today() - 1 order by last desc limit 1), 0),
    'best_streak', coalesce((select max(len) from groups), 0),
    'avg_ms',      (select avg(sc)::bigint from mine where finished_at is not null),
    'best_ms',     (select min(sc) from mine where finished_at is not null)
  ) into st;
  return json_build_object(
    'exists', pl.player_id is not null,
    'nickname', pl.nickname,
    'has_code', pl.recovery_hash is not null,
    'stats', st);
end $$;

-- Rename everywhere (older leaderboards too). Raises 'name taken'.
create or replace function public.player_rename(p_player uuid, p_name text) returns json
language plpgsql security definer set search_path = public as $$
declare nm text := left(btrim(coalesce(p_name, '')), 16);
begin
  if char_length(nm) < 2 then raise exception 'name too short'; end if;
  perform ensure_player(p_player, null);
  begin
    update players set nickname = nm, last_seen = now() where player_id = p_player;
  exception when unique_violation then
    raise exception 'name taken';
  end;
  update daily_runs set nickname = nm where player_id = p_player;
  return player_profile(p_player);
end $$;

-- New recovery code (replaces the old one). Only its hash is stored; the code is returned once.
create or replace function public.player_code(p_player uuid) returns text
language plpgsql security definer set search_path = public as $$
declare abc text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; b bytea; code text; tries int := 0;
begin
  perform ensure_player(p_player, null);
  loop
    b := uuid_send(gen_random_uuid()) || uuid_send(gen_random_uuid());
    code := '';
    for i in 0..7 loop
      code := code || substr(abc, get_byte(b, i * 2) % 32 + 1, 1);
    end loop;
    begin
      update players set recovery_hash = sha256(convert_to(code, 'UTF8')) where player_id = p_player;
      exit;
    exception when unique_violation then
      tries := tries + 1;
      if tries > 5 then raise; end if;
    end;
  end loop;
  return left(code, 4) || '-' || right(code, 4);
end $$;

-- Restore on another device with the recovery code
create or replace function public.player_restore(p_code text) returns json
language plpgsql security definer set search_path = public as $$
declare c text := upper(regexp_replace(coalesce(p_code, ''), '[^A-Za-z0-9]', '', 'g')); pl players;
begin
  perform pg_sleep(0.4);  -- slows down guessing
  if char_length(c) <> 8 then raise exception 'bad code'; end if;
  select * into pl from players where recovery_hash = sha256(convert_to(c, 'UTF8'));
  if not found then raise exception 'bad code'; end if;
  update players set last_seen = now() where player_id = pl.player_id;
  return json_build_object('player_id', pl.player_id, 'nickname', pl.nickname, 'progress', pl.progress);
end $$;

-- Save level progress: keeps the best stars for each level from both sides, returns the result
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
  return json_build_object('done', merged);
end $$;

-- Progress reset from the game: clears saved stars (name, code and daily results stay)
create or replace function public.progress_reset(p_player uuid) returns json
language plpgsql security definer set search_path = public as $$
begin
  update players set progress = '{"done": {}}'::jsonb, progress_at = now() where player_id = p_player;
  return json_build_object('done', '{}'::json);
end $$;

revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.daily_start(uuid, text)       to anon, authenticated;
grant execute on function public.daily_check(uuid, date, text) to anon, authenticated;
grant execute on function public.daily_hint(uuid, date)        to anon, authenticated;
grant execute on function public.daily_board(uuid, date)       to anon, authenticated;
grant execute on function public.daily_rules()                 to anon, authenticated;
grant execute on function public.player_profile(uuid)          to anon, authenticated;
grant execute on function public.player_rename(uuid, text)     to anon, authenticated;
grant execute on function public.player_code(uuid)             to anon, authenticated;
grant execute on function public.player_restore(text)          to anon, authenticated;
grant execute on function public.progress_save(uuid, jsonb)    to anon, authenticated;
grant execute on function public.progress_reset(uuid)          to anon, authenticated;
