// Run with node tests/engine.mjs. No game edits or external packages.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
const html = readFileSync(new URL('../rooftop.html', import.meta.url), 'utf8');
const start = html.indexOf('/* Fixed-timestep rooftop runner.');
const end = html.indexOf('\n', html.indexOf('root.RunEngine=RunEngine;', start));
assert(start >= 0 && end > start, 'Check engine boundaries');
const sandbox = {};
runInNewContext(html.slice(start, html.indexOf('\n', end + 1)), sandbox);
const {RunEngine} = sandbox;
const dt = 1 / 120;
function tap(e, action) {
  assert(e.press(action));
  e.release(action);
}
const jumper = new RunEngine();
tap(jumper, 'jump');
jumper.step(dt);
assert.equal(jumper.player.jumps, 1);
assert(jumper.player.vy < 0);
for (let i=0; i<50; i++) jumper.step(dt);
tap(jumper, 'jump');
jumper.step(dt);
assert.equal(jumper.player.jumps, 2);
assert.equal(jumper.player.state, 'flip');
assert(jumper.player.vy < 0);
for (const action of ['slide','dash']) {
  const e = new RunEngine();
  tap(e, action);
  e.step(dt);
  assert.equal(e.player.state, action);
  if (action === 'dash') assert(e.player.vx > e.speed && e.player.dashCD > 0);
}

// Check the base course before collecting any items. Avoid _fill(finishX),
// which trims old roofs as it advances the camera.
function course(seed, version) {
  const e = new RunEngine({mode:'sprint', seed, version});
  assert.equal(e.version, version);
  while (e._nextX !== Infinity && e.roofs.length < 100) e._roof();
  assert.equal(e.roofs.at(-1).kind, 'end');
  if (version === 1) assert.equal(e.shortcuts.length, 0);
  else assert(e.shortcuts.length > 0);
  return JSON.stringify([e.roofs, e.items], (key, v) => key === 'shortcut' ? undefined : v);
}

// White-box policy using geometry, never teleports, alters physics or grants lives.
function race(seed, version, extreme=false) {
  const e = new RunEngine({mode:'sprint', version, extreme, seed});
  let second = -1;
  const acted = new Set();
  for (let frame=0; frame<120*150 && e.status==='playing'; frame++) {
    const p = e.player;
    if (frame === second) tap(e, 'jump');
    if (p.grounded) {
      for (const it of e.items) {
        if (acted.has(it.id) || it.passed || it.taken) continue;
        const t = (it.x + it.w / 2 - p.x) / e.speed;
        if (t <= 0) continue;
        if (it.type === 'gate' && t < .24) tap(e, 'slide');
        else if (it.type === 'barrier' && t < .36) tap(e, 'jump');
        else continue;
        acted.add(it.id);
      }
      const r = p._floor;
      if ((r.kind === 'jump' || r.kind === 'double') && (r.x + r.w - p.x)/e.speed < .17) {
        tap(e, 'jump');
        if (r.kind === 'double') second = frame + 52;
      }
    }
    e.step(dt);
    for (const ev of e.events) assert.notEqual(ev.type, 'save', 'shield rescue: ' + seed);
    e.events.length = 0;
  }
  assert.equal(e.status, 'won', 'seed ' + seed + ' at ' + e.distance + 'm: ' + e.reason);
  assert.equal(e.distance, 1000);
}
const seeds = [...Array(98).keys(), 71148, 20261220, 999999999];
for (const seed of seeds) {
  assert(course(seed, 1) === course(seed, 2), 'course mismatch: ' + seed);
  race(seed,2);
  race(seed,3);
  race(seed,3,true);
}
// Sample high route numbers reproducibly, separately from the original 101.
let rnd=20261220;
const shuffled=Array.from({length:64},()=>{
  rnd=(Math.imul(1664525,rnd)+1013904223)>>>0;
  return rnd%1000000000;
});
for(const seed of shuffled){race(seed,3);race(seed,3,true);}
console.log(JSON.stringify({randomSeed:20261220,randomNormalAndExtreme:shuffled.length,node:process.version, actions:['jump','flip','slide','dash'],
  matchingBaseCourses:seeds.length, sprintV2Wins:seeds.length, sprintV3Wins:seeds.length, extremeV3Wins:seeds.length, shieldRescues:0}));
