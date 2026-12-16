-- פתח את המנעול: החידה היומית וטבלת הדירוג
-- מריצים פעם אחת ב-SQL Editor של Supabase.

-- הפתרונות של החידות היומיות (נעול לגמרי, רק הפונקציות למטה קוראות ממנו)
create table if not exists public.daily_puzzles (
  day    date primary key,
  secret text  not null check (secret ~ '^[0-9]{4}$'),
  clues  jsonb not null
);

-- משחק של שחקן ביום מסוים. ניסיון אחד ליום לכל שחקן.
create table if not exists public.daily_runs (
  day         date not null,
  player_id   uuid not null,
  nickname    text not null check (char_length(nickname) between 2 and 16),
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  wrong       int not null default 0,
  hints       int[] not null default '{}',
  primary key (day, player_id)
);

-- כינוי אחד לכל שחקן ביום (בלי תלות באותיות גדולות/קטנות)
create unique index if not exists daily_runs_name on public.daily_runs (day, lower(nickname));

alter table public.daily_puzzles enable row level security;
alter table public.daily_runs    enable row level security;
revoke all on public.daily_puzzles, public.daily_runs from anon, authenticated;

-- היום לפי שעון ישראל
create or replace function public.il_today() returns date
language sql stable as $$ select (now() at time zone 'Asia/Jerusalem')::date $$;

-- ניקוד: זמן + 10 שניות לכל ניסיון שגוי + 30 שניות לכל רמז
create or replace function public.run_ms(r public.daily_runs) returns bigint
language sql immutable as $$
  select (extract(epoch from (r.finished_at - r.started_at)) * 1000)::bigint $$;

create or replace function public.run_score(r public.daily_runs) returns bigint
language sql immutable as $$
  select public.run_ms(r) + r.wrong * 10000 + cardinality(r.hints) * 30000 $$;

-- מצב השחקן (משמש את כל הפונקציות)
create or replace function public.run_state(r public.daily_runs, s text) returns json
language sql stable as $$
  select json_build_object(
    'day', r.day,
    'nickname', r.nickname,
    'elapsed_ms', (extract(epoch from (coalesce(r.finished_at, now()) - r.started_at)) * 1000)::bigint,
    'finished', r.finished_at is not null,
    'wrong', r.wrong,
    'hints', coalesce((select json_agg(json_build_object('i', i, 'd', substr(s, i + 1, 1)::int))
                       from unnest(r.hints) as i), '[]'::json),
    'score_ms', case when r.finished_at is not null then public.run_score(r) end,
    'rank', case when r.finished_at is not null then
      (select count(*) + 1 from public.daily_runs o
        where o.day = r.day and o.finished_at is not null
          and (public.run_score(o) < public.run_score(r)
               or (public.run_score(o) = public.run_score(r) and o.finished_at < r.finished_at))) end,
    'solvers', (select count(*) from public.daily_runs o where o.day = r.day and o.finished_at is not null)
  ) $$;

-- פתיחת החידה של היום: השעון מתחיל כאן, בשרת, והרמזים נשלחים רק עכשיו
create or replace function public.daily_start(p_player uuid, p_name text) returns json
language plpgsql security definer set search_path = public as $$
declare d date := il_today(); r daily_runs; s text; cl jsonb;
begin
  select secret, clues into s, cl from daily_puzzles where day = d;
  if s is null then raise exception 'no puzzle for %', d; end if;
  begin
    insert into daily_runs (day, player_id, nickname)
    values (d, p_player, left(btrim(p_name), 16))
    on conflict (day, player_id) do nothing;
  exception when unique_violation then
    raise exception 'name taken';
  end;
  select * into r from daily_runs where day = d and player_id = p_player;
  return (run_state(r, s)::jsonb || jsonb_build_object('clues', cl))::json;
end $$;

-- בדיקת ניחוש
create or replace function public.daily_check(p_player uuid, p_day date, p_guess text) returns json
language plpgsql security definer set search_path = public as $$
declare r daily_runs; s text;
begin
  if p_day < il_today() - 1 then raise exception 'too late'; end if;
  if p_guess !~ '^[0-9]{4}$' then raise exception 'bad guess'; end if;
  select * into r from daily_runs where day = p_day and player_id = p_player for update;
  if not found then raise exception 'not started'; end if;
  select secret into s from daily_puzzles where day = p_day;
  if r.finished_at is null then
    if p_guess = s then
      update daily_runs set finished_at = now() where day = p_day and player_id = p_player returning * into r;
    else
      update daily_runs set wrong = wrong + 1 where day = p_day and player_id = p_player returning * into r;
    end if;
  end if;
  return (json_build_object('ok', p_guess = s)::jsonb || run_state(r, s)::jsonb)::json;
