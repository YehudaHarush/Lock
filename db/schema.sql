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
