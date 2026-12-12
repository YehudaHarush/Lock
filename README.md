# Unlock the Lock 🔒

A minimal logic-puzzle game for mobile, in Hebrew. Each puzzle shows a few guesses at a secret code, with a clue for each one. Work out the code and open the lock.

**Play:** https://yehudaharush.github.io/Lock/

![Screens from the game: level map, a puzzle in progress, an unlocked lock, and the daily leaderboard](screenshots.jpg)

<sub>Screenshots use sample progress and leaderboard data.</sub>

## Features

- **40 levels** in four tiers: Easy and Medium (3-digit codes), then Hard and Expert (4-digit codes)
- **Random challenge**: a new Expert puzzle every time
- **Daily puzzle**: everyone gets the same puzzle each day, with a shared leaderboard
- **One hint per level**: it rules out a digit that isn't in the code, for good (it can't be undone, even by resetting the level)
- **Stars** from 1 to 3, based on the hint and wrong attempts. Replay any level to improve your score.
- **Digit marking**: tap a digit to mark it as "not in the code" or "in the code"
- **Profile**: a nickname that is yours alone, daily stats (solved, wins, streaks, times), and a recovery code to move your progress to another device
- **Installable PWA**: full screen, home-screen icon, works offline (the daily puzzle needs a connection)
- Light and dark themes

## How the puzzles are generated

Puzzles are generated in the browser, and every one has exactly one solution:

1. Pick a random secret code (all digits are different).
2. Add random guesses one at a time, scoring each against the secret ("in place" or "wrong place").
3. Brute-force check every possible code (720 or 5,040), and stop when only one fits all the clues.
4. On harder tiers, remove any clue the puzzle can still be solved without.

A seeded random generator makes this deterministic, so a given level number always produces the same puzzle. Daily puzzles are generated ahead of time with secret random seeds and stored on the server, so they can't be reproduced from the public code.

## Daily puzzle backend (Supabase)

`schema.sql` creates the following:

- `daily_puzzles`: each day's clues and answer, locked with RLS and readable only by the functions below
- `daily_runs`: one attempt per player per day, timed on the server; `player_id` references `players` with `on delete cascade`
- `players`: one row per player: nickname (unique), saved stars, and a hash of the recovery code
- `daily_settings`: the current rules (hints allowed, hint and wrong-guess penalties), one row you can update
- RPC functions: `daily_start`, `daily_check`, `daily_hint`, `daily_board`, `daily_rules`, `player_profile`, `player_rename`, `player_code`, `player_restore`, `progress_save`, `progress_reset`

The clues are sent only once the timer starts. Guesses are checked on the server, and the server keeps the time. Score = time + penalties. Each run keeps the rules it started with, so changing the rules never changes older days. Current rules: one hint (+30 s), +20 s per wrong guess.

Database changes for a live project are in `db/migrations/`; `db/schema.sql` is the full schema for a new project.

To set it up, run `schema.sql` once in the Supabase SQL Editor. The project URL and the publishable key are set at the top of the daily section in `index.html`.

> Daily puzzles are pre-generated through 2028-12-10. Generate and insert more before then.

## Files

| File                                 | Purpose                                                            |
| ------------------------------------ | ------------------------------------------------------------------ |
| `index.html`                         | The whole game (HTML, CSS, JS)                                     |
| `sw.js`                              | Service worker for offline play                                    |
| `manifest.webmanifest`               | PWA manifest                                                       |
| `icon-*.png`, `apple-touch-icon.png` | App icons                                                          |
| `rubik-*.woff2`                      | Rubik font, self-hosted                                            |
| `schema.sql`                         | Supabase schema and daily puzzles (keep it out of the public repo) |

Built with plain HTML, CSS and JavaScript: no frameworks, no build step.
