"""The moon/sun button, the quieter home screen (install card rules) and bug reports."""
import json
from common import BASE, ok, new_context, saved, db, API

IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'


def page(browser, state=None, **kw):
    c = new_context(browser, viewport={'width': 390, 'height': 844}, **kw)
    if state is not None:
        c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE); pg.wait_for_timeout(600)
    return c, pg, errs


def bg(pg):
    return pg.evaluate("getComputedStyle(document.body).backgroundColor")


def run(browser):
    API.offline = False; API.delay = 0
    played = {'done': {'1': 3, '2': 3, '3': 2}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 2}

    # theme: taken from the phone once, then only the button changes it
    c, pg, errs = page(browser, color_scheme='dark')
    ok('first visit follows the phone (dark)', pg.evaluate("document.documentElement.dataset.theme") == 'dark' and saved(pg).get('theme') == 'dark')
    ok('in dark the button offers the sun', pg.get_attribute('#themeBtn', 'aria-label') == 'מעבר למצב בהיר')
    dark_bg = bg(pg)
    pg.click('#themeBtn'); pg.wait_for_timeout(300)
    ok('tap switches to light', pg.evaluate("document.documentElement.dataset.theme") == 'light' and bg(pg) != dark_bg
       and pg.get_attribute('#themeBtn', 'aria-label') == 'מעבר למצב כהה')
    pg.reload(); pg.wait_for_timeout(500)
    ok('the choice survives a reload even though the phone is dark', pg.evaluate("document.documentElement.dataset.theme") == 'light')
    pg.click('#themeBtn'); pg.wait_for_timeout(200)
    ok('tap again goes back to dark', saved(pg).get('theme') == 'dark' and bg(pg) == dark_bg)
    ok('no script errors (theme)', not errs, errs)
    c.close()

    # install card: phones only, after the first solved level
    c, pg, _ = page(browser, played)
    ok('no install card on a computer', pg.evaluate("document.getElementById('instCard').hidden"))
    c.close()
    c, pg, _ = page(browser, dict(played, done={}), user_agent=IPHONE)
    ok('no install card before the first level is solved', pg.evaluate("document.getElementById('instCard').hidden"))
    c.close()
    c, pg, _ = page(browser, dict(played, done={'1': 3}), user_agent=IPHONE)
    ok('install card on a phone after the first level', not pg.evaluate("document.getElementById('instCard').hidden"))
    pg.click('[data-act=instx]'); pg.reload(); pg.wait_for_timeout(400)
    ok('install card stays dismissed', pg.evaluate("document.getElementById('instCard').hidden"))
    pg.click('#pfBtn'); pg.wait_for_timeout(500)
    ok('profile still offers installing', pg.is_visible('#pInst'))
    pg.click('#pInst'); pg.wait_for_timeout(500)
    ok('install steps open from the profile', 'off' not in pg.get_attribute('#instS', 'class') and 'off' in pg.get_attribute('#profS', 'class'))
    c.close()

    # home cards line up at full width on a wide screen
    c = new_context(browser, viewport={'width': 1200, 'height': 900})
    pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(500)
    w = pg.evaluate("[document.querySelector('.daily').getBoundingClientRect().width,document.querySelector('#levels').getBoundingClientRect().width]")
    ok('daily card and levels share one width', abs(w[0] - w[1]) < 1, w)
    c.close()

    # bug reports
    with db() as d:
        d.execute('delete from feedback')
    c, pg, errs = page(browser, dict(played, nick='בודק', pid='aaaaaaaa-1111-4111-8111-000000000001'))
    pg.click('#pfBtn'); pg.wait_for_timeout(500)
    pg.click('#profS [data-act=bug]'); pg.wait_for_timeout(500)
    ok('bug sheet opens from the profile', 'off' not in pg.get_attribute('#bugS', 'class') and 'off' in pg.get_attribute('#profS', 'class'))
    pg.fill('#bugIn', 'א'); pg.click('#bugGo'); pg.wait_for_timeout(300)
    ok('a too-short report is not sent', 'מילים' in pg.text_content('#toast'))
    pg.fill('#bugIn', 'הרמז לא עבד בשלב 3'); pg.click('#bugGo'); pg.wait_for_timeout(700)
    ok('report sent and sheet closed', 'נשלח' in pg.text_content('#toast') and 'off' in pg.get_attribute('#bugS', 'class') and pg.input_value('#bugIn') == '')
    with db() as d:
        row = d.execute("select message, nickname, context from feedback order by id desc limit 1").fetchone()
    ok('report saved with context', row and row[0] == 'הרמז לא עבד בשלב 3' and row[2].get('v') and row[2].get('screen') == '390x844@1' and row[2].get('theme') in ('light', 'dark'), row)
    # from the help sheet inside a level: the level goes with it, and digits typed do not play
    pg.click('[data-lv="3"]'); pg.wait_for_timeout(600)
    pg.click('#game [data-act=help]'); pg.wait_for_timeout(400)
    pg.click('#helpS [data-act=bug]'); pg.wait_for_timeout(500)
    pg.type('#bugIn', 'קוד 123 לא עובד'); pg.wait_for_timeout(200)
    ok('typing digits in the box does not enter them in the code', pg.evaluate("[...document.querySelectorAll('#slots .s')].map(s=>s.textContent).join('')") == '')
    pg.click('#bugGo'); pg.wait_for_timeout(700)
    with db() as d:
        row = d.execute("select context->>'lv', context->>'view' from feedback order by id desc limit 1").fetchone()
    ok('report from a level says which level', row == ('3', 'game'), row)
    for i in range(3):
        pg.click('#game [data-act=help]'); pg.wait_for_timeout(300); pg.click('#helpS [data-act=bug]'); pg.wait_for_timeout(400)
        pg.fill('#bugIn', f'דיווח מספר {i + 3}'); pg.click('#bugGo'); pg.wait_for_timeout(500)
    pg.click('#game [data-act=help]'); pg.wait_for_timeout(300); pg.click('#helpS [data-act=bug]'); pg.wait_for_timeout(400)
    pg.fill('#bugIn', 'עוד אחד'); pg.click('#bugGo'); pg.wait_for_timeout(600)
    ok('a sixth report in a day is refused', 'הרבה דיווחים' in pg.text_content('#toast'))
    with db() as d:
        n = d.execute("select count(*) from feedback").fetchone()[0]
        d.execute("set role anon")
        try:
            d.execute("select * from feedback"); readable = True
        except Exception:
            readable = False
    ok('five reports stored, and the table cannot be read through the API', n == 5 and not readable, (n, readable))
    ok('no script errors (bug reports)', not errs, errs)
    c.close()
    run_more(browser)
    run_stars(browser)


