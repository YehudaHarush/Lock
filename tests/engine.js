// Checks the puzzle generator in index.html and writes level answers for the browser tests.
// Usage: node tests/engine.js
const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const start = html.indexOf('//ENGINE-START'), end = html.indexOf('//ENGINE-END');
if (start < 0 || end < 0) { console.error('FAIL engine markers not found in index.html'); process.exit(1); }
const api = new Function(html.slice(start, end) + '\nreturn {build, levelData, tierOf, solCount, fits, TIERS};')();
const { build, levelData, tierOf, solCount, fits, TIERS } = api;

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
ok('level 1 is the classic puzzle (042)', levelData(1).s.join('') === '042');

// Random challenges
bad = 0; let slow = 0;
for (let i = 0; i < 300; i++) {
  const t0 = Date.now(), d = build(TIERS[3], i * 7919 + 3), ms = Date.now() - t0;
  if (!d || solCount(4, d.clues) !== 1 || !fits(d.s, d.clues) || d.clues.some(k => k.b + k.c === 0)) bad++;
  if (ms > 500) slow++;
}
ok('300 random challenges have exactly one solution', bad === 0, bad);
ok('random challenges generate quickly', slow === 0, slow);

// Answers for the gameplay test
const answers = {};
for (const lv of [1, 2, 15, 40]) answers[lv] = levelData(lv).s.join('');
fs.writeFileSync(path.join(__dirname, '.answers.json'), JSON.stringify(answers));

console.log(`\nENGINE ${fails ? 'FAILED' : 'OK'}`);
process.exit(fails ? 1 : 0);
