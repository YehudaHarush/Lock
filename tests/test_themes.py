"""Themes bought with coins: the shop, buying on the server, and play money on a test copy."""
import json

from common import API, BASE, db, new_context, ok, saved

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
    pid = 'cccccccc-1111-4000-8000-000000000001'

    # the prices on screen are the server's prices
    with db() as c:
        c.execute("delete from players where player_id::text like 'cccccccc-1111-%'")  # left over from an earlier run
        server = dict(c.execute('select id, price from skins').fetchall())

    # an existing player with 90 level stars: 900 coins the moment the update arrives
    done = {str(i): 3 for i in range(1, 31)}
    ctx, pg, errs = page(browser, done, pid=pid, vopen=[0, 1, 2, 3])
    pg.wait_for_timeout(1000)
    ok('starts on the classic look', pg.evaluate(SKIN) == 'classic')
    ok('10 coins for each star already earned', pg.text_content('#skinBal') == '900' and saved(pg)['w']['coins'] == 900, pg.text_content('#skinBal'))
    before = pg.evaluate(vaults)
    pg.click('#skinCard'); pg.wait_for_timeout(500)
    ok('shop lists classic and 4 themes', pg.evaluate("document.querySelectorAll('#shopL .sk').length") == 5)
    shown = pg.evaluate("[...document.querySelectorAll('#shopL .skn .stb')].map(x=>+x.textContent.replace(',',''))")
    ok('shop and server have the same prices', shown == [server[i] for i in IDS], (shown, server))
    ok('only affordable themes can be bought', pg.evaluate("[...document.querySelectorAll('[data-act=buy]')].map(b=>b.dataset.id)") == ['neon', 'bank'])
    ok('a theme out of reach says how much is missing', 'חסרים 300' in pg.text_content('#shopL'))
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(200)
    ok('first tap only asks to confirm', not saved(pg)['w']['own'] and pg.text_content('[data-act=buy][data-id=neon]') == 'לאשר קנייה?')
    API.offline = True
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(500)
    ok('no connection: nothing is bought', not saved(pg)['w']['own'] and pg.text_content('#shopBal') == '900' and 'אין חיבור' in pg.text_content('#toast'))
    API.offline = False
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(200)
    pg.click('[data-act=buy][data-id=neon]'); pg.wait_for_timeout(1200)
    s = saved(pg)
    ok('second tap buys and applies it', s['w']['own'] == ['neon'] and s['skin'] == 'neon' and pg.evaluate(SKIN) == 'neon', s['w'])
    ok('balance goes down', pg.text_content('#shopBal') == '600', pg.text_content('#shopBal'))
    ok('level stars are untouched', s['done'] == done)
    pg.click('#shopS .pri'); pg.wait_for_timeout(500)
    ok('star count and vaults are the same', pg.text_content('#totStars') == '90 / 120' and pg.evaluate(vaults) == before, pg.evaluate(vaults))
    pg.reload(); pg.wait_for_timeout(1000)
    ok('theme survives a reload', pg.evaluate(SKIN) == 'neon' and pg.text_content('#totCoins') == '600')
    ok('status bar color follows the theme', pg.get_attribute('meta[name=theme-color]', 'content') == '#150f2e')
    pg.click('#themeBtn'); pg.wait_for_timeout(200)
    ok('light and dark still switch inside a theme', saved(pg)['theme'] == 'dark' and pg.evaluate(SKIN) == 'neon')

    # back to classic and again to the owned theme, for free
    pg.click('#skinCard'); pg.wait_for_timeout(400)
    pg.click('[data-act=skin][data-id=classic]'); pg.wait_for_timeout(200)
    ok('back to classic', pg.evaluate(SKIN) == 'classic')
    pg.click('[data-act=skin][data-id=neon]'); pg.wait_for_timeout(200)
    ok('switching to an owned theme is free', pg.evaluate(SKIN) == 'neon' and pg.text_content('#shopBal') == '600')
    pg.click('#shopS .pri'); pg.wait_for_timeout(400)

    # a progress reset keeps coins and themes, and the same stars don't pay twice
    pg.click('#resetBtn'); pg.wait_for_timeout(300); pg.fill('#resetIn', 'איפוס'); pg.click('#resetGo'); pg.wait_for_timeout(1200)
    s = saved(pg)
    ok('reset keeps coins and themes', s['done'] == {} and pg.evaluate(SKIN) == 'neon' and pg.text_content('#totCoins') == '600', s['w'])
    with db() as c:
        c.execute("set role anon")
        c.execute("select progress_save(%s, '{\"1\":3}')", (pid,))
        ok('stars already paid for do not pay again', c.execute("select wallet(%s)", (pid,)).fetchone()[0]['coins'] == 600)
    errs_all += errs; ctx.close()

    # a theme that was never bought can't be used
    ctx, pg, errs = page(browser, {'1': 3}, skin='royal')
    ok('an unowned theme is ignored', pg.evaluate(SKIN) == 'classic')
    errs_all += errs; ctx.close()

    # test copies can add play money; what it buys stays off the server
    ctx, pg, errs = page(browser, {'1': 3}, '?coins=5000', pid='cccccccc-1111-4000-8000-000000000002')
    ok('?coins adds play money on a test copy', pg.text_content('#skinBal') == '5,030' and pg.text_content('#totStars') == '3 / 120', pg.text_content('#skinBal'))
    pg.click('#skinCard'); pg.wait_for_timeout(400)
    pg.click('[data-act=buy][data-id=royal]'); pg.wait_for_timeout(150); pg.click('[data-act=buy][data-id=royal]'); pg.wait_for_timeout(400)
    with db() as c:
        n = c.execute("select count(*) from coin_log where kind='buy' and player_id='cccccccc-1111-4000-8000-000000000002'").fetchone()[0]
    ok('play money buys on the device only', pg.evaluate(SKIN) == 'royal' and pg.text_content('#shopBal') == '3,030' and n == 0, (pg.text_content('#shopBal'), n))
    ok('text is readable in every theme, light and dark', not (bad := pg.evaluate(CONTRAST)), bad)
    errs_all += errs; ctx.close()

    # every theme plays, and nothing overflows on a small phone
    for i, sk in enumerate(IDS):
        ctx, pg, errs = page(browser, {str(i): 3 for i in range(1, 41)}, '?coins=9999', width=320, tw={k: 1 for k in IDS[:i + 1]}, skin=sk)
        fit = "document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll('.htop,.skb,.ghost,#shopL .act,#shopL .skt')].every(e=>e.scrollWidth<=e.clientWidth+1)"
        h = pg.evaluate(fit)
        pg.click('#skinCard'); pg.wait_for_timeout(400)
        a = pg.evaluate(fit)
        pg.click('#shopS .pri'); pg.wait_for_timeout(400)
        pg.click('[data-lv="40"]'); pg.wait_for_timeout(500)
        ok(f'{sk}: home, shop and level fit at 320px', h and a and pg.evaluate(SKIN) == sk and pg.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        errs_all += errs; ctx.close()

    # browsers without light-dark() (iPhones before iOS 17.5): every color comes out the same as in a new browser
    OLD = "const f=CSS.supports.bind(CSS);CSS.supports=(...a)=>String(a[1]).includes('light-dark')?false:f(...a);"
    COLORS = """()=>[...document.querySelectorAll('body *')].map(e=>{const c=getComputedStyle(e);return [c.color,c.backgroundColor,c.fill,c.boxShadow].join('|')})"""
    for th in ('light', 'dark'):
        got = []
        for old in (False, True):
            ctx = new_context(browser, viewport={'width': 390, 'height': 844})
            if old:
                ctx.add_init_script(OLD)
            st = {'done': {str(i): 3 for i in range(1, 6)}, 'seenHelp': 1, 'tut': 1, 'prog': {}, 'lvv': 4, 'theme': 'dark' if th == 'light' else 'light', 'pid': 'cccccccc-1111-4000-8000-000000000009'}
            ctx.add_init_script(f"localStorage.setItem('lockpuzzle.v1',{json.dumps(json.dumps(st))})")
            pg = ctx.new_page(); pg.goto(BASE); pg.wait_for_timeout(500)
            pg.add_style_tag(content='*,*::before,*::after{transition:none!important;animation:none!important}')
            pg.click('#themeBtn'); pg.wait_for_timeout(300)
            left = pg.evaluate("[...document.querySelectorAll('style')].filter(e=>e.textContent.includes('light-dark(')).length")
            got.append((pg.evaluate(COLORS), left)); ctx.close()
        ok(f'old browsers get the same {th} colors', got[0][0] == got[1][0] and got[0][1] > 0 and got[1][1] == 0, [g[1] for g in got])

    ok('no script errors (themes)', not errs_all, errs_all)
