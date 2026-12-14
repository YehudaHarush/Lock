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