end $$;

-- רמז: חושף ספרה אחת במקומה (עד 3)
create or replace function public.daily_hint(p_player uuid, p_day date) returns json
language plpgsql security definer set search_path = public as $$
declare r daily_runs; s text; pos int;
begin
  select * into r from daily_runs where day = p_day and player_id = p_player for update;
  if not found then raise exception 'not started'; end if;
  select secret into s from daily_puzzles where day = p_day;
  if r.finished_at is null and cardinality(r.hints) < 3 then
    select i into pos from generate_series(0, 3) as i
      where not (i = any (r.hints)) order by random() limit 1;
    update daily_runs set hints = hints || pos where day = p_day and player_id = p_player returning * into r;
  end if;
  return run_state(r, s);
end $$;

-- טבלת הדירוג של יום (50 הראשונים, ותמיד גם השורה שלי)
create or replace function public.daily_board(p_player uuid, p_day date) returns json
language sql stable security definer set search_path = public as $$
  with t as (
    select nickname, run_ms(r) as ms, run_score(r) as score_ms, wrong, cardinality(hints) as hints,
           player_id = p_player as me,
           rank() over (order by run_score(r), finished_at) as rank
    from daily_runs r where day = p_day and finished_at is not null
  )
  select json_build_object(
    'day', p_day,
    'players', (select count(*) from daily_runs where day = p_day),
    'rows', coalesce((select json_agg(t order by rank) from t where rank <= 50 or me), '[]'::json))
$$;

revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.daily_start(uuid, text)      to anon, authenticated;
grant execute on function public.daily_check(uuid, date, text) to anon, authenticated;
grant execute on function public.daily_hint(uuid, date)        to anon, authenticated;
grant execute on function public.daily_board(uuid, date)       to anon, authenticated;

-- ===== 002: hint rules (same as db/migrations/002_hint_rules.sql) =====
-- 002: hint rules in a settings table, and the hint now rules out a digit.
-- Safe to run on the live database, and safe to run more than once.
--  * daily_settings holds the current rules. Change them later with one UPDATE.
--  * Each run keeps the rules it started with, so older days keep their scores.
--    Runs that already exist get the old rules (3 hints, +30 s each, +10 s per wrong guess).
--  * daily_hint now picks a digit that is not in the code and adds it to elims.

-- Current rules (one row)
create table if not exists public.daily_settings (
  id           boolean primary key default true check (id),
  max_hints    int not null,
  hint_pen_ms  int not null,
  wrong_pen_ms int not null
);
insert into public.daily_settings (id, max_hints, hint_pen_ms, wrong_pen_ms)
values (true, 1, 30000, 20000)
on conflict (id) do nothing;
alter table public.daily_settings enable row level security;
revoke all on public.daily_settings from anon, authenticated;

-- Rules saved on each run (existing rows get the old rules)
alter table public.daily_runs
  add column if not exists elims        int[] not null default '{}',
  add column if not exists max_hints    int   not null default 3,
  add column if not exists hint_pen_ms  int   not null default 30000,
  add column if not exists wrong_pen_ms int   not null default 10000;

-- Score: time + this run's penalties
create or replace function public.run_score(r public.daily_runs) returns bigint
language sql immutable as $$
  select public.run_ms(r)
       + r.wrong * r.wrong_pen_ms
       + (cardinality(r.hints) + cardinality(r.elims)) * r.hint_pen_ms $$;

create or replace function public.run_state(r public.daily_runs, s text) returns json
language sql stable as $$
  select json_build_object(
    'day', r.day,
    'nickname', r.nickname,
    'elapsed_ms', (extract(epoch from (coalesce(r.finished_at, now()) - r.started_at)) * 1000)::bigint,
    'finished', r.finished_at is not null,
    'wrong', r.wrong,
    'hints', coalesce((select json_agg(json_build_object('i', i, 'd', substr(s, i + 1, 1)::int))
                       from unnest(r.hints) as i), '[]'::json),
    'elims', to_json(r.elims),
    'max_hints', r.max_hints,
    'hint_pen_ms', r.hint_pen_ms,
    'wrong_pen_ms', r.wrong_pen_ms,
    'score_ms', case when r.finished_at is not null then public.run_score(r) end,
    'rank', case when r.finished_at is not null then
      (select count(*) + 1 from public.daily_runs o
        where o.day = r.day and o.finished_at is not null
          and (public.run_score(o) < public.run_score(r)
               or (public.run_score(o) = public.run_score(r) and o.finished_at < r.finished_at))) end,
    'solvers', (select count(*) from public.daily_runs o where o.day = r.day and o.finished_at is not null)
  ) $$;