def run_more(browser):
    """Small screens, back button, Escape and the early nickname check."""
    API.offline = False; API.delay = 0
    played = {'done': {'1': 3, '2': 3, '3': 2}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 2, 'code': 'ABCD-EFGH', 'reg': 1, 'nick': 'בודק', 'pid': 'aaaaaaaa-1111-4111-8111-000000000002'}
    for (w, h) in [(320, 568), (844, 390)]:
        c = new_context(browser, viewport={'width': w, 'height': h})
        c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(played))});sessionStorage.setItem('u','1')}}")
        pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(600)
        cut = []
        pg.click('#pfBtn'); pg.wait_for_timeout(700)
        cut.append(pg.evaluate("document.querySelector('#profS .sc').getBoundingClientRect().top"))
        pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
        esc = 'off' in pg.get_attribute('#profS', 'class')
        pg.click('[data-lv="2"]'); pg.wait_for_timeout(600)
        pg.click('#game [data-act=help]'); pg.wait_for_timeout(700)
        top = pg.evaluate("document.querySelector('#helpS .sc').getBoundingClientRect().top")
        sc = pg.evaluate("(()=>{const s=document.querySelector('#helpS .sc');s.scrollTop=9999;return s.scrollTop})()")
        cut.append(top)
        ok(f'sheets fit and scroll at {w}x{h}', min(cut) >= 0 and (sc > 0 or w > 400), (cut, sc))
        ok(f'Escape closes a sheet ({w}x{h})', esc)
        c.close()
    # back from a level returns home and the in-app home button leaves no extra step
    c = new_context(browser, viewport={'width': 390, 'height': 844})
    c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(played))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(600)
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(500); pg.click('#keys [data-d="1"]'); pg.wait_for_timeout(200)
    pg.go_back(); pg.wait_for_timeout(600)
    ok('back from a level returns home and keeps the entry', pg.is_visible('#contBtn') and BASE in pg.url
       and json.loads(pg.evaluate("localStorage.getItem('lockpuzzle.v1')"))['prog'].get('2', {}).get('entry', [None])[0] == 1)
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(500); pg.click('[data-act=home]'); pg.wait_for_timeout(600)
    ok('home button leaves no extra history step', pg.evaluate("history.state") is None and pg.is_visible('#contBtn'))
    c.close()
    run_back(browser, played)
    # a taken name is caught on the name sheet
    with db() as d:
        d.execute("insert into players(player_id,nickname) values ('aaaaaaaa-1111-4111-8111-0000000000f1','תפוס') on conflict do nothing")
    fresh = {'done': {'1': 3}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 2, 'pid': 'aaaaaaaa-1111-4111-8111-0000000000f2'}
    c = new_context(browser, viewport={'width': 390, 'height': 844})
    c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(fresh))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(600)
    pg.click('.dc'); pg.wait_for_timeout(700); pg.fill('#nickIn', ' תָפוס'.replace('ָ', '')); pg.click('#nickS .pri'); pg.wait_for_timeout(800)
    ok('taken name is caught when chosen', 'off' not in pg.get_attribute('#nickS', 'class') and 'תפוס' in pg.text_content('#nickMsg') and 'off' in pg.get_attribute('#readyS', 'class'))
    pg.fill('#nickIn', 'פנוי לגמרי'); pg.click('#nickS .pri'); pg.wait_for_timeout(900)
    ok('a free name goes on to the daily', 'off' in pg.get_attribute('#nickS', 'class'))
    c.close()


