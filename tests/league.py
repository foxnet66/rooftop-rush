"""Offline league test. Fixed browser clock, real game handlers, no state mutations."""
import os, json, hashlib, shutil, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

game=Path(__file__).resolve().parents[1]/'rooftop.html'
errors=[]
report={'sha256':hashlib.sha256(game.read_bytes()).hexdigest(),'errors':errors}
clock="""let now=0,queue=[];
window.requestAnimationFrame=cb=>queue.push(cb);
window.advance=(n=1)=>{while(n--){now+=1000/120;const q=queue;queue=[];
 for(const cb of q)cb(now)}};
"""
pilot="""() => {
 const step=RunEngine.prototype.step;
 window.tricks=[];
 RunEngine.prototype.step=function(dt){
   step.call(this,dt);window.run=this;
   for(const ev of this.events)if(ev.type==='trick')tricks.push(ev.value);
 };
 window.tapKey=code=>{for(const type of ['keydown','keyup'])
   document.dispatchEvent(new KeyboardEvent(type,{code,bubbles:true,cancelable:true}))};
 window.race=()=>{
   let second=-1;const acted=new Set();
   advance(2);
   for(let i=0;i<13200&&run.status==='playing';i++){
     const p=run.player;
     if(i===second)tapKey('Space');
     if(p.grounded){
       for(const it of run.items){
         const t=(it.x+it.w/2-p.x)/run.speed;
         if(acted.has(it.id)||it.passed||it.taken||t<=0)continue;
         if(it.type==='gate'&&t<.24)tapKey('ArrowDown');
         else if(it.type==='barrier'&&t<.36)tapKey('Space');
         else continue;
         acted.add(it.id);
       }
       const r=p._floor;
       if(['jump','double'].includes(r.kind)&&(r.x+r.w-p.x)/run.speed<.17){
         tapKey('Space');if(r.kind==='double')second=i+52;
       }
     }
     advance();
   }
   advance(120);
   return [run.status,run.distance,run.score,run.trickScore,run.seed,run.time];
 };
 advance();
}"""
with sync_playwright() as pw,tempfile.TemporaryDirectory() as tmp:
    b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'),args=['--disable-gpu'])
    p=b.new_page(offline=True,locale='zh-CN',viewport=dict(width=1280,height=720))
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script(clock)
    p.goto(game.as_uri())
    p.evaluate(pilot)
    def click(s):
        p.locator(s).evaluate('el=>el.click()')
    def cr(n):
        click(f'[data-cr="{n}"]')
    def save():
        return p.evaluate('JSON.parse(localStorage.getItem("rooftop.career.v2"))')
    click('#career')
    cr('tab1')
    assert p.is_disabled('[data-cr=play6]')
    cr('play5')
    report['stage1']=p.evaluate('race()')
    assert report['stage1'][:2]==['won',100] and save()['cleared']==1
    assert not p.evaluate("Records.best('sprint')")
    xp=save()['xp']
    with p.expect_download(timeout=6000) as d:
        click('#poster')
    f=Path(tmp)/'poster.png'
    d.value.save_as(f)
    data=f.read_bytes()
    assert data[:8]==b'\x89PNG\r\n\x1a\n'
    report['poster']=[int.from_bytes(data[i:i+4],'big') for i in (16,20)]
    assert report['poster']==[1080,1350]
    actions=p.evaluate('tricks.splice(0)')
    click('#highlight')
    p.evaluate('advance(1100)')
    report['highlight']=p.evaluate('tricks.splice(0)')
    assert report['highlight'] and all(a in actions for a in report['highlight'])
    assert p.locator('#race').count() and save()['xp']==xp
    click('#home')
    click('#career')
    cr('tab1')
    assert not p.is_disabled('[data-cr=play6]')
    cr('tab2')
    cr('wear1')
    p.reload()
    p.evaluate(pilot)
    assert p.evaluate('Career.color()')=='#94f63b'
    click('#career')
    cr('tab4')
    assert 'RR3-G-71148' in p.inner_text('#careerHub')
    cr('tab3')
    p.locator('#careerCode').evaluate("i=>i.value='RR3-X-12345'")
    cr('run')
    p.evaluate('advance(10)')
    assert p.evaluate('run.seed===12345&&run.extreme')
    p.evaluate("tapKey('Escape')")
    click('#home')
    click('#career')
    cr('play3')
    p.evaluate('advance(10)')
    assert p.evaluate('run.noDamage')
    p.evaluate("tapKey('Escape')")
    click('#home')
    click('#career')
    cr('play0')
    report['daily']=p.evaluate('race()')
    assert report['daily'][:2]==['won',1000]
    assert any(v.startswith('day') for v in save()['done'])
    assert p.evaluate("Records.best('sprint').version===3")
    click('#records')
    click('[data-do=watch-sprint]')
    p.evaluate('advance(13500)')
    report['replayed']=p.evaluate('[run.status,run.distance,run.score,run.trickScore,run.seed,run.time]')
    assert report['daily']==report['replayed']
    assert not errors
    print(json.dumps(report,indent=2))
    b.close()
