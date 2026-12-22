"""Coins: what each activity pays, streaks, leaderboard prizes, and that nothing pays twice."""
import json

from common import API, BASE, answers, db, key, new_context, ok, saved

P = 'dddddddd-1111-4000-8000-0000000000'


def page(browser, state, query=''):
    ctx = new_context(browser, viewport={'width': 390, 'height': 844})
    state = dict({'done': {}, 'cur': 1, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 3, 'vopen': [0], 'theme': 'light'}, **state)
    ctx.add_init_script(f"localStorage.setItem('lockpuzzle.instx','1');if(!sessionStorage.getItem('v')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('v','1')}}")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE + query)
    pg.wait_for_timeout(900)
    return ctx, pg, errs


def wallet(c, pid, rnd='[]'):
    return c.execute('select wallet(%s, %s::jsonb)', (pid, rnd)).fetchone()[0]


def run_on(c, pid, back, secs, late=False):
    """A solved run `back` days ago that took `secs` seconds (late: started that evening, finished after midnight)."""
    at = f"((il_today()-{back})::timestamp + interval '{'23:59:50' if late else '12:00'}') at time zone 'Asia/Jerusalem'"
    c.execute(f"insert into daily_runs(day,player_id,nickname,started_at) values (il_today()-{back},%s,'xx',{at})", (pid,))
    c.execute(f"update daily_runs set finished_at=started_at+interval '{secs} s' where player_id=%s and day=il_today()-{back}", (pid,))


