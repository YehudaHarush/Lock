"""Shared helpers for the browser tests.

The game's Supabase calls are routed to a local Postgres that has db/schema.sql loaded,
so the real SQL functions run without touching the live project.
"""
import json
import os
import time

import psycopg
from psycopg.types.json import Jsonb

BASE = os.environ.get('BASE_URL', 'http://localhost:8765/')
DSN = os.environ.get('DB_DSN', 'host=localhost dbname=postgres user=postgres password=postgres')
KEY = 'sb_publishable_u5MFLaetJ2O5FT3l3DbnRA_AkJYGssZ'
HERE = os.path.dirname(os.path.abspath(__file__))

results = []


def ok(name, cond, info=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + (f' | {info}' if info != '' else ''), flush=True)


def answers():
    with open(os.path.join(HERE, '.answers.json')) as f:
        return {int(k): v for k, v in json.load(f).items()}


def db():
    return psycopg.connect(DSN, autocommit=True)


def reset_runs():
    with db() as c:
        c.execute('truncate public.daily_runs')


class Api:
    """Plays the role of Supabase's REST API for page.route()."""

    def __init__(self):
        self.offline = False
        self.delay = 0      # seconds of fake network latency
        self.calls = {}     # how many times each function was called

    def __call__(self, route):
        if self.offline:
            return route.abort()
        req = route.request
        fn = req.url.split('/rpc/')[1].split('?')[0]
        self.calls[fn] = self.calls.get(fn, 0) + 1
        if self.delay:
            time.sleep(self.delay)
        args = json.loads(req.post_data or '{}')
        # The game must send the key on the apikey header only (publishable keys are not JWTs)
        if req.headers.get('apikey') != KEY or 'authorization' in req.headers:
            return route.fulfill(status=401, body='bad key header')
        try:
            with db() as c:
                c.execute('set role anon')
                named = ','.join(f'{k}=>%s' for k in args)
                vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in args.values()]  # JSON bodies -> jsonb, like PostgREST
                res = c.execute(f'select public.{fn}({named})', vals).fetchone()[0]
            route.fulfill(status=200, content_type='application/json', body=json.dumps(res))
        except Exception as e:  # mirror PostgREST's error shape
            route.fulfill(status=400, content_type='application/json',
                          body=json.dumps({'message': str(e).split('\n')[0]}))


def key(pg, d):
    pg.click(f'#keys [data-act=key][data-d="{d}"]')


def slots(pg):
    return pg.evaluate("[...document.querySelectorAll('#slots .s')].map(s=>s.textContent).join('')")


def saved(pg):
    return pg.evaluate("JSON.parse(localStorage.getItem('lockpuzzle.v1'))")


def failures():
    return [n for n, c in results if not c]


API = Api()


def new_context(browser, **kw):
    """A browser context whose Supabase calls go to the local test database.
    Nothing a test does can reach the real project."""
    ctx = browser.new_context(**kw)
    ctx.route('**/rest/v1/rpc/**', API)
    ctx.route(lambda url: 'supabase.co' in url and '/rest/v1/rpc/' not in url, lambda r: r.abort())
    return ctx
