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

    # install card: phones only, after 3 solved levels
    c, pg, _ = page(browser, played)
    ok('no install card on a computer', pg.evaluate("document.getElementById('instCard').hidden"))
    c.close()
    c, pg, _ = page(browser, dict(played, done={'1': 3}), user_agent=IPHONE)
    ok('no install card before 3 levels', pg.evaluate("document.getElementById('instCard').hidden"))
    c.close()
    c, pg, _ = page(browser, played, user_agent=IPHONE)
    ok('install card on a phone after 3 levels', not pg.evaluate("document.getElementById('instCard').hidden"))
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
