"""Runs every test. Exits with 1 if anything fails.

Needs: Python with playwright and psycopg, Chromium for Playwright, Node, and a Postgres
with tests/setup.sql, db/schema.sql and tests/fixtures.sql loaded (see .github/workflows/tests.yml).
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

import common
import test_app
import test_backup
import test_coins
import test_daily
import test_gameplay
import test_players
import test_sound
import test_themes
import test_tutorial
import test_ui
import test_vaults

ROOT = os.path.dirname(common.HERE)


def wait_past_midnight():
    """The daily puzzle changes at midnight Israel time. If a run would cross it, wait it out."""
    now = datetime.now(ZoneInfo('Asia/Jerusalem'))
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=20, microsecond=0)
    left = (nxt - now).total_seconds()
    if left < 300:
        print(f'Waiting {int(left)}s for midnight in Israel so the daily puzzle stays the same during the run', flush=True)
        time.sleep(left)


def main():
    if subprocess.run(['node', os.path.join(common.HERE, 'engine.js')]).returncode != 0:
        print('\nEngine checks failed')
        return 1

    wait_past_midnight()
    server = subprocess.Popen([sys.executable, '-m', 'http.server', '8765'], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, suite in [('Gameplay', test_gameplay), ('Daily puzzle', test_daily), ('App and layout', test_app), ('Players', test_players), ('Recovery code offer', test_backup), ('Tutorial', test_tutorial), ('Theme, home and bug reports', test_ui), ('Vaults', test_vaults), ('Coins', test_coins), ('Themes', test_themes), ('Sounds', test_sound)]:
                print(f'\n=== {name} ===', flush=True)
                try:
                    suite.run(browser)
                except Exception as e:
                    common.ok(f'{name} finished without crashing', False, repr(e)[:1200])
            browser.close()
    finally:
        server.terminate()

    bad = common.failures()
    print(f'\n{len(common.results) - len(bad)} / {len(common.results)} passed')
    for n in bad:
        print('  FAILED:', n)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
