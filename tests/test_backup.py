"""The recovery code is offered: on the home screen after a few levels, and before installing on iPhone."""
from common import API, BASE, new_context, ok, saved
from test_ui import IPHONE, page

HIDDEN = "id=>document.getElementById(id).hidden"
APP = "Object.defineProperty(navigator,'standalone',{get:()=>true})"


def state(n, **kw):
    return dict({'done': {str(i): 3 for i in range(1, n + 1)}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 4}, **kw)


def hidden(pg, i):
    return pg.evaluate(HIDDEN, i)


def run(browser):
    API.offline = False; API.delay = 0

    # home card: after 3 levels, for everyone, and never next to the install card
    c, pg, _ = page(browser, state(2), user_agent=IPHONE)
    ok('no code card after 2 levels', hidden(pg, 'bkCard') and not hidden(pg, 'instCard'))
    c.close()
    c, pg, errs = page(browser, state(3, pid='bbbbbbbb-1111-4111-8111-000000000001'), user_agent=IPHONE, permissions=['clipboard-read', 'clipboard-write'])
    ok('code card after 3 levels, install card waits', not hidden(pg, 'bkCard') and hidden(pg, 'instCard'))
    pg.click('[data-act=bkopen]'); pg.wait_for_timeout(900)
    code = saved(pg).get('code')
    ok('the sheet makes a code and shows it', code and code in pg.inner_text('#bkBody'), code)
    pg.mouse.click(195, 10); pg.wait_for_timeout(500)
    ok('closing without keeping the code leaves the card', 'off' in pg.get_attribute('#bkS', 'class') and not hidden(pg, 'bkCard'))
    pg.click('[data-act=bkopen]'); pg.wait_for_timeout(500)
    ok('opening again shows the same code', saved(pg)['code'] == code and code in pg.inner_text('#bkBody'))
    pg.click('[data-act=bkcopy]'); pg.wait_for_timeout(300)
    ok('copy puts the code on the clipboard', pg.evaluate('navigator.clipboard.readText()') == code)
    pg.click('[data-act=bkdone]'); pg.wait_for_timeout(500)
    ok('once kept, the card gives way to the install card', hidden(pg, 'bkCard') and not hidden(pg, 'instCard'))

    # iPhone: the code comes before the install steps
    pg.click('[data-act=install]:visible'); pg.wait_for_timeout(500)
    ok('install starts with the code', code in pg.inner_text('#instBody') and pg.locator('#instBody .steps').count() == 0)
    pg.click('[data-act=instcopy]'); pg.wait_for_timeout(300)
    ok('then 4 steps, the last one is the code', pg.locator('#instBody .steps li').count() == 4 and code in pg.inner_text('#instBody .steps li:last-child'))
    ok('no script errors (code offer)', not errs, errs)
    c.close()

    # the installed iPhone app starts empty: it offers to enter the code
    c = new_context(browser, viewport={'width': 390, 'height': 844}, user_agent=IPHONE)
    c.add_init_script(APP)
    pg = c.new_page(); pg.goto(BASE); pg.wait_for_timeout(600)
    ok('the new app asks about an earlier game', not hidden(pg, 'haveCard') and hidden(pg, 'instCard'))
    pg.click('#haveCard [data-act=restore]'); pg.wait_for_timeout(500)
    pg.fill('#restIn', code); pg.click('#restGo'); pg.wait_for_timeout(2000)
    s = saved(pg)
    ok('the code brings the stars into the app', s['done'] == {'1': 3, '2': 3, '3': 3} and s['pid'] == 'bbbbbbbb-1111-4111-8111-000000000001', s['done'])
    ok('no cards left after restoring', all(hidden(pg, i) for i in ['haveCard', 'bkCard', 'instCard']))
    c.close()

    # dismissing: quiet for 10 more levels
    c, pg, _ = page(browser, state(3))
    pg.click('[data-act=bkx]'); pg.reload(); pg.wait_for_timeout(500)
    ok('a closed card stays closed', hidden(pg, 'bkCard'))
    c.close()
    c, pg, _ = page(browser, state(12, bkx=3))
    ok('still closed after 9 more levels', hidden(pg, 'bkCard'))
    c.close()
    c, pg, _ = page(browser, state(13, bkx=3))
    ok('back after 10 more levels', not hidden(pg, 'bkCard'))
    c.close()
    c, pg, _ = page(browser, state(5, code='ABCD-EFGH'))
    ok('no card for a player who already has a code', hidden(pg, 'bkCard'))
    c.close()

    # no internet: installing is still possible
    API.offline = True
    c, pg, _ = page(browser, state(1), user_agent=IPHONE)
    pg.click('#instCard [data-act=install]'); pg.wait_for_timeout(600)
    ok('offline: explains and offers to go on', 'אין חיבור' in pg.inner_text('#instBody'))
    pg.click('[data-act=inststeps]'); pg.wait_for_timeout(300)
    ok('offline: the usual 3 steps', pg.locator('#instBody .steps li').count() == 3)
    c.close()
    API.offline = False

    # nothing to lose yet: straight to the steps
    c, pg, _ = page(browser, state(0), user_agent=IPHONE)
    pg.click('#pfBtn'); pg.wait_for_timeout(500); pg.click('#pInst'); pg.wait_for_timeout(500)
    ok('no code step for a player with no progress', pg.locator('#instBody .steps li').count() == 3)
    c.close()
