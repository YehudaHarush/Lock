"""Themes bought with stars: prices, balance, and that buying never touches progress or vaults."""
import json

from common import BASE, new_context, ok, saved

SKIN = "document.documentElement.dataset.skin"
IDS = ['neon', 'bank', 'antique', 'royal']

# contrast of the text/background pairs that matter, read from the real CSS (light and dark)
CONTRAST = """()=>{
 const cv=document.createElement('canvas').getContext('2d',{willReadFrequently:true}),el=document.createElement('i');document.body.appendChild(el);
 const rgb=v=>{el.style.color=`var(--${v})`;cv.fillStyle=getComputedStyle(el).color;cv.fillRect(0,0,1,1);return [...cv.getImageData(0,0,1,1).data].slice(0,3)};
 const L=c=>{const[r,g,b]=c.map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b};
 const pairs=[['ink','bg'],['ink','plate'],['mute','bg'],['mute','plate'],['in','bg'],['out','bg'],['rust','bg'],['link','bg'],['link','plate'],['onpri','pri'],['dark','brass'],['brass','enamel'],['brass','wheel'],['ivory','enamel'],['ivory','key'],['brass','key'],['bad','wheel']];
 const bad=[];
 for(const s of ['neon','bank','antique','royal'])for(const t of ['light','dark']){
  document.documentElement.dataset.skin=s;document.documentElement.dataset.theme=t;
  for(const[a,b]of pairs){const x=L(rgb(a)),y=L(rgb(b)),r=(Math.max(x,y)+.05)/(Math.min(x,y)+.05);if(r<4.5)bad.push(`${s} ${t} ${a}/${b} ${r.toFixed(2)}`)}
 }
 el.remove();return bad}"""


def page(browser, done, query='', width=390, **extra):
    state = dict({'done': done, 'cur': 1, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 3, 'vopen': [0], 'theme': 'light'}, **extra)
    ctx = new_context(browser, viewport={'width': width, 'height': 844})
    ctx.add_init_script(f"localStorage.setItem('lockpuzzle.instx','1');if(!sessionStorage.getItem('v')){{localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(state))});sessionStorage.setItem('v','1')}}")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(BASE + query)
    pg.wait_for_timeout(500)
    return ctx, pg, errs


def run(browser):
    errs_all = []
    vaults = "[...document.querySelectorAll('#levels .vault')].map(v=>v.className)"

    # an existing player: 18 stars, no purchases
    done = {str(i): 3 for i in range(1, 7)}
    ctx, pg, errs = page(browser, done, vopen=[0, 1])
    ok('starts on the classic look', pg.evaluate(SKIN) == 'classic')
    ok('all earned stars can be spent', pg.text_content('#skinBal') == '18', pg.text_content('#skinBal'))
    before = pg.evaluate(vaults)
    pg.click('#skinCard'); pg.wait_for_timeout(500)
    ok('shop lists classic and 4 themes', pg.evaluate("document.querySelectorAll('#shopL .sk').length") == 5)
    ok('only the affordable theme can be bought', pg.evaluate("[...document.querySelectorAll('[data-act=buy]')].map(b=>b.dataset.id)") == ['neon'])
    ok('a theme out of reach says how many are missing', 'חסרים 2 ' in pg.text_content('#shopL'))
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(200)
    ok('first tap only asks to confirm', 'own' not in saved(pg) and pg.text_content('[data-act=buy][data-id=neon]') == 'לאשר קנייה?')
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(300)
    s = saved(pg)
    ok('second tap buys and applies it', s['own'] == {'neon': 10} and s['skin'] == 'neon' and pg.evaluate(SKIN) == 'neon', s.get('own'))
    ok('balance goes down', pg.text_content('#shopBal') == '8', pg.text_content('#shopBal'))
    ok('level stars are untouched', s['done'] == done)
    pg.click('#shopS .pri'); pg.wait_for_timeout(500)
    ok('star count and vaults are the same', pg.text_content('#totStars') == '18 / 120' and pg.evaluate(vaults) == before, pg.evaluate(vaults))
    pg.reload(); pg.wait_for_timeout(500)
    ok('theme survives a reload', pg.evaluate(SKIN) == 'neon' and pg.text_content('#skinBal') == '8')
    ok('status bar color follows the theme', pg.get_attribute('meta[name=theme-color]', 'content') == '#150f2e')
    pg.click('#themeBtn'); pg.wait_for_timeout(200)
    ok('light and dark still switch inside a theme', saved(pg)['theme'] == 'dark' and pg.evaluate(SKIN) == 'neon')

    # back to classic and again to the owned theme, for free
    pg.click('#skinCard'); pg.wait_for_timeout(400)
    pg.click('[data-act=skin][data-id=classic]'); pg.wait_for_timeout(200)
    ok('back to classic', pg.evaluate(SKIN) == 'classic')
    pg.click('[data-act=skin][data-id=neon]'); pg.wait_for_timeout(200)
    ok('switching to an owned theme is free', pg.evaluate(SKIN) == 'neon' and pg.text_content('#shopBal') == '8')
    pg.click('#shopS .pri'); pg.wait_for_timeout(400)

    # reset starts over, themes included
    pg.click('#resetBtn'); pg.wait_for_timeout(300); pg.fill('#resetIn', 'איפוס'); pg.click('#resetGo'); pg.wait_for_timeout(400)
    s = saved(pg)
    ok('reset removes bought themes with the stars', not s.get('own') and pg.evaluate(SKIN) == 'classic' and pg.text_content('#skinBal') == '0')
    errs_all += errs; ctx.close()

    # a theme that was never bought can't be used
    ctx, pg, errs = page(browser, {'1': 3}, skin='royal')
    ok('an unowned theme is ignored', pg.evaluate(SKIN) == 'classic')
    errs_all += errs; ctx.close()

    # test copies can add play money
    ctx, pg, errs = page(browser, {'1': 3}, '?stars=60')
    ok('?stars adds to the balance on a test copy only', pg.text_content('#skinBal') == '63' and pg.text_content('#totStars') == '3 / 120')
    ok('text is readable in every theme, light and dark', not (bad := pg.evaluate(CONTRAST)), bad)
    errs_all += errs; ctx.close()

    # every theme plays, and nothing overflows on a small phone
    own = {'neon': 10, 'bank': 20, 'antique': 30, 'royal': 40}
    for sk in IDS:
        ctx, pg, errs = page(browser, {str(i): 3 for i in range(1, 41)}, width=320, own=own, skin=sk)
        pg.click('#skinCard'); pg.wait_for_timeout(400)
        fit = "document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll('#shopL .act,#shopL .skt')].every(e=>e.scrollWidth<=e.clientWidth+1)"
        a = pg.evaluate(fit)
        pg.click('#shopS .pri'); pg.wait_for_timeout(400)
        pg.click('[data-lv="40"]'); pg.wait_for_timeout(500)
        ok(f'{sk}: shop and level fit at 320px', a and pg.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        errs_all += errs; ctx.close()

    ok('no script errors (themes)', not errs_all, errs_all)
