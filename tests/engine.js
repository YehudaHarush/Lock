// Checks the puzzle generator in index.html and writes level answers for the browser tests.
// Usage: node tests/engine.js
const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const start = html.indexOf('//ENGINE-START'), end = html.indexOf('//ENGINE-END');
if (start < 0 || end < 0) { console.error('FAIL engine markers not found in index.html'); process.exit(1); }
const api = new Function(html.slice(start, end) + '\nreturn {build, levelData, tierOf, solCount, fits, TIERS, grade, ORDER, rawLevel, PINNED};')();
const { build, levelData, tierOf, solCount, fits, TIERS, grade, ORDER, rawLevel, PINNED } = api;

let fails = 0;
const ok = (name, cond, info = '') => { console.log((cond ? 'PASS ' : 'FAIL ') + name + (info !== '' ? ' | ' + info : '')); if (!cond) fails++; };
const distinct = a => new Set(a).size === a.length;

// 40 levels: one solution, distinct digits, clue count inside the tier's range
let bad = 0, range = 0;
for (let lv = 1; lv <= 40; lv++) {
  const d = levelData(lv), t = tierOf(lv), n = d.s.length;
  if (n !== t.len || !distinct(d.s) || solCount(n, d.clues) !== 1 || !fits(d.s, d.clues)) bad++;
  if (d.clues.some(k => k.g.length !== n || !distinct(k.g))) bad++;
  if (lv > 1 && (d.clues.length < t.minC || d.clues.length > t.maxC)) range++;
}
ok('40 levels have exactly one solution', bad === 0, bad);
ok('40 levels have clue counts in range', range === 0, range);
ok('levels are deterministic', JSON.stringify(levelData(23)) === JSON.stringify(levelData(23)));
ok('the classic puzzle (042) is level 5', levelData(5).s.join('') === '042');
const zeroClues = d => d.clues.filter(k => k.b + k.c === 0).length;
ok('level 1 is a gentle opener (mostly "no correct digits" clues)', zeroClues(levelData(1)) >= 4, zeroClues(levelData(1)));

// Levels are ordered easiest to hardest inside each tier (the hand-placed slots in PINNED aside)
const scores = [];
for (let lv = 1; lv <= 40; lv++) scores.push(PINNED[lv] ? null : grade(levelData(lv)).score);
let rising = true;
for (let t = 0; t < 4; t++) { let prev = -1; for (let i = 0; i < 10; i++) { const v = scores[t * 10 + i]; if (v === null) continue; if (v < prev) rising = false; prev = v; } }
ok('difficulty rises within each tier', rising, scores.join(','));
const expected = [];
for (let t = 0; t < 4; t++) {
  const ids = [...Array(10)].map((_, i) => t * 10 + i + 1);
  const pinned = Object.entries(PINNED).filter(([lv]) => Math.floor((lv - 1) / 10) === t);
  const g = ids.filter(src => !pinned.some(([, s]) => s === src)).map(src => ({ src, s: grade(rawLevel(src)).score }));
  g.sort((a, b) => a.s - b.s || a.src - b.src);
  const row = g.map(x => x.src);
  for (const [lv, src] of pinned.sort((a, b) => a[0] - b[0])) row.splice((lv - 1) % 10, 0, src);
  expected.push(row);
}
ok('ORDER matches the grader (recompute ORDER if this fails)', JSON.stringify(expected) === JSON.stringify(ORDER), JSON.stringify(expected));
const flat = ORDER.flat();
ok('every puzzle appears exactly once', new Set(flat).size === 40 && flat.every((s, i) => Math.floor((s - 1) / 10) === Math.floor(i / 10)));

// Random challenges
bad = 0; let slow = 0;
for (let i = 0; i < 300; i++) {
  const t = TIERS[i % 4], t0 = Date.now(), d = build(t, i * 7919 + 3), ms = Date.now() - t0;
  if (!d || solCount(t.len, d.clues) !== 1 || !fits(d.s, d.clues) || (t.zero < 0 && d.clues.some(k => k.b + k.c === 0))) bad++;
  if (ms > 500) slow++;
}
ok('300 random challenges have exactly one solution', bad === 0, bad);
ok('random challenges generate quickly', slow === 0, slow);

// Answers for the gameplay test
const answers = {};
for (const lv of [1, 2, 3, 4, 5, 10, 15, 40]) answers[lv] = levelData(lv).s.join('');
fs.writeFileSync(path.join(__dirname, '.answers.json'), JSON.stringify(answers));

console.log(`\nENGINE ${fails ? 'FAILED' : 'OK'}`);
process.exit(fails ? 1 : 0);
