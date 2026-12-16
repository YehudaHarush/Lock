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
