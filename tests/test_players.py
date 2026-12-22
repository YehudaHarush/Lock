"""Players: progress backup, profile and stats, renaming everywhere, recovery code on another device."""
import re

from common import BASE, answers, db, key, new_context, ok, saved

FRESH = "localStorage.setItem('lockpuzzle.v1',JSON.stringify({done:{},cur:1,seenHelp:1,prog:{},lvv:2}));localStorage.setItem('lockpuzzle.instx','1')"


def player(pid):
    with db() as c:
        x = c.execute("select row_to_json(p) from players p where player_id=%s", (pid,)).fetchone()
    return x[0] if x else None


def run(browser):
    ANS = answers()
    errs = []
    with db() as c:
        c.execute("truncate daily_runs, players cascade")

    # ---------- device A: a new visitor ----------
    ca = new_context(browser, viewport={'width': 390, 'height': 844})
    ca.add_init_script("if(!sessionStorage.getItem('x')){" + FRESH + ";sessionStorage.setItem('x','1')}")
    pa = ca.new_page(); pa.on('pageerror', lambda e: errs.append(str(e)))
    pa.goto(BASE); pa.wait_for_timeout(600)
    pid = saved(pa)['pid']
    ok('a visitor with no progress is not stored on the server', player(pid) is None)

    pa.click('[data-lv="1"]'); pa.wait_for_timeout(500)
    for d in ANS[1]:
        key(pa, d)
    pa.wait_for_timeout(3200)
    p = player(pid)
    ok('winning a level backs up the stars', p and p['progress']['done'].get('1') == 3, p)
    ok('backed-up player has no name yet', p and p['nickname'] is None)
    pa.click('#win [data-act=home]'); pa.wait_for_timeout(400)

    # ---------- profile and naming ----------
    pa.click('#pfBtn'); pa.wait_for_timeout(800)
    ok('profile opens', 'off' not in pa.get_attribute('#profS', 'class'))
    ok('profile asks for a nickname', 'בחרו כינוי' in pa.text_content('#pMsg'), pa.text_content('#pMsg'))
    ok('six stat tiles', pa.evaluate("document.querySelectorAll('#pStats .stat').length") == 6)

    with db() as c:
        c.execute("insert into players(player_id,nickname) values ('aaaaaaaa-1111-4000-8000-000000000001','Dani')")
    pa.click('#profS [data-act=editnick]'); pa.wait_for_timeout(300)
    pa.fill('#nickIn', 'dani'); pa.click('[data-act=savenick]'); pa.wait_for_timeout(700)
    ok('a taken name is refused (any letter case)', 'תפוס' in pa.text_content('#nickMsg') and player(pid)['nickname'] is None)
    pa.fill('#nickIn', 'נועה'); pa.click('[data-act=savenick]'); pa.wait_for_timeout(700)
    ok('name saved on the server', player(pid)['nickname'] == 'נועה')
    ok('home button shows the name', pa.text_content('#pfName') == 'נועה')

    # history under the old name, then rename everywhere
    with db() as c:
        c.execute("""insert into daily_runs(day,player_id,nickname,started_at,finished_at,wrong,max_hints,hint_pen_ms,wrong_pen_ms)
                     values (il_today()-1,%s,'נועה',now()-interval '1 day 3 min',now()-interval '1 day 1 min',0,1,30000,20000)""", (pid,))
    pa.click('#pfBtn'); pa.wait_for_timeout(700)
    pa.click('#profS [data-act=editnick]'); pa.wait_for_timeout(300)
    ok('rename box is prefilled', pa.input_value('#nickIn') == 'נועה')
    pa.fill('#nickIn', 'נועי'); pa.click('[data-act=savenick]'); pa.wait_for_timeout(800)
    with db() as c:
        old = c.execute("select nickname from daily_runs where player_id=%s", (pid,)).fetchone()[0]
        board = c.execute("select public.daily_board(%s, il_today()-1)", (pid,)).fetchone()[0]
    ok('rename updates past leaderboards', old == 'נועי' and board['rows'][0]['nickname'] == 'נועי', (old, board['rows']))
    ok('old name is free again', player(pid)['nickname'] == 'נועי')

    # ---------- stats ----------
    with db() as c:
        c.execute("delete from daily_runs where player_id=%s", (pid,))
        rows = []
        for back, solved in [(0, True), (1, True), (2, False), (3, True), (4, True), (5, True)]:
            fin = f"now()-interval '{back} day'" if solved else 'null'
            c.execute(f"""insert into daily_runs(day,player_id,nickname,started_at,finished_at,wrong,max_hints,hint_pen_ms,wrong_pen_ms)
                          values (il_today()-{back},%s,'נועי',now()-interval '{back} day 2 min',{fin},0,1,30000,20000)""", (pid,))
        # someone faster on day -3 only
        c.execute("""insert into daily_runs(day,player_id,nickname,started_at,finished_at,wrong,max_hints,hint_pen_ms,wrong_pen_ms)
                     values (il_today()-3,'aaaaaaaa-1111-4000-8000-000000000001','Dani',now()-interval '3 day 1 min',now()-interval '3 day',0,1,30000,20000)""")
    pa.click('#pfBtn'); pa.wait_for_timeout(900)
    tiles = pa.evaluate("[...document.querySelectorAll('#pStats .stat b')].map(b=>b.textContent)")
    ok('stats: solved 5 of 6, 4 wins, streak 5 (one missed day is forgiven), avg and best 2:00',
       tiles == ['5/6', '4', '5', '5', '2:00', '2:00'], tiles)

    # ---------- recovery code ----------
    pa.click('#profS [data-act=newcode]'); pa.wait_for_timeout(800)
    code = pa.text_content('#codeTxt')
    ok('recovery code shown as XXXX-XXXX', bool(re.fullmatch(r'[A-Z2-9]{4}-[A-Z2-9]{4}', code or '')), code)
    ok('server keeps only a hash of the code', player(pid)['recovery_hash'] is not None and code.replace('-', '') not in str(player(pid)))
    pa.click('#pClose'); pa.wait_for_timeout(300)

    # ---------- device B restores with the code ----------
    cb = new_context(browser, viewport={'width': 390, 'height': 844})
    cb.add_init_script("if(!sessionStorage.getItem('x')){localStorage.setItem('lockpuzzle.v1',JSON.stringify({done:{3:1},cur:1,seenHelp:1,prog:{},lvv:2}));localStorage.setItem('lockpuzzle.instx','1');sessionStorage.setItem('x','1')}")
    pb = cb.new_page(); pb.on('pageerror', lambda e: errs.append(str(e)))
    pb.goto(BASE); pb.wait_for_timeout(600)
    pb.click('#pfBtn'); pb.wait_for_timeout(500)
    pb.click('#profS [data-act=restore]'); pb.wait_for_timeout(300)
    pb.fill('#restIn', 'ZZZZ-ZZZZ'); pb.click('#restGo'); pb.wait_for_timeout(1200)
    ok('wrong code is refused', 'לא נכון' in pb.text_content('#toast') and saved(pb)['pid'] != pid)
    pb.fill('#restIn', code.lower().replace('-', '')); pb.click('#restGo'); pb.wait_for_timeout(2500)
    s = saved(pb)
    ok('restore takes over the identity and name', s['pid'] == pid and s['nick'] == 'נועי', (s.get('pid'), s.get('nick')))
    ok("restore keeps this device's stars and adds the saved ones", s['done'] == {'1': 3, '3': 1}, s['done'])
    ok("this device's stars are backed up too", player(pid)['progress']['done'] == {'1': 3, '3': 1}, player(pid)['progress'])

    # ---------- device A picks up B's stars ----------
    pa.reload(); pa.wait_for_timeout(1500)
    ok('the other device gets the new stars', saved(pa)['done'] == {'1': 3, '3': 1}, saved(pa)['done'])

    # ---------- new code makes the old one stop working ----------
    pa.click('#pfBtn'); pa.wait_for_timeout(700)
    pa.click('#profS [data-act=newcode]'); pa.wait_for_timeout(800)
    new_code = pa.text_content('#codeTxt')
    cc = new_context(browser, viewport={'width': 390, 'height': 844})
    cc.add_init_script(FRESH)
    pc = cc.new_page(); pc.goto(BASE); pc.wait_for_timeout(500)
    pc.click('#pfBtn'); pc.wait_for_timeout(400); pc.click('#profS [data-act=restore]'); pc.wait_for_timeout(300)
    pc.fill('#restIn', code); pc.click('#restGo'); pc.wait_for_timeout(1200)
    ok('old code stops working after a new one', new_code != code and saved(pc)['pid'] != pid)
    # a paste can bring a space or an invisible direction mark along: the last character must survive
    pc.fill('#restIn', ''); pc.focus('#restIn')
    pc.keyboard.insert_text(' \u200e' + new_code + ' ')
    ok('pasted code with extras keeps all 8 characters', pc.input_value('#restIn') == new_code, pc.input_value('#restIn'))
    pc.click('#restGo'); pc.wait_for_timeout(1500)
    ok('and restores the player', saved(pc)['pid'] == pid)
    pa.click('#pClose'); pa.wait_for_timeout(300)

    # ---------- renamed on one device, the other learns it ----------
    with db() as c:
        c.execute("update players set nickname='נועה' where player_id=%s", (pid,))
    pb.reload(); pb.wait_for_timeout(500)
    pb.click('.dc'); pb.wait_for_timeout(500)
    if 'off' not in pb.get_attribute('#readyS', 'class'):
        pb.click('[data-act=godaily]')
    pb.wait_for_timeout(1500)
    ok('daily start brings the current name from the server', saved(pb)['nick'] == 'נועה', saved(pb).get('nick'))
    pb.reload(); pb.wait_for_timeout(300)

    # ---------- progress reset also clears the backup ----------
    cb.close()
    pa.click('#resetBtn'); pa.wait_for_timeout(300); pa.fill('#resetIn', 'איפוס'); pa.click('#resetGo'); pa.wait_for_timeout(1500)
    ok('reset clears the server copy', player(pid)['progress']['done'] == {}, player(pid)['progress'])
    pa.reload(); pa.wait_for_timeout(1500)
    ok('stars do not come back after reset', saved(pa)['done'] == {}, saved(pa)['done'])
    ok('reset keeps the name and code', bool(saved(pa).get('nick')) and bool(saved(pa).get('code')), (saved(pa).get('nick'), saved(pa).get('code')))

    # ---------- deleted on the server, still on the device ----------
    with db() as c:
        c.execute("delete from players where player_id=%s", (pid,))
    pa.reload(); pa.wait_for_timeout(1500)
    p = player(pid)
    ok('device backs itself up again after a server delete', p is not None and p['progress']['done'] == {}, p)
    pa.click('#pfBtn'); pa.wait_for_timeout(1200)
    ok('opening the profile restores the name on the server', player(pid)['nickname'] == saved(pa).get('nick'), (player(pid)['nickname'], saved(pa).get('nick')))
    pa.click('#pClose'); pa.wait_for_timeout(300)

    # ---------- deleting a player removes their runs (foreign key, on delete cascade) ----------
    with db() as c:
        before = c.execute("select count(*) from daily_runs where player_id='aaaaaaaa-1111-4000-8000-000000000001'").fetchone()[0]
        c.execute("delete from players where player_id='aaaaaaaa-1111-4000-8000-000000000001'")
        after = c.execute("select count(*) from daily_runs where player_id='aaaaaaaa-1111-4000-8000-000000000001'").fetchone()[0]
        board = c.execute("select public.daily_board(null, il_today()-3)").fetchone()[0]
    ok('deleting a player deletes their runs', before == 1 and after == 0, (before, after))
    ok('and they leave the leaderboard', all(r['nickname'] != 'Dani' for r in board['rows']), board['rows'])
    with db() as c:
        try:
            c.execute("insert into daily_runs(day,player_id,nickname) values (il_today(),'12345678-0000-4000-8000-000000000000','x1')")
            ok('a run needs an existing player', False)
        except Exception as e:
            ok('a run needs an existing player', 'foreign key' in str(e))

    # ---------- privacy ----------
    with db() as c:
        c.execute('set role anon')
        try:
            c.execute('select * from players'); ok('public key blocked: read players', False)
        except Exception as e:
            ok('public key blocked: read players', 'permission denied' in str(e))

    ok('no script errors (players)', not errs, errs)
    ca.close(); cc.close()
    with db() as c:
        c.execute("truncate daily_runs, players cascade")