def run_back(browser, played):
    """Android's back button closes what is on top, one step at a time, and never leaves the game early."""
    c = new_context(browser, viewport={'width': 390, 'height': 844})
    c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(played))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE); pg.wait_for_timeout(600)

    def back():
        pg.evaluate("history.back()"); pg.wait_for_timeout(500)

    def is_open(i):
        return 'off' not in pg.get_attribute('#' + i, 'class')

    def depth():
        return pg.evaluate("(history.state||{}).d||0")

    for act, sheet in [('shop', 'shopS'), ('profile', 'profS'), ('help', 'helpS'), ('board', 'boardS')]:
        pg.click(f'#home [data-act={act}] >> nth=0'); pg.wait_for_timeout(700)
        opened = is_open(sheet) and depth() == 1
        back()
        ok(f'back closes {sheet} and stays in the game', opened and not is_open(sheet) and pg.is_visible('#home') and depth() == 0, (opened, depth()))
    pg.click('#home [data-act=shop] >> nth=0'); pg.wait_for_timeout(500)
    pg.click('#shopS .pri'); pg.wait_for_timeout(500)
    ok('closing with the button leaves no extra history step', depth() == 0 and not is_open('shopS'), depth())
    # a sheet over a sheet
    pg.click('#pfBtn'); pg.wait_for_timeout(600); pg.click('#profS [data-act=restore]'); pg.wait_for_timeout(600)
    two = depth(); back()
    ok('back closes only the top sheet', two == 2 and not is_open('restS') and is_open('profS') and depth() == 1, (two, depth()))
    # one sheet replaced by another
    pg.click('#profS [data-act=bug]'); pg.wait_for_timeout(600)
    ok('swapping sheets keeps one step', is_open('bugS') and depth() == 1, depth())
    back()
    ok('back closes the second sheet', not is_open('bugS') and depth() == 0, depth())
    # inside a level
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(600); pg.click('#game [data-act=help]'); pg.wait_for_timeout(500)
    back()
    ok('back closes help and stays in the level', not is_open('helpS') and pg.is_visible('#keys') and depth() == 1, depth())
    back()
    ok('the next back returns home', pg.is_visible('#home') and depth() == 0, depth())
    # the win sheet
    from common import answers, key
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(600)
    for d in answers()[2]: key(pg, d)
    pg.wait_for_timeout(1800)
    won = is_open('win'); back(); pg.wait_for_timeout(300)
    ok('back from the win sheet returns home', won and not is_open('win') and pg.is_visible('#home') and depth() == 0, (won, depth()))
    # the tutorial
    pg.click('#home [data-act=help] >> nth=0'); pg.wait_for_timeout(500); pg.click('#helpS [data-act=tutorial]'); pg.wait_for_timeout(900)
    tut = pg.is_visible('#cb'); back()
    ok('back leaves the tutorial for the home screen', tut and not pg.is_visible('#cb') and pg.is_visible('#home') and depth() == 0, (tut, depth()))
    # a reload with a sheet open starts clean
    pg.click('#home [data-act=shop] >> nth=0'); pg.wait_for_timeout(500); pg.reload(); pg.wait_for_timeout(900)
    ok('reload with a sheet open leaves no extra step', depth() == 0 and pg.is_visible('#home'), depth())
    ok('no script errors (back button)', not errs, errs)
    c.close()


