"""Sounds: which one plays when, the mute button, and that each one is really audible.

The game's own variables can't be reached from here, so the tests watch the browser's audio:
each sound has one pitch that no other sound uses, and that pitch gives its name.
"""
import json
import uuid
from common import BASE, ok, new_context, saved, answers, key, db, reset_runs, API

SPY = """window.__s=[];window.__ac=[];
{const names={620:'key',900:'tick',235:'miss',420:'open',1174.66:'star',1318.51:'star',1760:'star'};
 const set=AudioParam.prototype.setValueAtTime;
 AudioParam.prototype.setValueAtTime=function(v,t){if(names[v])__s.push(names[v]);return set.call(this,v,t)};
 const gain=BaseAudioContext.prototype.createGain;
 BaseAudioContext.prototype.createGain=function(){const g=gain.call(this);this.master=this.master||g;return g};
 const Real=window.AudioContext;
 window.AudioContext=class extends Real{constructor(...a){super(...a);__ac.push(this)}}}"""
PLAYED = '() => {const s = __s; __s = []; return s}'
# renders one sound without speakers and returns its loudest sample and how long it stays above silence
RENDER = """async name => {
 const ac = new OfflineAudioContext(1, 44100 * 2, 44100); playParts(ac, ac.destination, name, 0);
 const d = (await ac.startRendering()).getChannelData(0); let peak = 0, last = 0;
 d.forEach((v, i) => { v = Math.abs(v); if (v > peak) peak = v; if (v > .01) last = i });
 return [peak, last / 44100]}"""


def page(browser, width=390, **state):
    state = dict({'done': {}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 4, 'vopen': [0]}, **state)
    c = new_context(browser, viewport={'width': width, 'height': 844})
    c.add_init_script(SPY)
    c.add_init_script(f"if(!sessionStorage.getItem('u')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('u','1')}}")
    pg = c.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE); pg.wait_for_timeout(500)
    return c, pg, errs


def played(pg):
    return pg.evaluate(PLAYED)


def run(browser):
    API.offline = False; API.delay = 0
    ans = answers()[1]
    c, pg, errs = page(browser)

    ok('no audio is started before the first touch', pg.evaluate('__ac.length===0'))
    for name, longest in [('key', .15), ('tick', .1), ('miss', .5), ('open', 1.5), ('star', .6)]:
        peak, length = pg.evaluate(RENDER, name)
        ok(f'"{name}" is audible, not clipped, and short', .03 < peak <= 1 and .005 < length < longest, f'{peak:.2f}, {length:.2f}s')

    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500); played(pg)
    key(pg, ans[0]); pg.wait_for_timeout(300)
    ok('a digit makes the key sound', played(pg) == ['key'])
    ok('the audio is running after a touch', pg.evaluate("__ac[0].state") == 'running')
    pg.click('[data-act=del]'); pg.click('#clues .t'); pg.wait_for_timeout(200)
    ok('delete and marking make the quiet tick', played(pg) == ['tick', 'tick'])
    wrong = ans[::-1] if ans[::-1] != ans else ans[1:] + ans[0]
    pg.click('[data-act=clear]')
    for d in wrong: key(pg, d)
    pg.wait_for_timeout(1000)
    ok('a wrong code makes the mistake sound once', played(pg) == ['tick', 'key', 'key', 'key', 'miss'])

    ok('the mute button is on the home screen only', pg.evaluate("document.querySelectorAll('[data-act=sound]').length") == 1 and not pg.is_visible('#sndBtn'))
    pg.click('#game [data-act=home]'); pg.wait_for_timeout(300)
    pg.click('#sndBtn'); pg.wait_for_timeout(200)
    ok('the button mutes', saved(pg)['mute'] == 1 and pg.evaluate('__ac[0].master.gain.value') == 0
       and pg.get_attribute('#sndBtn', 'aria-label') == 'הפעלת צלילים')
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    key(pg, ans[0]); pg.wait_for_timeout(200)
    ok('nothing plays while muted', played(pg) == [])
    pg.reload(); pg.wait_for_timeout(500)
    ok('mute survives a reload', pg.get_attribute('#sndBtn', 'aria-label') == 'הפעלת צלילים')
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    ok('muted: no audio is created at all', pg.evaluate('__ac.length===0'))
    pg.click('#game [data-act=home]'); pg.wait_for_timeout(300)
    pg.click('#sndBtn'); pg.wait_for_timeout(300)
    ok('turning it back on plays a key sound', played(pg) == ['key'] and not saved(pg)['mute'])

    pg.click('[data-lv="1"]'); pg.wait_for_timeout(500)
    pg.click('[data-act=clear]'); played(pg)
    for d in ans: key(pg, d)
    pg.wait_for_timeout(2200)
    s = played(pg)
    stars = saved(pg)['done']['1']
    ok('winning plays the opening, then one sound per star', s == ['key'] * 3 + ['open'] + ['star'] * stars, s)
    ok('no script errors (sound)', not errs, errs)
    c.close()

    # the daily puzzle is checked by the server
    reset_runs()
    with db() as d:
        code = d.execute("select secret from public.daily_puzzles where day=public.il_today()").fetchone()[0]
    c, pg, errs = page(browser, nick=f'צליל {uuid.uuid4().hex[:6]}')
    pg.click('.dc'); pg.wait_for_timeout(700); pg.click('[data-act=godaily]'); pg.wait_for_timeout(1500); played(pg)
    for d in code[::-1]: key(pg, d)
    pg.wait_for_timeout(1500)
    ok('daily: a wrong code makes the mistake sound', played(pg)[-1:] == ['miss'])
    for d in code: key(pg, d)
    pg.wait_for_timeout(1500)
    ok('daily: solving plays the opening', played(pg)[-1:] == ['open'])
    ok('no script errors (daily sound)', not errs, errs)
    c.close()

    # the extra button must fit the home bar, on the narrowest phones too
    for w in (320, 360, 390):
        c, pg, errs = page(browser, w, nick='שם ארוך מאוד לבדיקה', w={'coins': 12345, 'own': []})
        fits = "sel=>{const r=[...document.querySelectorAll(sel)].filter(e=>e.offsetWidth).map(e=>e.getBoundingClientRect());return r.every(x=>x.left>=0&&x.right<=innerWidth)&&r.every((a,i)=>r.every((b,j)=>i>=j||a.right<=b.left+1||b.right<=a.left+1||a.bottom<=b.top+1||b.bottom<=a.top+1))}"
        ok(f'home bar fits at {w}', pg.evaluate(fits, '.htop button,.htop .tot'))
        c.close()
