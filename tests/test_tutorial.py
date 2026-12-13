"""The tutorial: who gets it, that only the highlighted element takes taps, the walk-through, skip and the home card."""
import json
from common import BASE, ok, new_context, saved, slots, API

KNOWN = {'done': {'1': 3, '2': 2}, 'seenHelp': 1, 'prog': {}, 'lvv': 2}


def ctx_with(browser, state=None):
    c = new_context(browser, viewport={'width': 390, 'height': 844})
    init = "localStorage.setItem('lockpuzzle.instx','1');"
    if state is not None:
        init += f"if(!sessionStorage.getItem('t')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('t','1')}}"
    c.add_init_script(init)
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE); pg.wait_for_timeout(500)
    return c, pg, errs


def step(pg):
    return pg.text_content('#cbC')


def nxt(pg, wait=450):
    pg.click('#cbN'); pg.wait_for_timeout(wait)


def run(browser):
    API.offline = False; API.delay = 0

    # a new player: the full walk-through
    c, pg, errs = ctx_with(browser)
    ok('new player sees no tutorial card', pg.is_hidden('#tutCard'))
    pg.click('#contBtn'); pg.wait_for_timeout(900)
    ok('tutorial starts before level 1', pg.text_content('#gLv') == 'הדרכה' and step(pg) == '1/10')
    ok('tutorial hides the clock', pg.evaluate("getComputedStyle(document.getElementById('gClock')).visibility") == 'hidden')
    nxt(pg)
    ok('step 2 highlights the first clue', step(pg) == '2/10')
    pg.click('#keys [data-d="5"]'); pg.click('[data-act=home]'); pg.click('#hintBtn'); pg.wait_for_timeout(300)
    ok('taps outside the highlight do nothing', step(pg) == '2/10' and slots(pg) == '' and pg.text_content('#gLv') == 'הדרכה')
    pg.dispatch_event('#clues .clue:nth-child(2) [data-d="3"]', 'click'); pg.wait_for_timeout(200)
    ok('a tap on another clue is blocked too', pg.evaluate("!document.querySelector('#clues .clue:nth-child(2) [data-d=\"3\"]').classList.contains('m1')"))
    for d in '65':
        pg.click(f'#clues .clue:nth-child(1) [data-d="{d}"]')
    pg.wait_for_timeout(500)
    ok('step waits until all three digits are crossed out', step(pg) == '2/10')
    pg.click('#clues .clue:nth-child(1) [data-d="2"]'); pg.wait_for_timeout(600)
    ok('crossing out 6, 5 and 2 moves on', step(pg) == '3/10')
    ok('a crossed-out digit is crossed out in every clue', pg.evaluate(
        "[...document.querySelectorAll('#clues [data-d=\"2\"]')].every(t=>t.classList.contains('m1'))"))
    pg.click('#clues .clue:nth-child(2) [data-d="3"]'); pg.wait_for_timeout(500)
    ok('one tap on 3 is not enough', step(pg) == '3/10')
    pg.click('#clues .clue:nth-child(2) [data-d="3"]'); pg.wait_for_timeout(600)
    ok('two taps mark 3 as in the code', step(pg) == '4/10')
    nxt(pg)
    ok('step 5 asks to type 3', step(pg) == '5/10')
    pg.keyboard.press('7'); pg.wait_for_timeout(200)
    ok('a wrong digit is not entered', slots(pg) == '' and 'הספרה' in pg.text_content('#toast'))
    pg.keyboard.press('3'); pg.wait_for_timeout(600)
    ok('typing 3 moves on', slots(pg) == '3' and step(pg) == '6/10')
    nxt(pg)
    pg.click('#keys [data-d="4"]'); pg.click('#keys [data-d="0"]'); pg.wait_for_timeout(1300)
    ok('solving opens the lock and moves on', slots(pg) == '340' and step(pg) == '8/10')
    ok('no win sheet in the tutorial', 'off' in pg.get_attribute('#win', 'class'))
    nxt(pg); nxt(pg)
    ok('last step has no skip button', step(pg) == '10/10' and pg.is_hidden('#cbSkip'))
    nxt(pg, 900)
    s = saved(pg)
    ok('the end opens level 1', pg.text_content('#gLv') == 'שלב 1' and pg.is_hidden('#coach'))
    ok('tutorial is marked as seen, and leaves no stars or progress', s.get('tut') == 1 and s['done'] == {} and '-2' not in (s.get('prog') or {}))
    ok('no help sheet after the tutorial', 'off' in pg.get_attribute('#helpS', 'class'))
    pg.click('[data-act=home]'); pg.wait_for_timeout(400)
    ok('home card stays hidden after the tutorial', pg.is_hidden('#tutCard'))
    pg.reload(); pg.wait_for_timeout(500); pg.click('[data-lv="1"]'); pg.wait_for_timeout(700)
    ok('the tutorial does not come back', pg.text_content('#gLv') == 'שלב 1')
    ok('no script errors (new player)', not errs, errs)
    c.close()

    # someone who already plays: home card, close it, open it
    c, pg, errs = ctx_with(browser, KNOWN)
    ok('existing player sees the tutorial card', pg.is_visible('#tutCard'))
    pg.click('[data-lv="3"]'); pg.wait_for_timeout(600)
    ok('existing player is not forced into the tutorial', pg.text_content('#gLv') == 'שלב 3')
    pg.click('[data-act=home]'); pg.wait_for_timeout(400)
    pg.click('#tutCard [data-act=tutorial]'); pg.wait_for_timeout(900)
    ok('the card starts the tutorial', pg.text_content('#gLv') == 'הדרכה' and step(pg) == '1/10')
    pg.click('#cbSkip'); pg.wait_for_timeout(600)
    ok('skip from the card goes back home and hides the card', pg.is_visible('#contBtn') and pg.is_hidden('#tutCard') and saved(pg).get('tut') == 1)
    c.close()

    c, pg, errs = ctx_with(browser, KNOWN)
    pg.click('#tutCard [data-act=tutx]'); pg.wait_for_timeout(300)
    ok('× hides the card', pg.is_hidden('#tutCard'))
    pg.reload(); pg.wait_for_timeout(500)
    ok('the card stays closed after reload', pg.is_hidden('#tutCard') and saved(pg).get('tutX') == 1)
    # from the help sheet, in the middle of a level
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(600)
    pg.click('#keys [data-d="1"]'); pg.wait_for_timeout(200)
    pg.click('#game [data-act=help]'); pg.wait_for_timeout(400)
    pg.click('#helpS [data-act=tutorial]'); pg.wait_for_timeout(900)
    ok('help sheet opens the tutorial', pg.text_content('#gLv') == 'הדרכה' and 'off' in pg.get_attribute('#helpS', 'class'))
    pg.click('#cbSkip'); pg.wait_for_timeout(600)
    ok('skip from help goes home', pg.is_visible('#contBtn'))
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(600)
    ok('the level left for the tutorial kept its progress', slots(pg).startswith('1'))
    pg.click('[data-act=home]'); pg.wait_for_timeout(300)
    pg.click('#resetBtn'); pg.wait_for_timeout(400); pg.fill('#resetIn', 'איפוס'); pg.click('#resetGo'); pg.wait_for_timeout(400)
    s = saved(pg)
    ok('progress reset keeps the tutorial flags', s.get('tut') == 1 and s.get('tutX') == 1 and s['done'] == {})
    ok('no script errors (existing player)', not errs, errs)
    c.close()