def run(browser):
    API.offline = False; API.delay = 0
    errs_all = []
    ANS = answers()
    with db() as c:
        c.execute('truncate daily_runs, players cascade')
        c.execute('update daily_settings set coins_from = il_today() - 60')
        ids = [f'{P}{i:02d}' for i in range(12)]
        for i, p in enumerate(ids):
            c.execute('insert into players(player_id,nickname) values (%s,%s)', (p, f'p{i}'))

        # leaderboard prizes: 6 solved yesterday; the fastest one finished after midnight and doesn't compete
        for i in range(5):
            run_on(c, ids[i], 1, 100 + i)
        run_on(c, ids[5], 1, 20, late=True)
        won = [wallet(c, ids[i])['prizes'] for i in range(6)]
        ok('places 1-3 get 50, 30, 20 and nobody else does', [[(x['rank'], x['amount']) for x in w] for w in won] == [[(1, 50)], [(2, 30)], [(3, 20)], [], [], []], won)
        ok('a prize is paid once', wallet(c, ids[0])['prizes'] == [] and wallet(c, ids[0])['coins'] == 150, wallet(c, ids[0]))
        for i in range(4):
            run_on(c, ids[i], 0, 1)
            run_on(c, ids[i], 9, 100 + i)
        ok("today's places pay nothing yet, and a day with 4 solvers has no prizes", wallet(c, ids[0])['prizes'] == [])
        c.execute('update daily_settings set coins_from = il_today()')
        for i in range(5):
            run_on(c, ids[i], 2, 100 + i)
        ok('days before coins started have no prizes', wallet(c, ids[0])['prizes'] == [])

        # daily pay and streaks, oldest day first
        def pays(pid, days):
            for b in days:
                run_on(c, pid, b, 60)
            return [r[0] for r in c.execute("select amount from coin_log where player_id=%s and kind='daily' order by ref", (pid,)).fetchall()]
        x = pays(ids[6], range(7, -1, -1))
        ok('daily pays 100, then 10 more each day in a row, up to 150', x == [100, 110, 120, 130, 140, 150, 150, 150], x)
        x = pays(ids[7], [5, 4, 2, 1])
        ok('one missed day keeps the streak', x == [100, 110, 120, 130], x)
        ok('next daily is known in advance', wallet(c, ids[7])['next'] == 140, wallet(c, ids[7]))
        x = pays(ids[8], [6, 4, 2])
        ok('a second missed day in the same week breaks it', x == [100, 110, 100], x)
        x = pays(ids[9], [10, 8, 7, 6, 5, 4, 3, 1])
        ok('forgiven again a week later', x == [100, 110, 120, 130, 140, 150, 150, 150], x)
        x = pays(ids[10], [5, 2])
        ok('two missed days in a row break it', x == [100, 100], x)

        # random challenges
        p = ids[11]
        w = wallet(c, p, json.dumps([{'s': i, 'st': 3} for i in range(1, 8)]))
        ok('3 random challenges at 30, then 10 each', w['coins'] == 3 * 30 + 4 * 10 and w['random'] == 7, w)
        ok('the same challenge is not paid twice', wallet(c, p, '[{"s":3,"st":3}]')['coins'] == 130)
        ok('bad input pays nothing', wallet(c, p, '[{"s":"x","st":3},{"s":99,"st":9},{}]')['coins'] == 130)

        # buying
        c.execute("insert into coin_log(player_id,kind,ref,amount) values (%s,'level','1',205)", (p,))
        c.execute('set role anon')
        a = c.execute("select skin_buy(%s,'neon')", (p,)).fetchone()[0]
        b = c.execute("select skin_buy(%s,'neon')", (p,)).fetchone()[0]
        ok('buying takes the price once', a['coins'] == b['coins'] == 35 and b['own'] == ['neon'], (a, b))
        try:
            c.execute("select skin_buy(%s,'royal')", (p,)); ok('not enough coins is refused', False)
        except Exception as e:
            ok('not enough coins is refused', 'not enough' in str(e))
        for q in ['select * from coin_log', "insert into coin_log values ('" + p + "','rank','x',9999)", "select wallet_state('" + p + "')", 'update skins set price=1']:
            try:
                c.execute(q); ok(f'public key blocked: {q[:28]}', False)
            except Exception as e:
                ok(f'public key blocked: {q[:28]}', 'permission denied' in str(e))
        c.execute('reset role')

    # a new visitor sees no shop until there are coins to talk about
    ctx, pg, errs = page(browser, {'seenHelp': 0, 'tut': 0})
    ok('first visit: no coins or shop on the home screen', not pg.is_visible('#coinBtn') and not pg.is_visible('#skinCard'))
    errs_all += errs; ctx.close()

    # in the game: a level pays for its stars, and improving it pays the difference
    ctx, pg, errs = page(browser, {'done': {'1': 1}})
    ok('coins show under the stars', pg.text_content('#totCoins') == '10', pg.text_content('#totCoins'))
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    for d in ANS[1]:
        key(pg, d)
    pg.wait_for_timeout(1500)
    ok('better result: only the new stars pay', '+20 מטבעות' in pg.text_content('#winCoins'), pg.text_content('#winCoins'))
    ok('only one progress bar on the win sheet', pg.evaluate("document.querySelectorAll('#win .wv:not([hidden]) .bar,#win .wc:not([hidden]) .bar').length") == 1)
    ok('win sheet shows the way to the next theme', 'עוד 270 לערכה ״ניאון״' in pg.text_content('#winCoins'), pg.text_content('#winCoins'))
    pg.wait_for_timeout(1500)
    ok('the server agrees', saved(pg)['w']['coins'] == 30, saved(pg)['w'])
    pg.click('#win [data-act=home]'); pg.wait_for_timeout(400); pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    for d in ANS[1]:
        key(pg, d)
    pg.wait_for_timeout(1500)
    ok('a replay with no new stars shows no coins', not pg.is_visible('#winCoins') and not pg.is_visible('#winVault .cn'))
    pg.click('#win [data-act=home]'); pg.wait_for_timeout(400)

    # random challenge solved offline is paid when the connection returns
    API.offline = True
    pg.click('[data-act=random]'); pg.wait_for_timeout(600)
    ok('random challenge matches the open tier', pg.text_content('#gTierN') == 'קל' and pg.evaluate("document.querySelectorAll('#slots .s').length") == 3)
    # leaving it (home, back button, reload) and coming back continues the same puzzle
    clues = pg.text_content('#clues')
    pg.click('#clues .t >> nth=0'); first = pg.get_attribute('#clues .t >> nth=0', 'data-d')
    key(pg, first); pg.wait_for_timeout(200)
    same = lambda: (pg.text_content('#clues') == clues and pg.text_content('#slots .s >> nth=0') == first
                    and 'm1' in pg.get_attribute(f'#clues .t[data-d="{first}"] >> nth=0', 'class'))
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400)
    ok('home says the random challenge continues', pg.text_content('#rndPay').startswith('להמשיך · קל'), pg.text_content('#rndPay'))
    pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('random challenge continues after going home', same())
    pg.go_back(); pg.wait_for_timeout(400); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('random challenge continues after the back button', same())
    pg.reload(); pg.wait_for_timeout(900); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('random challenge continues after a reload', same())
    pg.click('[data-act=clear]')
    code = pg.evaluate("""()=>{const cl=[...document.querySelectorAll('#clues .clue')].map(c=>({g:[...c.querySelectorAll('.t')].map(t=>+t.textContent),b:c.querySelectorAll('.dots .b').length,t:c.querySelector('.ct').textContent}));
      const lines=cl.map(c=>c.t);
      const num=t=>{const N={'אחד':1,'שניים':2,'שני':2,'שלושה':3,'ארבעה':4,'מספר אחד':1};let b=0,c=0;
        if(t==='אין מספרים נכונים')return[0,0];
        const m=t.match(/^(אחד|שניים|שלושה|ארבעה) נכו.+?ובמקום, ו(אחד|שניים|שלושה|ארבעה)/);if(m)return[N[m[1]],N[m[2]]];
        const k=t.startsWith('מספר אחד')?1:N[t.split(' ')[0]];return t.includes('אך לא')?[0,k]:[k,0]};
      const C=cl.map((c,i)=>({g:c.g,f:num(lines[i])}));
      const L=C[0].g.length;for(let n=0;n<10**L;n++){const p=String(n).padStart(L,'0').split('').map(Number);if(new Set(p).size<L)continue;
        if(C.every(k=>{let b=0,c=0;k.g.forEach((d,i)=>{if(p[i]===d)b++;else if(p.includes(d))c++});return b===k.f[0]&&c===k.f[1]}))return p.join('')}}""")
    for d in code:
        key(pg, d)
    pg.wait_for_timeout(2600)
    ok('random challenge pays 30, offline too', '+30 מטבעות' in pg.text_content('#winCoins') and saved(pg)['w']['coins'] == 30 and len(saved(pg)['rq']) == 1, pg.text_content('#winCoins'))
    API.offline = False
    pg.click('#win [data-act=home]'); pg.wait_for_timeout(300)
    ok('balance already counts it', pg.text_content('#totCoins') == '60', pg.text_content('#totCoins'))
    pg.reload(); pg.wait_for_timeout(1500)
    ok('paid on the server once back online', saved(pg)['w']['coins'] == 60 and saved(pg)['rq'] == [] and pg.text_content('#totCoins') == '60', saved(pg)['w'])

    # once solved it is gone: the next one is a new puzzle, and a used hint stays used
    ok('a solved random challenge is not kept', '0' not in saved(pg)['prog'] and not pg.text_content('#rndPay').startswith('להמשיך'), saved(pg)['prog'])
    pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('after a win comes a new puzzle', pg.text_content('#clues') != clues)
    pg.click('#hintBtn'); pg.wait_for_timeout(200); burned = saved(pg)['prog']['0']['burned']
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('leaving does not give the hint back', len(burned) == 1 and pg.text_content('#hintN') == '0' and saved(pg)['prog']['0']['burned'] == burned)
    # a player who is stuck can swap it for another one; one tap alone changes nothing
    clues = pg.text_content('#clues'); coins = saved(pg)['w']['coins']; pg.click('#otherBtn'); pg.wait_for_timeout(200)
    ok('swapping asks first', 'arm' in (pg.get_attribute('#otherBtn', 'class') or '') and 'הקישו שוב' in pg.text_content('#toast') and pg.text_content('#clues') == clues)
    pg.wait_for_timeout(3100)
    ok('and calms down if not confirmed', 'arm' not in pg.get_attribute('#otherBtn', 'class') and pg.text_content('#clues') == clues)
    pg.click('#otherBtn'); pg.click('#otherBtn'); pg.wait_for_timeout(500)
    ok('second tap brings another puzzle with a fresh hint', pg.text_content('#clues') != clues and pg.text_content('#hintN') == '1' and 'arm' not in pg.get_attribute('#otherBtn', 'class'))
    ok('swapping pays nothing', saved(pg)['w']['coins'] == coins and saved(pg)['rq'] == [])
    clues = pg.text_content('#clues'); pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('the swapped-in puzzle is the one that waits', pg.text_content('#clues') == clues)
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400); pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    ok('levels have no swap button', not pg.is_visible('#otherBtn'))
    # the button sits by the code, in full view on every phone, for 3 and 4 digits
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400)
    for tier in (0, 3):
        pg.evaluate("t=>{const s=JSON.parse(localStorage.getItem('lockpuzzle.v1'));delete s.prog[0];s.vopen=[0,1,2,3].slice(0,t+1);localStorage.setItem('lockpuzzle.v1',JSON.stringify(s))}", tier)
        pg.reload(); pg.wait_for_timeout(700); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
        for w, h in ((320, 568), (375, 667), (390, 660), (430, 932)):
            pg.set_viewport_size({'width': w, 'height': h}); pg.wait_for_timeout(150)
            fit = pg.evaluate("""()=>{const R=q=>document.querySelector(q).getBoundingClientRect(),b=R('#otherBtn'),s=R('#slots'),k=R('#keys'),d=R('.dock');
              return b.width>0&&b.right<=innerWidth&&b.left>=s.right&&b.top>=d.top&&b.bottom<=k.top&&k.bottom<=innerHeight}""")
            ok(f'swap button in full view: tier {tier}, {w}x{h}', fit)
    pg.set_viewport_size({'width': 390, 'height': 844})
    # a saved puzzle whose seed no longer builds the same code is dropped
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(300)
    pg.evaluate("const s=JSON.parse(localStorage.getItem('lockpuzzle.v1'));s.prog[0].code='x';localStorage.setItem('lockpuzzle.v1',JSON.stringify(s))")
    pg.reload(); pg.wait_for_timeout(900); pg.click('[data-act=random]'); pg.wait_for_timeout(500)
    ok('a saved puzzle that changed is replaced', pg.text_content('#hintN') == '1' and saved(pg)['prog']['0']['code'] != 'x')
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(500)
    pg.set_viewport_size({'width': 320, 'height': 640}); pg.wait_for_timeout(200); pg.locator('[data-act=random]').screenshot(path='/tmp/rnd.png')
    errs_all += errs; ctx.close()

    # the daily puzzle and yesterday's prize
    me = ids[1]
    with db() as c:
        c.execute('delete from daily_runs where day in (il_today(), il_today()-1)')
        c.execute("delete from coin_log where kind in ('rank','daily')")
        c.execute('update daily_settings set coins_from = il_today() - 1')
        for i in range(5):
            run_on(c, ids[i], 1, 100 + i)
        secret = c.execute('select secret from daily_puzzles where day=il_today()').fetchone()[0]
    ctx, pg, errs = page(browser, {'pid': me, 'nick': 'p1', 'reg': 1})
    pg.wait_for_timeout(1200)
    ok("yesterday's prize greets the player", 'off' not in pg.get_attribute('#prizeS', 'class') and 'אתמול סיימת במקום 2 וקיבלת 30 מטבעות' in pg.text_content('#prD'), pg.text_content('#prD'))
    pg.click('#prizeS .pri'); pg.wait_for_timeout(400)
    pay = saved(pg)['w']['next']
    ok('daily card tells what today pays', f'{pay} מטבעות' in pg.text_content('#dSub') and pay == 120, pg.text_content('#dSub'))
    pg.click('.dc'); pg.wait_for_timeout(500)
    ok('ready screen shows the pay', pg.text_content('#rPay') == f'פרס: {pay} מטבעות')
    ok('a newcomer is warned that the daily is hard', pg.is_visible('#rWarn'))
    pg.click('[data-act=godaily]'); pg.wait_for_timeout(1200)
    for d in secret:
        key(pg, d)
    pg.wait_for_timeout(2200)
    ok('daily win shows the coins and the streak', f'+{pay} מטבעות · רצף 3 ימים' in pg.text_content('#winCoins'), pg.text_content('#winCoins'))
    pg.click('#nextBtn'); pg.wait_for_timeout(900)
    ok('board opens from the daily win', 'off' not in pg.get_attribute('#boardS', 'class'))
    pg.click('#boardS .pri'); pg.wait_for_timeout(600)
    ok('closing it lands on the home screen', 'off' not in pg.get_attribute('#home', 'class').split() and 'off' in pg.get_attribute('#win', 'class').split() and pg.text_content('#dailyGo') == 'הטבלה')
    pg.reload(); pg.wait_for_timeout(1800)
    ok('the prize shows once', 'off' in pg.get_attribute('#prizeS', 'class'))
    errs_all += errs; ctx.close()

    ok('no script errors (coins)', not errs_all, errs_all)
    with db() as c:
        c.execute('truncate daily_runs, players cascade')
