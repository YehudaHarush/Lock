"""App files, offline play, and layout on phone and tablet sizes in light and dark."""
from common import BASE, Api, ok, reset_runs, new_context, API

FILES = ['manifest.webmanifest', 'sw.js', 'icon-192.png', 'icon-512.png', 'apple-touch-icon.png',
         'heebo-hebrew.woff2', 'heebo-latin.woff2', 'suez-hebrew.woff2', 'suez-latin.woff2', 'oswald-latin.woff2']
SIZES = [(320, 568), (375, 667), (390, 844), (430, 932), (768, 1024)]


def run(browser):
    API.offline = False; API.delay = 0
    # files and offline
    ctx = new_context(browser)
    pg = ctx.new_page()
    m = pg.request.get(BASE + 'manifest.webmanifest').json()
    ok('manifest is valid', m['display'] == 'standalone' and len(m['icons']) == 3)
    for f in FILES:
        ok('file served: ' + f, pg.request.get(BASE + f).status == 200)
    import re
    cache = re.search(r"lock-(\d+\.\d+\.\d+)'", pg.request.get(BASE + 'sw.js').text()).group(1)
    pg.goto(BASE); pg.wait_for_timeout(300)
    ver = pg.text_content('#ver')
    ok('version on the home screen matches sw.js', ver.startswith('גרסה ' + cache), (ver, cache))
    ok('star total reads left to right (x / 120)', pg.get_attribute('#totStars', 'dir') == 'ltr' and pg.text_content('#totStars').endswith('/ 120'))
    pg.goto(BASE)
    pg.wait_for_function("navigator.serviceWorker.ready.then(()=>true)", timeout=10000)
    pg.wait_for_timeout(1500)
    pg.reload(); pg.wait_for_timeout(800)
    ctx.set_offline(True); pg.reload(); pg.wait_for_timeout(1000)
    ok('opens offline', pg.title() == 'פתח את המנעול' and pg.is_visible('#contBtn'))
    ok('fonts available offline', pg.evaluate("document.fonts.check('600 20px Heebo','שלב') && document.fonts.check('20px \"Suez One\"','שלב') && document.fonts.check('600 20px Oswald','15')"))
    pg.click('[data-lv="1"]'); pg.wait_for_timeout(700)
    ok('tutorial works offline', pg.text_content('#gLv') == 'הדרכה')
    pg.click('#cbSkip'); pg.wait_for_timeout(600)
    ok('levels playable offline', pg.evaluate("document.querySelectorAll('.clue').length") == 6)
    ctx.close()

    # layouts: home and the 7-clue daily puzzle (the tallest screen)
    api = API
    for w, h in SIZES:
        for theme in ['light', 'dark']:
            reset_runs()
            c = new_context(browser, viewport={'width': w, 'height': h}, color_scheme=theme)
            pg = c.new_page(); pg.route('**/rest/v1/rpc/**', api)
            errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(BASE); pg.wait_for_timeout(400)
            ok(f'{w}x{h} {theme}: home has no sideways scroll', pg.evaluate("document.documentElement.scrollWidth") <= w)
            pg.evaluate("const s=JSON.parse(localStorage.getItem('lockpuzzle.v1'));s.seenHelp=1;s.nick='בודק'+Math.random().toString(36).slice(2,6);localStorage.setItem('lockpuzzle.v1',JSON.stringify(s))")
            pg.reload(); pg.wait_for_timeout(400)
            pg.click('.dc'); pg.wait_for_timeout(300); pg.click('#readyS .pri'); pg.wait_for_timeout(1200)
            n = pg.evaluate("document.querySelectorAll('.clue').length")
            keypad = pg.evaluate("document.querySelector('.keys').getBoundingClientRect().bottom<=innerHeight+1")
            header = pg.evaluate("(()=>{const h=document.querySelector('.gh');return h.scrollWidth<=h.clientWidth+1})()")
            wide = pg.evaluate("document.documentElement.scrollWidth") <= w
            ok(f'{w}x{h} {theme}: daily puzzle fits (keypad visible, header fits)', n == 7 and keypad and header and wide, (n, keypad, header, wide))
            ok(f'{w}x{h} {theme}: no script errors', not errs, errs)
            c.close()
    reset_runs()
