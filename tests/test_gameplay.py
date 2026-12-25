"""Regular levels: input, marks, hints, stars, unlocking, saving, reset."""
import json

from common import BASE, answers, key, ok, saved, slots, new_context, API


def run(browser):
    ANS = answers()
    ctx = new_context(browser, viewport={'width': 390, 'height': 844})
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE)
    pg.wait_for_timeout(500)

    pid = saved(pg)['pid']
    ok('player id created', pid and len(pid) == 36, pid)
    pg.click('[data-lv="1"]')
    pg.wait_for_timeout(700)
    ok('a new player gets the tutorial before level 1', pg.text_content('#gLv') == 'הדרכה' and pg.is_visible('#cb'))
    pg.click('#cbSkip')
    pg.wait_for_timeout(600)
    ok('skipping the tutorial opens level 1 with no help sheet',
       pg.text_content('#gLv') == 'שלב 1' and 'off' in pg.get_attribute('#helpS', 'class'))

    # clue text
    ok('clues use colored text, no dots', pg.evaluate(
        "!document.querySelector('.clue .dots') && !!document.querySelector('.clue .cb') && !!document.querySelector('.clue .cc') && !!document.querySelector('.clue .c0')"))

    # typing
    key(pg, '0'); key(pg, '0')
    ok('same digit moves instead of repeating', slots(pg) == '0', slots(pg))
    key(pg, '4'); pg.click('[data-act=del]')
    ok('delete removes the last digit', slots(pg) == '0', slots(pg))
    pg.click('[data-act=clear]')
    ok('clear empties the code', slots(pg) == '', slots(pg))
    pg.click('#slots .s[data-i="2"]'); key(pg, '9')
    ok('tapping a slot then typing fills that slot',
       pg.evaluate("document.querySelector('#slots .s[data-i=\"2\"]').textContent") == '9')
    pg.click('[data-act=clear]')

    # marks
    pg.click('.t[data-d="7"]')
    ok('tap marks digit out on tile and keypad', pg.evaluate(
        "document.querySelector('.t[data-d=\"7\"]').classList.contains('m1') && document.querySelector('.k[data-d=\"7\"]').classList.contains('m1')"))
    pg.click('.t[data-d="7"]')
    ok('second tap marks digit in', pg.evaluate("document.querySelector('.t[data-d=\"7\"]').classList.contains('m2')"))
    pg.click('.t[data-d="7"]')
    ok('third tap clears the mark', pg.evaluate("!document.querySelector('.t[data-d=\"7\"]').className.match(/m[12]/)"))
    k = pg.locator('#keys [data-d="3"]').bounding_box()
    pg.mouse.move(k['x'] + 10, k['y'] + 10); pg.mouse.down(); pg.wait_for_timeout(600); pg.mouse.up(); pg.wait_for_timeout(100)
    ok('long-press on a key marks without typing',
       pg.evaluate("document.querySelector('.k[data-d=\"3\"]').classList.contains('m1')") and slots(pg) == '')
    pg.click('.t[data-d="3"]'); pg.click('.t[data-d="3"]')

    # wrong guess, with fast typing during the shake
    wrong = next(g for g in ['159', '157', '153'] if g != ANS[1])
    for d in wrong:
        key(pg, d)
    pg.wait_for_timeout(250); key(pg, '6'); key(pg, '7'); pg.wait_for_timeout(900)
    ok('fast typing during the shake counts one wrong guess', saved(pg)['prog']['1']['wrong'] == 1, saved(pg)['prog']['1'])
    ok('slots clear after a wrong guess', slots(pg) == '', slots(pg))

    # level reset keeps time and wrong count
    key(pg, '0'); pg.click('.t[data-d="7"]'); t1 = saved(pg)['prog']['1']['el']
    pg.click('#rstBtn'); pg.click('#rstBtn'); pg.wait_for_timeout(200)
    s = saved(pg)['prog']['1']
    ok('level reset clears code and marks', slots(pg) == '' and s['marks'] == {}, s)
    ok('level reset keeps wrong count and time', s['wrong'] == 1 and s['el'] >= t1, s)

    # reload in the middle of a level
    key(pg, '0'); pg.wait_for_timeout(1200)
    pg.reload(); pg.wait_for_timeout(600)
    ok('player id survives a reload', saved(pg)['pid'] == pid)
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(600)
    ok('help does not reopen', 'off' in pg.get_attribute('#helpS', 'class'))
    ok('typed code restored after reload', slots(pg) == '0', slots(pg))
    ok('clock continues after reload', pg.text_content('#gClock') >= '0:01', pg.text_content('#gClock'))

    # hint: rules out one digit, for good
    ok('one hint per level', pg.text_content('#hintN') == '1')
    pg.click('#hintBtn'); pg.wait_for_timeout(300)
    s = saved(pg)['prog']['1']; burned = s.get('burned', [])
    ok('hint rules out exactly one digit', len(burned) == 1, s)
    b = burned[0] if burned else -1
    ok('the ruled-out digit is not in the code', str(b) not in ANS[1], (b, ANS[1]))
    is_burned = f"document.querySelector('.k[data-d=\"{b}\"]').classList.contains('m3')"
    ok('ruled-out digit is marked on the keypad', pg.evaluate(is_burned))
    ok('hint counter at zero and dimmed', pg.text_content('#hintN') == '0' and pg.evaluate("document.getElementById('hintBtn').classList.contains('dim')"))
    pg.click('#hintBtn'); pg.wait_for_timeout(200)
    ok('a second hint is refused', len(saved(pg)['prog']['1']['burned']) == 1)
    before = slots(pg); key(pg, str(b))
    ok('ruled-out digit cannot be typed', slots(pg) == before, (before, slots(pg)))
    if pg.locator(f'.t[data-d="{b}"]').count():
        pg.click(f'.t[data-d="{b}"] >> nth=0')
        ok('tapping it on a clue does not change it', pg.evaluate(f"document.querySelector('.t[data-d=\"{b}\"]').classList.contains('m3')"))
    pg.click('#rstBtn'); pg.click('#rstBtn'); pg.wait_for_timeout(200)
    ok('level reset keeps the ruled-out digit', pg.evaluate(is_burned) and saved(pg)['prog']['1']['burned'] == [b])
    pg.reload(); pg.wait_for_timeout(500); pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    ok('reload keeps the ruled-out digit', pg.evaluate(is_burned) and pg.text_content('#hintN') == '0')

    # solve: 1 hint -> 2 stars
    pg.click('[data-act=clear]')
    for d in ANS[1]:
        key(pg, d)
    pg.wait_for_timeout(1800)
    ok('win sheet appears', 'off' not in pg.get_attribute('#win', 'class'))
    ok('2 stars saved after one hint', saved(pg)['done'].get('1') == 2, saved(pg)['done'])
    ok('saved progress of a solved level is cleared', '1' not in saved(pg)['prog'])
    ok('next button names the next level', pg.text_content('#nextS') == 'שלב 2 · קל', pg.text_content('#nextS'))
    pg.click('#nextBtn'); pg.wait_for_timeout(700)
    ok('"next" opens level 2', pg.text_content('#gLv') == 'שלב 2')

    # replay for 3 stars
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(500)
    ok('level 2 open, level 3 locked', pg.evaluate("!!document.querySelector('[data-lv=\"2\"]') && !document.querySelector('[data-lv=\"3\"]')"))
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    ok('replay starts clean', slots(pg) == '' and pg.text_content('#hintN') == '1')
    for d in ANS[1]:
        key(pg, d)
    pg.wait_for_timeout(1500)
    ok('best score kept (3 stars)', saved(pg)['done'].get('1') == 3, saved(pg)['done'])
    pg.keyboard.press('Enter'); pg.wait_for_timeout(700)
    ok('Enter on the win sheet opens the next level', pg.text_content('#gLv') == 'שלב 2' and 'off' in pg.get_attribute('#win', 'class'))
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400)

    # keyboard and hint limit
    pg.click('[data-lv="2"]'); pg.wait_for_timeout(500)
    pg.keyboard.press('0'); pg.keyboard.press('9'); pg.keyboard.press('Backspace')
    ok('keyboard digits and Backspace', slots(pg) == '0', slots(pg))
    pg.click('#hintBtn'); pg.wait_for_timeout(150); pg.click('#hintBtn'); pg.wait_for_timeout(600)
    ok('two taps still give one hint', len(saved(pg)['prog'].get('2', {}).get('burned', [])) == 1)
    ok('hint button dims at zero', pg.evaluate("document.getElementById('hintBtn').classList.contains('dim')"))
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400)

    # last level, then random
    pg.evaluate("const s=JSON.parse(localStorage.getItem('lockpuzzle.v1'));for(let i=1;i<40;i++)s.done[i]=3;localStorage.setItem('lockpuzzle.v1',JSON.stringify(s))")
    pg.reload(); pg.wait_for_timeout(500)
    pg.click('[data-lv="10"]'); pg.wait_for_timeout(500)
    for d in ANS[10]:
        key(pg, d)
    pg.wait_for_timeout(1500)
    ok('last level of a tier announces the new tier', pg.text_content('#nextS') == 'שלב 11 · דרגה חדשה: בינוני', pg.text_content('#nextS'))
    pg.click('#win [data-act=home]'); pg.wait_for_timeout(400)
    pg.click('[data-lv="40"]'); pg.wait_for_timeout(500)
    ok('level 40 has 4 digits', pg.evaluate("document.querySelectorAll('#slots .s').length") == 4)
    for d in ANS[40]:
        key(pg, d)
    pg.wait_for_timeout(1500)
    ok('finishing level 40 shows the final title', pg.text_content('#winT') == 'סיימת את כל השלבים')
    ok('then offers a random challenge', pg.text_content('#nextBtn') == 'אתגר אקראי')
    ok('with no level line under it', pg.text_content('#nextS') == '')
    pg.click('#nextBtn'); pg.wait_for_timeout(800)
    ok('random challenge opens', pg.text_content('#gLv') == 'אתגר אקראי')
    pg.click('.gh [data-act=home]'); pg.wait_for_timeout(400)
    ok('home says all levels done', pg.text_content('#contBtn') == 'כל השלבים הושלמו')
    ok('star total shown', pg.text_content('#totStars').startswith('120'), pg.text_content('#totStars'))

    # progress reset
    pg.click('#resetBtn'); pg.wait_for_timeout(400)
    ok('reset asks for confirmation', 'off' not in pg.get_attribute('#resetS', 'class') and pg.is_disabled('#resetGo'))
    pg.fill('#resetIn', 'אפס'); pg.wait_for_timeout(100)
    ok('wrong word keeps the button disabled', pg.is_disabled('#resetGo'))
    pg.keyboard.press('Enter'); pg.wait_for_timeout(200)
    ok('Enter with the wrong word does nothing', bool(saved(pg)['done']))
    pg.click('#resetS .sec'); pg.wait_for_timeout(300)
    ok('cancel keeps progress', 'off' in pg.get_attribute('#resetS', 'class') and bool(saved(pg)['done']))
    pg.click('#resetBtn'); pg.wait_for_timeout(400)
    ok('the box starts empty again', pg.input_value('#resetIn') == '')
    pg.fill('#resetIn', ' איפוס '); pg.wait_for_timeout(100)
    ok('typing the word enables the button', not pg.is_disabled('#resetGo'))
    pg.click('#resetGo'); pg.wait_for_timeout(300)
    s = saved(pg)
    ok('progress reset clears stars and keeps the player id', s['done'] == {} and s['pid'] == pid)


    # the hint prefers digits you have not ruled out yourself (level 5, the classic: code 042, clue 738 has no correct digits)
    pg.evaluate("localStorage.setItem('lockpuzzle.v1',JSON.stringify({done:{1:3,2:3,3:3,4:3},cur:1,seenHelp:1,prog:{},lvv:3,vopen:[0]}))")  # no pid: a new player, so these stars don't reach the old player's server copy
    picks = []
    for _ in range(6):
        pg.evaluate("const s=JSON.parse(localStorage.getItem('lockpuzzle.v1'));s.prog['5']={entry:[null,null,null],marks:{1:1,5:1,6:1},hints:[],burned:[],wrong:0,el:0};localStorage.setItem('lockpuzzle.v1',JSON.stringify(s))")
        pg.reload(); pg.wait_for_timeout(300); pg.click('[data-lv="5"]'); pg.wait_for_timeout(400)
        pg.click('#hintBtn'); pg.wait_for_timeout(200)
        picks.append(saved(pg)['prog']['5']['burned'])
        pg.click('.gh [data-act=home]'); pg.wait_for_timeout(200)
    ok('hint skips digits you already ruled out', all(p == [9] for p in picks), picks)

    # saved stars from before the reorder move with their puzzles
    pg.evaluate("localStorage.setItem('lockpuzzle.v1',JSON.stringify({done:{'1':3,'11':2,'18':1},cur:1,seenHelp:1,prog:{},pid:'"+pid+"'}))")
    pg.reload(); pg.wait_for_timeout(400)
    d = saved(pg)['done']
    ok('old stars moved to the new level numbers', d == {'5': 3, '12': 2, '11': 1} and saved(pg).get('lvv') == 4, d)
    pg.reload(); pg.wait_for_timeout(300)
    ok('stars are moved only once', saved(pg)['done'] == {'5': 3, '12': 2, '11': 1}, saved(pg)['done'])

    # 2.6.4 reordered 21-40: stars stay with the level number, an unfinished puzzle follows its puzzle (old 29 is now 38)
    wip = {'entry': [6, None, None, None], 'marks': {'1': 1}, 'hints': [], 'burned': [9], 'wrong': 1, 'el': 5000}
    old = {'done': {str(i): 3 for i in range(1, 29)}, 'cur': 1, 'seenHelp': 1, 'tut': 1, 'lvv': 3, 'vopen': [0, 1, 2, 3], 'prog': {'29': wip, '26': wip, '7': wip}}
    pg.evaluate("s=>localStorage.setItem('lockpuzzle.v1',s)", json.dumps(old))
    for step in ('after the update', 'after another reload'):
        pg.reload(); pg.wait_for_timeout(300)
        s = saved(pg)
        ok('21-40 reorder keeps every star on its level, ' + step, s['done'] == old['done'] and s['lvv'] == 4, s['done'])
        ok('21-40 reorder moves unfinished puzzles with their puzzle, ' + step, s['prog'] == {'38': wip, '26': wip, '7': wip}, s['prog'])

    ok('no script errors (gameplay)', not errs, errs)
    ctx.close()
