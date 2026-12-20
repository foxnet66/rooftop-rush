// No player, terrain, clock or obstacle edits in these 120 Hz input traces.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {runInNewContext} from 'node:vm';
const html=readFileSync(new URL('../rooftop.html',import.meta.url),'utf8');
const start=html.indexOf('/* Fixed-timestep rooftop runner.');
const end=html.indexOf('\n',html.indexOf('root.RunEngine=RunEngine;',start));
assert(start>=0 && end>start);
const sandbox={};
runInNewContext(html.slice(start,html.indexOf('\n',end+1)),sandbox);
const {RunEngine}=sandbox;
const seen=new Set();
function run(schedule,frames,options={}) {
  const e=new RunEngine({seed:71148,version:3,...options});
  assert.equal(e.version,3);
  for(let f=0;f<frames;f++) {
    const cmd=schedule[f];
    if(cmd) {
      for(const action of cmd.split(' ')) {
        const key=action.replace(/^[+-]/,'');
        if(!action.startsWith('-')) assert(e.press(key),'input rejected at '+f);
        if(!action.startsWith('+')) e.release(key);
      }
    }
    const before=e.trickScore;
    e.step(1/120);
    for(const ev of e.events) if(ev.type==='trick') {
      assert(e.trickScore>before);
      assert.equal(e.player.trick,ev.value);
      assert.equal(e.player.trickT,0);
      seen.add(ev.value);
    }
    e.events.length=0;
    if(e.status!=='playing') break;
  }
  return e;
}
const approach={263:'jump',584:'jump',761:'slide',903:'jump',1051:'jump',1209:'jump'};
const wall=run({...approach,1791:'+jump',2087:'-jump +jump',2097:'+dash',2154:'-jump jump'},2240);
assert.equal(wall.status,'playing');
assert.equal(wall.player._last.id,7);
run({...approach,1490:'jump'},1510);
run({90:'+jump'},500);
run({212:'+jump'},400);
run({221:'+jump'},400);
run({269:'+jump'},380);
run({90:'+jump',125:'slide',135:'-jump jump'},170);
run({255:'jump',430:'dash'},470);
run({60:'jump',108:'jump'},130);
const ids='wallKick longJump precision catHang oneHand kong frontFlip backFlip lowPass balance wallChain springBoost edgeSave fastDrop flow'.split(' ');
assert.deepEqual([...seen].sort(),ids.sort());
assert(run({0:'+jump'},45).player.y<run({0:'jump'},45).player.y);
assert(run({},120,{extreme:true}).distance>1.2*run({},120).distance);
assert.equal(run({},500,{mode:'practice'}).status,'playing');
assert.equal(run({},500,{mode:'practice',noDamage:true}).status,'dead');
// Pick up the guaranteed shield at roof 5, then miss the gap.
const shield={...approach,1592:'jump',1640:'jump'};
const normal=run(shield,1920);
const flawless=run(shield,1920,{noDamage:true});
assert.equal(normal.status,"playing");
assert.equal(flawless.status,"dead");
assert.equal(flawless.player.shield,1);
console.log(JSON.stringify({seed:71148,actions:ids,extreme:true,noDamage:true,
  afterMiss:[normal.status,flawless.status]}));
