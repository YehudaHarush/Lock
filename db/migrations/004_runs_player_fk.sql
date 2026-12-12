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
