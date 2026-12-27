"""The level map: tiers are vaults that open with stars, and old saves keep what they had open."""
import json

from common import BASE, answers, key, ok, saved, new_context

VAULT = "[...document.querySelectorAll('#levels .vault')].map(v=>v.className.replace('vault','').trim())"


def page(browser, state):
    ctx = new_context(browser, viewport={'width': 390, 'height': 844})
    ctx.add_init_script(f"localStorage.setItem('lockpuzzle.instx','1');if(!sessionStorage.getItem('v')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('v','1')}}")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE)
    pg.wait_for_timeout(500)
    return ctx, pg, errs


def solve(pg, lv, code):
    pg.click(f'[data-lv="{lv}"]'); pg.wait_for_timeout(500)
    for d in code:
        key(pg, d)
    pg.wait_for_timeout(1500)


def run(browser):
    ANS = answers()
    errs_all = []

    # an old save (levels opened one after another): finishing a tier kept the next one open, whatever the stars
    ctx, pg, errs = page(browser, {'done': {str(i): 1 for i in range(1, 11)}, 'cur': 1, 'seenHelp': 1, 'prog': {}, 'lvv': 2})
    s = saved(pg)
    ok('old save: tier 2 stays open with 10 stars', 1 in s.get('vopen', []) and s.get('lvv') == 4, s.get('vopen'))
    ok('old save: level 11 playable', pg.evaluate("!!document.querySelector('[data-lv=\"11\"]')"))
    ok('old save: tier 3 is the next vault', pg.evaluate(VAULT) == ['', '', 'shut next', 'shut'], pg.evaluate(VAULT))
    ok('progress toward it is shown', 'עוד 25 ★ לפתיחה' in pg.text_content('.vault.next'), pg.text_content('.vault.next'))
    errs_all += errs; ctx.close()

    # new rules: a finished tier with too few stars waits; home sends the player to improve the weakest level
    ctx, pg, errs = page(browser, {'done': {str(i): 1 for i in range(1, 11)}, 'cur': 1, 'seenHelp': 1, 'prog': {}, 'lvv': 3, 'vopen': [0]})
    ok('10 stars: tier 2 vault is shut', pg.evaluate(VAULT) == ['', 'shut next', 'shut', 'shut'], pg.evaluate(VAULT))
    ok('no level 11 button', pg.evaluate("!document.querySelector('[data-lv=\"11\"]')"))
    ok('vault says how many stars are missing', 'עוד 5 ★ לפתיחה' in pg.text_content('.vault.next'))
    ok('continue button: improve stars', pg.text_content('#contBtn') == 'שפרו כוכבים · שלב 1', pg.text_content('#contBtn'))
    ok('dial caption names the goal', pg.text_content('#dialCap') == 'עוד 5 ★ לפתיחת ״בינוני״', pg.text_content('#dialCap'))
    pg.click('#contBtn'); pg.wait_for_timeout(600)
    ok('continue replays level 1', pg.text_content('#gLv') == 'שלב 1')
    errs_all += errs; ctx.close()

    # a win that leaves the next vault shut: the win sheet points to stars
    done = {str(i): 1 for i in range(1, 10)}
    ctx, pg, errs = page(browser, {'done': done, 'cur': 1, 'seenHelp': 1, 'prog': {}, 'lvv': 3, 'vopen': [0]})
    solve(pg, 10, ANS[10])
    ok('3 stars on level 10 (12 in all)', saved(pg)['done'].get('10') == 3)
    ok('next button: improve stars', pg.text_content('#nextL') == 'שפרו כוכבים', pg.text_content('#nextL'))
    ok('names the level and the stars to go', pg.text_content('#nextS') == 'שלב 1 · עוד 3 ★ ל״בינוני״', pg.text_content('#nextS'))
    ok('win sheet shows the vault goal', pg.text_content('#winVault').startswith('עוד 3 ★ לכספת ״בינוני״') and pg.is_visible('#winVault .bar'), pg.text_content('#winVault'))
    pg.click('#nextBtn'); pg.wait_for_timeout(700)
    ok('it opens level 1 to replay', pg.text_content('#gLv') == 'שלב 1')
    errs_all += errs; ctx.close()

    # the win that opens a vault
    done = {'1': 3, '2': 3, '3': 1, '4': 1, '5': 1, '6': 1, '7': 1, '8': 1, '9': 1}
    ctx, pg, errs = page(browser, {'done': done, 'cur': 1, 'seenHelp': 1, 'prog': {}, 'lvv': 3, 'vopen': [0]})
    solve(pg, 10, ANS[10])
    ok('win sheet announces the new vault', pg.text_content('#winVault') == 'נפתחה כספת חדשה: בינוני', pg.text_content('#winVault'))
    ok('next goes into it', pg.text_content('#nextS') == 'שלב 11 · דרגה חדשה: בינוני', pg.text_content('#nextS'))
    pg.click('#win [data-act=home]'); pg.wait_for_timeout(500)
    ok('home: the new vault opens with a flourish', pg.evaluate(VAULT)[1] == 'fresh', pg.evaluate(VAULT))
    ok('opened vault is remembered', 1 in saved(pg)['vopen'])
    pg.reload(); pg.wait_for_timeout(500)
    ok('only once', pg.evaluate(VAULT)[1] == '', pg.evaluate(VAULT))
    ok('level 11 playable, 12 locked', pg.evaluate("!!document.querySelector('[data-lv=\"11\"]') && !document.querySelector('[data-lv=\"12\"]')"))
    errs_all += errs; ctx.close()

    # random challenge and a full save: no vault line
    ctx, pg, errs = page(browser, {'done': {str(i): 3 for i in range(1, 41)}, 'cur': 1, 'seenHelp': 1, 'prog': {}, 'lvv': 3})
    ok('all vaults open', not any('shut' in v for v in pg.evaluate(VAULT)), pg.evaluate(VAULT))
    errs_all += errs; ctx.close()

    ok('no script errors (vaults)', not errs_all, errs_all)
