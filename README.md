# Unlock the Lock 🔒

A minimal logic-puzzle game for mobile, in Hebrew. Each puzzle shows a few guesses at a secret code, with a clue for each one. Work out the code and open the lock.

**Play:** https://yehudaharush.github.io/Lock/

![Screens from the game: level map, a puzzle in progress, an unlocked lock, and the daily leaderboard](screenshots.jpg)

<sub>Screenshots use sample progress and leaderboard data.</sub>

The look is a brass combination lock on bottle-green enamel: you dial the code in on number wheels, digits sit on engraved plates, and the lock opens when you solve it. In the clues, gold means a right digit in the right place and turquoise means a right digit in the wrong place.

## Features

- **40 levels** in four tiers: Easy and Medium (3-digit codes), then Hard and Expert (4-digit codes). Within each tier, levels get harder as you go. Level 1 is a gentle opener, and the classic riddle (042) is level 5.
- **Vaults**: the home screen is a map of the tiers. Each tier is a vault that opens once you have enough stars (Medium 15, Hard 35, Expert 60), with a bar showing how many more you need. A new tier is one row in `TIERS` (with its `need`) and one row in `ORDER`.
- **Random challenge**: a new Expert puzzle every time
- **Daily puzzle**: everyone gets the same puzzle each day, with a shared leaderboard
- **One hint per level**: it rules out a digit that isn't in the code, for good (it can't be undone, even by resetting the level)
- **Stars** from 1 to 3, based on the hint and wrong attempts. Replay any level to improve your score.
- **Tutorial**: a short guided puzzle that teaches marking digits and solving, step by step. New players get it before level 1; others can open it from the home screen or the help sheet
- **Digit marking**: tap a digit once to mark it as "not in the code", twice for "in the code"
- **Profile** (top of the home screen): a nickname that is yours alone, daily stats (solved, wins, streaks, times), and a recovery code to move your progress to another device. Stars are saved on the server too.
- **Installable PWA**: full screen, home-screen icon, works offline (the daily puzzle needs a connection)
- **Themes bought with stars**: Neon (10), Bank Vault (20), Antique (30) and Royal (40) change the lock, background and colors, each in light and dark. Buying lowers only the balance left to spend; vaults keep counting every star earned. Purchases are saved on the device. After restoring on a new device the stars are all there to spend again.
- Light and dark modes

## How the puzzles are generated

Puzzles are generated in the browser, and every one has exactly one solution:

1. Pick a random secret code (all digits are different).
2. Add random guesses one at a time, scoring each against the secret ("in place" or "wrong place").
3. Brute-force check every possible code (720 or 5,040), and stop when only one fits all the clues.
4. On harder tiers, remove any clue the puzzle can still be solved without.

To order levels within a tier, a grader solves each puzzle the way a person would: first what each clue rules out alone, then what pairs of clues rule out, and only then all clues together. Puzzles that need more of the later steps count as harder.

A seeded random generator makes this deterministic, so a given level number always produces the same puzzle. Daily puzzles are generated ahead of time with secret random seeds and stored on the server, so they can't be reproduced from the public code.

## Daily puzzle backend (Supabase)

`db/schema.sql` creates the following:

- `daily_puzzles`: each day's clues and answer, locked with RLS and readable only by the functions below
- `daily_runs`: one attempt per player per day, timed on the server; `player_id` references `players` with `on delete cascade`
- `players`: one row per player: nickname (unique), saved stars, and a hash of the recovery code
- `daily_settings`: the current rules (hints allowed, hint and wrong-guess penalties), one row you can update
- RPC functions: `daily_start`, `daily_check`, `daily_hint`, `daily_board`, `daily_rules`, `player_profile`, `player_rename`, `player_code`, `player_restore`, `progress_save`, `progress_reset`

The clues are sent only once the timer starts. Guesses are checked on the server, and the server keeps the time. Score = time + penalties. Each run keeps the rules it started with, so changing the rules never changes older days. Current rules: one hint (+30 s), +20 s per wrong guess.

Database changes for a live project are in `db/migrations/`; `db/schema.sql` is the full schema for a new project.

To set it up, run `db/schema.sql` once in the Supabase SQL Editor, then insert the daily puzzles. The puzzles (with their answers) are kept in a private file, not in this repo. The project URL and the publishable key are set at the top of the daily section in `index.html`.

> Daily puzzles are pre-generated through 2028-12-10. Generate and insert more before then.

## Files

| File                                 | Purpose                                                            |
| ------------------------------------ | ------------------------------------------------------------------ |
| `index.html`                         | The whole game (HTML, CSS, JS)                                     |
| `sw.js`                              | Service worker for offline play                                    |
| `manifest.webmanifest`               | PWA manifest                                                       |
| `icon-*.png`, `apple-touch-icon.png` | App icons                                                          |
| `heebo-*`, `suez-*`, `oswald-*.woff2` | Fonts (Heebo, Suez One, Oswald; SIL Open Font License), self-hosted |
| `db/schema.sql`                      | Full Supabase schema for a new project (no puzzles)                |
| `db/migrations/`                     | Changes to run on the live database, in order                      |
| `tests/`                             | Automated tests (see below)                                        |
| `.github/workflows/test.yml`         | Runs the tests on GitHub                                           |

## Tests

The tests play the game in a real browser (Playwright with Chromium) against a local Postgres loaded with the same schema, so they never touch the live Supabase project. They cover gameplay, the tutorial, the daily puzzle, layout on small screens, and players (profile, nickname, recovery code, saved stars). A separate check makes sure every level has exactly one solution and that each tier gets harder in order.

They run automatically on every pull request to `main`, and by hand from the Actions tab. To run them locally:

```sh
psql -f tests/setup.sql -f db/schema.sql -f tests/fixtures.sql   # into an empty database
DB_DSN="host=localhost dbname=<db> user=postgres password=<pw>" python3 tests/run_all.py
```

## Workflow

Changes go to the `dev` branch first and can be tried at the [dev preview](https://raw.githack.com/yehudaharush/Lock/dev/index.html), which shows a "גרסת בדיקה" label. Add `?stars=60` to a test copy's address to get stars to spend in the theme shop (ignored on the live site). They reach the live site only through a pull request to `main`. The version number is shown at the bottom of the home screen.

Built with plain HTML, CSS and JavaScript: no frameworks, no build step.
