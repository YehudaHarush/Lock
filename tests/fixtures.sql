-- Test puzzle for CI (not one of the real daily puzzles)
insert into public.daily_puzzles(day,secret,clues) values
  (public.il_today(),'2150','[{"g":"7593","b":0,"c":1},{"g":"3286","b":0,"c":1},{"g":"8601","b":0,"c":2},{"g":"2417","b":1,"c":1},{"g":"1829","b":0,"c":2},{"g":"7921","b":0,"c":2},{"g":"4073","b":0,"c":1}]'),
  (public.il_today()-1,'2150','[{"g":"7593","b":0,"c":1},{"g":"3286","b":0,"c":1},{"g":"8601","b":0,"c":2},{"g":"2417","b":1,"c":1},{"g":"1829","b":0,"c":2},{"g":"7921","b":0,"c":2},{"g":"4073","b":0,"c":1}]')
on conflict (day) do update set secret=excluded.secret, clues=excluded.clues;
truncate public.daily_runs;
