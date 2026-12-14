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