-- Start today's puzzle with today's rules
create or replace function public.daily_start(p_player uuid, p_name text) returns json
language plpgsql security definer set search_path = public as $$
declare d date := il_today(); r daily_runs; s text; cl jsonb; st daily_settings;
begin
  select secret, clues into s, cl from daily_puzzles where day = d;
  if s is null then raise exception 'no puzzle for %', d; end if;
  select * into st from daily_settings where id;
  begin
    insert into daily_runs (day, player_id, nickname, max_hints, hint_pen_ms, wrong_pen_ms)
    values (d, p_player, left(btrim(p_name), 16), st.max_hints, st.hint_pen_ms, st.wrong_pen_ms)
    on conflict (day, player_id) do nothing;
  exception when unique_violation then
    raise exception 'name taken';
  end;
  select * into r from daily_runs where day = d and player_id = p_player;
  return (run_state(r, s)::jsonb || jsonb_build_object('clues', cl))::json;
end $$;

-- Hint: rule out one digit that is not in the code, preferring one the clues have not already ruled out
create or replace function public.daily_hint(p_player uuid, p_day date) returns json
language plpgsql security definer set search_path = public as $$
declare r daily_runs; s text; cl jsonb; pick int;
begin
  select * into r from daily_runs where day = p_day and player_id = p_player for update;
  if not found then raise exception 'not started'; end if;
  select secret, clues into s, cl from daily_puzzles where day = p_day;
  if r.finished_at is null and cardinality(r.hints) + cardinality(r.elims) < r.max_hints then
    select dg into pick from generate_series(0, 9) as dg
      where strpos(s, dg::text) = 0 and not (dg = any (r.elims))
        and not exists (select 1 from jsonb_array_elements(cl) k
                        where (k->>'b')::int + (k->>'c')::int = 0 and strpos(k->>'g', dg::text) > 0)
      order by random() limit 1;
    if pick is null then
      select dg into pick from generate_series(0, 9) as dg
        where strpos(s, dg::text) = 0 and not (dg = any (r.elims))
        order by random() limit 1;
    end if;
    if pick is not null then
      update daily_runs set elims = elims || pick where day = p_day and player_id = p_player returning * into r;
    end if;
  end if;
  return run_state(r, s);
end $$;

-- Leaderboard: hints counts both kinds
create or replace function public.daily_board(p_player uuid, p_day date) returns json
language sql stable security definer set search_path = public as $$
  with t as (
    select nickname, run_ms(r) as ms, run_score(r) as score_ms, wrong,
           cardinality(hints) + cardinality(elims) as hints,
           player_id = p_player as me,
           rank() over (order by run_score(r), finished_at) as rank
    from daily_runs r where day = p_day and finished_at is not null
  )
  select json_build_object(
    'day', p_day,
    'players', (select count(*) from daily_runs where day = p_day),
    'rows', coalesce((select json_agg(t order by rank) from t where rank <= 50 or me), '[]'::json))
$$;

-- Today's rules, for the "ready?" screen (does not start the clock)
create or replace function public.daily_rules() returns json
language sql stable security definer set search_path = public as $$
  select json_build_object('max_hints', max_hints, 'hint_pen_ms', hint_pen_ms, 'wrong_pen_ms', wrong_pen_ms)
  from daily_settings where id
$$;

revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.daily_start(uuid, text)       to anon, authenticated;
grant execute on function public.daily_check(uuid, date, text) to anon, authenticated;
grant execute on function public.daily_hint(uuid, date)        to anon, authenticated;
grant execute on function public.daily_board(uuid, date)       to anon, authenticated;
grant execute on function public.daily_rules()                 to anon, authenticated;

-- ===== 003: players (same as db/migrations/003_players.sql) =====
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

