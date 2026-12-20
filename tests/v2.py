"""Offline V2 regression suite. CHROMIUM=/path/to/chromium python tests/v2.py
Use --baseline to run the same controls on the pinned pre-V2 build.
Requires that Git object, or ORIGINAL_HTML pointing at its exact contents.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REV = 'aeb2300bd920a620e8ec6e9c156837e1bd033d61'
SITE = 'https://game.invalid/rooftop.html'
parser = argparse.ArgumentParser()
parser.add_argument('--baseline', action='store_true')
args = parser.parse_args()
v2 = not args.baseline
report = {'checks': [], 'errors': [], 'requests': []}


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    report['checks'].append(name)


def make_page(touch=False):
    p = browser.new_page(offline=True, locale='zh-CN', has_touch=touch,
                         viewport={'width':1280, 'height':720}, accept_downloads=True)
    p.on('pageerror', lambda e: report['errors'].append(str(e)))
    p.on('request', lambda r: report['requests'].append(r.url)
         if r.url.startswith(('http:', 'https:')) and r.url != SITE else None)
    p.set_default_timeout(8000)
    return p


def legacy(version):
    p = make_page()
    p.goto(old.as_uri())
    data = p.evaluate("""version=>{
      const e = new RunEngine({mode:'endless',seed:1369+version,version});
      Records.set({theme:2,style:2,ghost:true,sound:false});
      Records.start(e);
      for(let f=0; f<200; ++f){
        if(f===8 || f===32){
          Records.input(e.time,'jump',f===8);
          if(f===8)e.press('jump');else e.release('jump');
        }
        e.step(1/120);Records.tick(e);e.events.length=0;
      }
      const rec = Records.finish(e).record;
      return {storage:{...localStorage},rec};
    }""", version)
    p.close()
    p = make_page()
    p.goto(game.as_uri())
    p.evaluate('s=>Object.entries(s).forEach(([k,v])=>localStorage.setItem(k,v))',data['storage'])
    p.reload()
    name = f'legacy v{version} '
    check(name+'read',p.evaluate("""r=>Records.best('endless').seed===r.seed &&
      Records.replay('endless').record.version===r.version &&
      Records.replay('endless').inputs.length===2 && Records.totals.runs===1 &&
      Records.settings.theme===2 && Records.settings.style===2""",data['rec']))
    p.evaluate("""() => {
      const step=RunEngine.prototype.step;
      RunEngine.prototype.step=function(dt){step.call(this,dt);
        window.lastTick=[this.version,this.seed,this.distance,this.score,this.time]};
    }""")
    p.click('#records')
    p.click('[data-do="watch-endless"]')
    p.wait_for_selector('#race')
    tick = p.evaluate('window.lastTick')
    expected = data['rec']
    check(name+'playback deterministic', tick[:2]==[version,expected['seed']] and
          tick[3]==expected['score'] and abs(tick[2]-expected['distance']) < .001)
    p.click('#race')
    statuses = [p.evaluate('!!Records.ghost(0)')]
    p.keyboard.press('r')
    statuses.append(p.evaluate('!!Records.ghost(0)'))
    for path in (['[data-do="race-endless"]'],['[data-do="tab2"]','[data-do="again-0"]']):
        p.reload()
        p.click('#records')
        for sel in path:
            p.click(sel)
        statuses.append(p.evaluate('!!Records.ghost(0)'))
    report[name+'ghost: replay, retry, best, history'] = statuses
    if v2 or version==2:
        check(name+'all ghost entry points',all(statuses))
    p.close()


def themes():
    p=make_page()
    p.goto(game.as_uri())
    names=[]
    for theme in range(11 if v2 else 3):
        p.evaluate('theme=>{Records.set({theme})}',theme)
        p.reload()
        check('restore theme '+str(theme),p.evaluate('Records.settings.theme')==theme)
        names.append(p.inner_text('#theme'))
        p.click('#start')
        p.wait_for_function('Number(document.querySelector("#distance")?.textContent)>=1')
        p.keyboard.press('r')
        p.wait_for_function('Number(document.querySelector("#distance")?.textContent)>=2')
        p.keyboard.press('Escape')
        p.click('#home')
    report['themeNames']=names
    check('distinct labels',len(set(names))==len(names) and all(names))
    p.close()


def devices():
    for w,h,lang in [(390,844,'en'),(844,390,'zh'),(768,1024,'zh'),(1024,768,'en')]:
        p=make_page(True)
        p.set_viewport_size({'width':w,'height':h})
        p.goto(game.as_uri()+'?lang='+lang)
        tag = f'{w}x{h} {lang} '
        check(tag+'menu', ('Play' if lang=='en' else '开始游戏') in p.inner_text('#start'))
        p.tap('#prevMode')
        p.tap('#start')
        p.evaluate("""() => {const press=RunEngine.prototype.press;window.inputs=[];
           RunEngine.prototype.press=function(a){inputs.push(a);return press.call(this,a)}}""")
        for action in ['jump','slide','dash']:
            p.tap('#do-'+action)
        check(tag+'touch translated to engine actions',p.evaluate('inputs')==['jump','slide','dash'])
        p.tap('#pause')
        p.tap('#resume')
        p.wait_for_function('Number(distance.textContent)>3')
        p.close()


def audio():
    p=make_page()
    p.add_init_script("""window.noteCount=0;
    const start=AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start=function(...a){
      if(this.buffer && this.buffer.length) window.noteCount++;
      return start.apply(this,a);
    }""")
    p.goto(game.as_uri())
    p.click('#settings')
    p.click('[data-do="set-sound"]')
    p.click('[data-do="set-music"]')
    p.click('#close')
    p.click('#start')
    before=p.evaluate('window.noteCount')
    p.wait_for_function('n=>window.noteCount>n',arg=before)
    probe='()=>{const n=window.noteCount;Sound.sfx("jump");return window.noteCount-n}'
    check('music continues while jump muted',p.evaluate(probe)==0 and
          p.evaluate('Records.settings.music && !Records.settings.sound'))
    p.click('#sound')
    check('jump schedules audio sources after unmute',p.evaluate(probe)>0 and
          p.evaluate('Records.settings.music && Records.settings.sound'))
    p.close()


def export():
    # Fulfil only the top document locally for the HTTP-only download control.
    p=make_page()
    p.route(SITE,lambda route:route.fulfill(content_type='text/html; charset=UTF-8',body=game.read_bytes()))
    p.goto(SITE)
    p.click('#settings')
    dest=folder/'download.html'
    with p.expect_download() as d:
        p.click('[data-do="offline"]')
    d.value.save_as(dest)
    p.close()
    check('export identical HTML',dest.read_text()==game.read_text())
    p=make_page()
    p.goto(dest.as_uri())
    p.click('#start')
    p.wait_for_function('Number(distance.textContent)>1')
    check('export runs offline',True)
    p.close()


def soak():
    p=make_page()
    p.add_init_script("""let queue=[], now=0;
    window.requestAnimationFrame=f=>queue.push(f);
    window.advance=n=>{while(n--){now+=1000/15;const list=queue;queue=[];
      for(const f of list)f(now)}}""")
    p.goto(game.as_uri())
    p.evaluate("""()=>{Records.set({theme:4,climate:false,quality:'low',weather:2,sound:false})}""")
    p.reload()
    p.evaluate("""()=>{
      const step=RunEngine.prototype.step;
      RunEngine.prototype.step=function(dt){step.call(this,dt);
        window.snapshot={t:this.time,d:this.distance,r:this.roofs.length,i:this.items.length}};
      advance(1);
      document.querySelector('#prevMode').click();document.querySelector('#start').click();
    }""")
    cdp=p.context.new_cdp_session(p)
    series=[]
    for _ in range(10):
        sample=p.evaluate('()=>{advance(900);return window.snapshot}')
        cdp.send('HeapProfiler.collectGarbage')
        sample.update(cdp.send('Memory.getDOMCounters'))
        sample['usedHeap']=cdp.send('Runtime.getHeapUsage')['usedSize']
        series.append(sample)
    report['practice 9000 synthetic callbacks at 15Hz']=series
    check('continuous practice >=590 simulated seconds',series[-1]['t']>=590 and series[-1]['d']>1000)
    check('bounded active route',max(s['r'] for s in series)<32 and max(s['i'] for s in series)<512)
    p.close()


with TemporaryDirectory() as tmp,sync_playwright() as pw:
    folder=Path(tmp)
    old=folder/'original.html'
    old.write_bytes(Path(os.environ['ORIGINAL_HTML']).read_bytes() if 'ORIGINAL_HTML' in os.environ
                    else subprocess.check_output(['git','show',REV+':rooftop.html'],cwd=ROOT))
    check('original fixture hash',hashlib.sha256(old.read_bytes()).hexdigest()==
          '62aae8fd7f8074f1eff3132ce0a2a8d97f845e5674a9432d35178fa2321dec8f')
    game=ROOT/'rooftop.html' if v2 else old
    report['sha256']=hashlib.sha256(game.read_bytes()).hexdigest()
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'),
                               headless=True,args=['--disable-gpu'])
    report['chromium']=browser.version
    try:
        legacy(1)
        legacy(2)
        themes()
        devices()
        audio()
        export()
        soak()
        check('no page errors or external HTTP requests',not report['errors'] and not report['requests'])
    finally:
        browser.close()
        print(json.dumps(report,indent=2,ensure_ascii=False))