def run_stars(browser):
    """The help sheet explains stars, and the game gives them the way it says."""
    from common import answers, key
    ANS = answers()
    st = {'done': {str(i): 1 for i in range(1, 6)}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 2, 'pid': 'aaaaaaaa-1111-4111-8111-0000000000a5'}
    c = new_context(browser, viewport={'width': 390, 'height': 844})
    c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(st))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(600)
    pg.click('[data-act=help] >> nth=0'); pg.wait_for_timeout(600)
    txt = pg.text_content('#helpS')
    ok('help explains stars', '3 כוכבים' in txt and 'כל 2 טעויות' in txt and 'לפחות אחד' in txt)
    pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    pg.click('[data-act=board] >> nth=0'); pg.wait_for_timeout(900)
    ok('board has no share button before solving today', pg.evaluate("getComputedStyle(document.getElementById('bShare')).display==='none'"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    # level: (wrong guesses, hint) -> stars the help promises
    for lv, wrong, hint, want in [(2, 1, False, 3), (3, 2, False, 2), (4, 3, True, 1), (5, 4, False, 1)]:
        pg.click(f'[data-lv="{lv}"]'); pg.wait_for_timeout(600)
        bad = [g for g in ('123', '456', '789', '012', '345', '678') if g != ANS[lv]][:wrong]
        for g in bad:
            for d in g: key(pg, d)
            pg.wait_for_timeout(900)
        if hint: pg.click('#hintBtn'); pg.wait_for_timeout(300)
        for d in ANS[lv]: key(pg, d)
        pg.wait_for_timeout(1800)
        got = saved(pg)['done'].get(str(lv))
        ok(f'{wrong} wrong{" + hint" if hint else ""} gives {want} star(s)', got == want, got)
        if lv == 2: ok('level win has no share button', pg.evaluate("getComputedStyle(document.getElementById('shareBtn')).display==='none'"))
        pg.click('#win [data-act=home]'); pg.wait_for_timeout(600)
    c.close()