-- ===== 004: daily_runs -> players foreign key (same as db/migrations/004_runs_player_fk.sql) =====
-- 004: daily_runs.player_id references players, with ON DELETE CASCADE.
-- Deleting a player now deletes their daily runs too, so they leave every leaderboard.
-- Safe to run on the live database, and safe to run more than once.

-- 1. Any run whose player row is missing (for example, a player deleted by hand) gets
--    one back first, so the constraint can be added. Same naming rule as in 003.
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

-- 2. The foreign key
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'daily_runs_player_fk') then
    alter table public.daily_runs
      add constraint daily_runs_player_fk
      foreign key (player_id) references public.players (player_id) on delete cascade;
  end if;
end $$;

-- 3. Index for the cascade and for per-player stats (the primary key starts with day)
create index if not exists daily_runs_player on public.daily_runs (player_id);

-- ===== 005_feedback.sql =====
-- 005: bug reports from the game.
-- Players send a short message with some context (version, screen, device).
-- Only the server function can write; nobody can read through the API.
-- Read them in the Table Editor or with:
--   select created_at, nickname, message, context from feedback order by created_at desc;

create table if not exists public.feedback (
  id          bigint generated always as identity primary key,
  created_at  timestamptz not null default now(),
  player_id   uuid,
  nickname    text,
  message     text not null check (char_length(message) between 3 and 1000),
  context     jsonb not null default '{}'::jsonb
);
create index if not exists feedback_player_time on public.feedback (player_id, created_at);
alter table public.feedback enable row level security;
revoke all on public.feedback from anon, authenticated;

create or replace function public.feedback_send(p_player uuid, p_message text, p_context jsonb default '{}'::jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  m   text := left(btrim(coalesce(p_message, '')), 1000);
  ctx jsonb;
begin
  if p_player is null then raise exception 'no player'; end if;
  if char_length(m) < 3 then raise exception 'too short'; end if;
  -- at most 5 a day per player, and a ceiling for everyone together
  if (select count(*) from feedback where player_id = p_player and created_at > now() - interval '1 day') >= 5 then
    raise exception 'too many';
  end if;
  if (select count(*) from feedback where created_at > now() - interval '1 hour') >= 200 then
    raise exception 'too many';
  end if;
  -- keep only short text values from the context: 20 keys, 200 characters each
  select coalesce(jsonb_object_agg(left(key, 30), left(coalesce(value #>> '{}', value::text), 200)), '{}'::jsonb)
    into ctx
    from (select key, value from jsonb_each(case when jsonb_typeof(p_context) = 'object' then p_context else '{}'::jsonb end) limit 20) t;
  insert into feedback (player_id, nickname, message, context)
  values (p_player, (select nickname from players where player_id = p_player), m, ctx);
  return jsonb_build_object('ok', true);
end
$$;

revoke all on function public.feedback_send(uuid, text, jsonb) from public;
grant execute on function public.feedback_send(uuid, text, jsonb) to anon, authenticated;

-- ===== 006_name_free.sql =====
-- 006: lets the game check a nickname when the player picks it,
-- instead of finding out it is taken only when the daily puzzle starts.
-- Read-only: answers true if no other player has this name (any letter case).

create or replace function public.name_free(p_player uuid, p_name text)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select not exists (
    select 1 from players
    where lower(nickname) = lower(btrim(coalesce(p_name, '')))
      and player_id is distinct from p_player
  );
$$;

revoke all on function public.name_free(uuid, text) from public;
grant execute on function public.name_free(uuid, text) to anon, authenticated;

-- 007: data for the "share result" picture of the daily puzzle.
-- Returns null until the player has solved today's puzzle; then today's number,
-- score, wrong guesses, hints, rank, solvers and the player's streak of days in a row.
-- Read-only. Safe to run again.

create or replace function public.daily_share(p_player uuid) returns json
language plpgsql stable security definer set search_path = public as $$
declare
  d date := il_today();
  r daily_runs;
  streak int;
begin
  select * into r from daily_runs where day = d and player_id = p_player and finished_at is not null;
  if not found then return null; end if;
  -- days in a row that end today: solved days minus their row number stay equal while there is no gap
  with s as (
    select day, day - (row_number() over (order by day))::int as g
    from daily_runs where player_id = p_player and finished_at is not null and day <= d
  )
  select count(*) into streak from s where g = (select g from s where day = d);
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
    'streak', streak);
end $$;

revoke all on function public.daily_share(uuid) from public;
grant execute on function public.daily_share(uuid) to anon, authenticated;
