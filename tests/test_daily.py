"""Daily puzzle against the real SQL functions: start, wrong guess, hint, resume, win, leaderboard, permissions."""
import os
from common import BASE, Api, db, key, ok, reset_runs, slots, new_context, API

SHARE_MOCK = """void(Object.defineProperty(navigator,'canShare',{value:()=>true,configurable:true}),
Object.defineProperty(navigator,'share',{value:async o=>{const f=o.files[0];const u=await new Promise(r=>{const fr=new FileReader();fr.onload=()=>r(fr.result);fr.readAsDataURL(f)});
window.__shared={n:o.files.length,type:f.type,name:f.name,size:f.size,text:o.text,img:u}},configurable:true}))"""


def run_row(pid):
    with db() as c:
        x = c.execute("select row_to_json(r) from daily_runs r where day=il_today() and player_id=%s", (pid,)).fetchone()
    return x[0] if x else None


def run(browser):
    reset_runs()
    with db() as c:
        secret, clues = c.execute("select secret, clues from daily_puzzles where day=il_today()").fetchone()
    api = API
    errs = []

    # ---------- player A ----------
    ca = new_context(browser, viewport={'width': 390, 'height': 844})
    pa = ca.new_page(); pa.on('pageerror', lambda e: errs.append(str(e)))
    pa.route('**/rest/v1/rpc/**', api)
    pa.goto(BASE); pa.wait_for_timeout(500)
    pid_a = pa.evaluate("JSON.parse(localStorage.getItem('lockpuzzle.v1')).pid")

    pa.click('.dc'); pa.wait_for_timeout(400)
    ok('nickname asked first', 'off' not in pa.get_attribute('#nickS', 'class'))
    pa.fill('#nickIn', 'א'); pa.click('[data-act=savenick]')
    ok('one-letter nickname rejected', 'off' not in pa.get_attribute('#nickS', 'class'))
    pa.fill('#nickIn', '  יהודה  '); pa.keyboard.press('Enter'); pa.wait_for_timeout(500)
    ok('"ready?" screen before the clock starts', 'off' not in pa.get_attribute('#readyS', 'class'))
    pa.wait_for_timeout(500)
    ok('ready screen shows the rules from the server', '+30' in pa.text_content('#rHint') and 'רמז אחד' in pa.text_content('#rHint') and '+20' in pa.text_content('#rWrong'),
       (pa.text_content('#rHint'), pa.text_content('#rWrong')))
    ok('nothing stored on the server before "start"', run_row(pid_a) is None)
    pa.click('#readyS .sec'); pa.wait_for_timeout(300)
    ok('"not now" goes back without starting', run_row(pid_a) is None and pa.text_content('#dailyGo') == 'שחק')

    pa.click('.dc'); pa.wait_for_timeout(300); pa.click('[data-act=godaily]'); pa.wait_for_timeout(1200)
    r = run_row(pid_a)
    ok('run created on the server with trimmed nickname', r and r['nickname'] == 'יהודה')
    ok("run saved with today's rules", r and (r['max_hints'], r['hint_pen_ms'], r['wrong_pen_ms']) == (1, 30000, 20000), r)
    shown = pa.evaluate("[...document.querySelectorAll('.clue')].map(c=>[...c.querySelectorAll('.t')].map(t=>t.textContent).join(''))")
    ok('clues on screen match the server', shown == [k['g'] for k in clues], shown)
    ok('daily code has 4 slots', pa.evaluate("document.querySelectorAll('#slots .s').length") == 4)

    wrong = next(g for g in ['0123', '4567', '8901', '2345'] if g != secret)
    for d in wrong:
        key(pa, d)
    pa.wait_for_timeout(1300)
    ok('wrong guess counted on the server', run_row(pid_a)['wrong'] == 1)
    pa.click('#hintBtn'); pa.wait_for_timeout(800)
    r = run_row(pid_a)
    elim = r['elims'][0] if r['elims'] else -1
    burned_js = f"document.querySelector('.k[data-d=\"{elim}\"]').classList.contains('m3')"
    ok('hint rules out a digit on the server', len(r['elims']) == 1 and str(elim) not in secret, (r['elims'], secret))
    ok('ruled-out digit shown on the keypad', pa.evaluate(burned_js))
    pa.click('#hintBtn'); pa.wait_for_timeout(800)
    ok('second hint refused by the server', len(run_row(pid_a)['elims']) == 1)

    pa.click('.gh [data-act=home]'); pa.wait_for_timeout(600)
    ok('home shows "continue"', pa.text_content('#dailyGo') == 'המשך')
    pa.reload(); pa.wait_for_timeout(700)
    ok('"continue" survives a reload (same player)', pa.text_content('#dailyGo') == 'המשך'
       and pa.evaluate("JSON.parse(localStorage.getItem('lockpuzzle.v1')).pid") == pid_a)
    # slow network: repeated taps must not open the puzzle twice
    api.delay = 1.5; api.calls.clear()
    pa.evaluate("window.__busy=false;new MutationObserver(()=>{if(document.querySelector('.dc').classList.contains('busy'))window.__busy=true}).observe(document.querySelector('.dc'),{attributes:true})")
    pa.evaluate("const c=document.querySelector('.dc');c.click();c.click();c.click()")
    pa.wait_for_timeout(2600); api.delay = 0
    ok('loading spinner shows while opening', pa.evaluate("window.__busy"))
    ok('repeated taps send one request', api.calls.get('daily_start') == 1, api.calls)
    ok('spinner gone once open', not pa.evaluate("document.querySelector('.dc').classList.contains('busy')"))
    ok('"continue" skips the ready screen', 'off' in pa.get_attribute('#readyS', 'class') and pa.text_content('#gLv') == 'חידה יומית')
    ok('ruled-out digit kept after reload', pa.evaluate(burned_js))
    ok('server clock still running', pa.text_content('#gClock') >= '0:03', pa.text_content('#gClock'))

    for d in secret:
        key(pa, d)
    pa.wait_for_timeout(1800)
    ok('win shows rank 1 of 1', 'מקום 1 מתוך 1' in pa.inner_text('#winStars'), pa.inner_text('#winStars'))
    ok('penalty time shown', 'ניקוד עם קנסות' in pa.text_content('#winStat'), pa.text_content('#winStat'))
    ok('lock shows the code', pa.evaluate("[...document.querySelectorAll('#winLock .wd')].map(t=>t.textContent).join('')") == secret)
    ok('win screen has a share button for the daily', pa.evaluate("getComputedStyle(document.getElementById('shareBtn')).display!=='none'"))
    pa.evaluate(SHARE_MOCK); pa.click('#shareBtn'); pa.wait_for_function('window.__shared', timeout=8000)
    sh = pa.evaluate('window.__shared')
    ok('share sends one JPEG picture', sh['n'] == 1 and sh['type'] == 'image/jpeg' and sh['name'].startswith('lock-') and sh['size'] > 30000, {k: sh[k] for k in ('n', 'type', 'name', 'size')})
    ok('share text has the name, time, rank and link', all(t in sh['text'] for t in ('פתח את המנעול', 'מקום 1 מתוך 1', 'https://yehudaharush.github.io/Lock/')) and secret not in sh['text'], sh['text'])
    ok('no streak line after one day', 'ברצף' not in sh['text'])
    import base64; open(os.path.join(os.environ.get('TMPDIR', '/tmp'), 'share-test.jpg'), 'wb').write(base64.b64decode(sh['img'].split(',')[1]))
    pa.click('#nextBtn'); pa.wait_for_timeout(900)
    ok('leaderboard opens from the win screen', 'יהודה' in pa.inner_text('#bList'))
    ok('leaderboard explains the current scoring rules', '20 שניות' in pa.text_content('#bRule') and '30 שניות' in pa.text_content('#bRule'), pa.text_content('#bRule'))
    ok('your own row is marked (אני)', '(אני)' in pa.inner_text('#bList'))
    ok('board has a share button once you solved today', pa.evaluate("getComputedStyle(document.getElementById('bShare')).display!=='none'"))
    with db() as c:
        for back in (1, 2):
            c.execute("insert into daily_runs(day,player_id,nickname,started_at,finished_at) values (il_today()-%s,%s,'יהודה',now()-make_interval(days=>%s),now()-make_interval(days=>%s)+interval '2 min')", (back, pid_a, back, back))
    pa.goto(BASE); pa.wait_for_timeout(1000); pa.evaluate(SHARE_MOCK)
    pa.click('.dc'); pa.wait_for_timeout(1200); pa.click('#bShare'); pa.wait_for_function('window.__shared', timeout=8000)
    ok('three days in a row show in the share text', '3 ימים ברצף' in pa.evaluate('window.__shared.text'), pa.evaluate('window.__shared.text'))
    with db() as c:
        c.execute("delete from daily_runs where player_id=%s and day<il_today()", (pid_a,))
    pa.keyboard.press('Escape'); pa.wait_for_timeout(400)

    # ---------- player B: same nickname ----------
    cb = new_context(browser, viewport={'width': 390, 'height': 844})
    pb = cb.new_page(); pb.on('pageerror', lambda e: errs.append(str(e)))
    pb.route('**/rest/v1/rpc/**', api)
    pb.goto(BASE); pb.wait_for_timeout(500)
    pb.click('.dc'); pb.wait_for_timeout(300); pb.fill('#nickIn', 'יהודה'); pb.click('[data-act=savenick]'); pb.wait_for_timeout(800)
    ok('taken nickname asks for another right away', 'off' not in pb.get_attribute('#nickS', 'class') and 'תפוס' in pb.text_content('#nickMsg')
       and 'off' in pb.get_attribute('#readyS', 'class'))
    pb.fill('#nickIn', '<img src=x onerror=alert(1)>'); pb.click('[data-act=savenick]'); pb.wait_for_timeout(800)
    ok('a free name goes on to the rules', 'off' not in pb.get_attribute('#readyS', 'class'))
    pb.click('[data-act=godaily]'); pb.wait_for_timeout(1200)
    ok('retry opens the puzzle', pb.text_content('#gLv') == 'חידה יומית')
    for d in secret:
        key(pb, d)
    pb.wait_for_timeout(1800)
    ok('clean solve ranks 1 of 2', 'מקום 1 מתוך 2' in pb.inner_text('#winStars'), pb.inner_text('#winStars'))
    pb.click('#nextBtn'); pb.wait_for_timeout(900)
    ok('names are shown as text, not HTML', pb.evaluate("!document.querySelector('#bList img')") and '<img' in pb.inner_text('#bList'))
    ok('player count line', pb.text_content('#bSub') == '2 שיחקו היום · 2 פתרו', pb.text_content('#bSub'))
    with pb.expect_download() as dl:
        pb.click('#bShare')
    ok('without a share sheet the picture downloads', dl.value.suggested_filename.startswith('lock-') and dl.value.suggested_filename.endswith('.jpg'), dl.value.suggested_filename)

    # ---------- player A again ----------
    pa.goto(BASE); pa.wait_for_timeout(1400)
    ok('home card shows the updated rank', pa.text_content('#dailyGo') == 'הטבלה' and 'מקום 2' in pa.text_content('#dSub'), pa.text_content('#dSub'))
    pa.click('.dc'); pa.wait_for_timeout(1000)
    ok('a finished player gets the board, not a second try', 'off' not in pa.get_attribute('#boardS', 'class') and run_row(pid_a)['wrong'] == 1)
    pa.click('#boardS [data-act=editnick]'); pa.wait_for_timeout(300)
    ok('change nickname is prefilled', pa.input_value('#nickIn') == 'יהודה')

    # ---------- direct database access as the public key ----------
    with db() as c:
        c.execute('set role anon')
        for q, name in [("select * from daily_settings", 'read the settings table'),
                        ("select * from daily_puzzles", 'read the answers table'),
                        ("select * from daily_runs", 'read the runs table'),
                        ("update daily_runs set wrong=0", 'edit runs'),
                        ("select public.run_state(null,null)", 'call an internal helper')]:
            try:
                c.execute(q); ok('public key blocked: ' + name, False)
            except Exception as e:
                ok('public key blocked: ' + name, 'permission denied' in str(e))

    # ---------- a run that started before the update (old rules, old-style hint) ----------
    old_pid = 'dddddddd-0000-4000-8000-000000000001'
    with db() as c:
        c.execute("insert into players(player_id,nickname) values (%s,'ותיק')", (old_pid,))
        c.execute("insert into daily_runs(day,player_id,nickname,started_at,hints,max_hints,hint_pen_ms,wrong_pen_ms) values (il_today(),%s,'ותיק',now()-interval '1 min','{1}',3,30000,10000)", (old_pid,))
    co = new_context(browser, viewport={'width': 390, 'height': 844})
    co.add_init_script("localStorage.setItem('lockpuzzle.v1',JSON.stringify({done:{},cur:1,seenHelp:1,prog:{},lvv:2,pid:'" + old_pid + "',nick:'ותיק'}))")
    po = co.new_page(); po.on('pageerror', lambda e: errs.append(str(e))); po.route('**/rest/v1/rpc/**', api)
    po.goto(BASE); po.wait_for_timeout(400); po.click('.dc'); po.wait_for_timeout(300)
    if 'off' not in po.get_attribute('#readyS', 'class'):
        po.click('[data-act=godaily]')
    po.wait_for_timeout(1200)
    ok('old run: revealed digit still shown', po.evaluate("document.querySelector('#slots .s.h')?.textContent") == secret[1])
    ok('old run: keeps its own hint allowance', po.text_content('#hintN') == '2', po.text_content('#hintN'))
    co.close()

    # ---------- offline ----------
    cc = new_context(browser, viewport={'width': 390, 'height': 844})
    pc = cc.new_page(); pc.route('**/rest/v1/rpc/**', api)
    pc.goto(BASE); pc.wait_for_timeout(400); api.offline = True
    pc.click('.dc'); pc.fill('#nickIn', 'מאיה'); pc.click('[data-act=savenick]'); pc.wait_for_timeout(300)
    pc.click('[data-act=godaily]'); pc.wait_for_timeout(800)
    ok('offline: message shown, stays on home', 'אין חיבור' in pc.text_content('#toast') and pc.evaluate("document.getElementById('home').className") == 'scr')

    api.offline = False
    ok('no script errors (daily)', not errs, errs)
    for c in (ca, cb, cc):
        c.close()
    reset_runs()
