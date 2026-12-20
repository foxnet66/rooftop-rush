"""Offline integration checks, known-issue probes and real-time rAF samples."""
import hashlib
import json
import math
import os
import platform
import shutil
from pathlib import Path
from importlib.metadata import version
from playwright.sync_api import sync_playwright

game = Path(__file__).resolve().parents[1] / 'rooftop.html'
url = game.as_uri()
errors, network, checks, probes, samples = [], [], [], {}, []
report = dict(sha256=hashlib.sha256(game.read_bytes()).hexdigest(),
              os=platform.system(), arch=platform.machine(), playwright=version('playwright'),
              checks=checks, observations=probes, samples=samples, errors=errors, network=network)


def check(name, ok):
    if not ok:
        raise AssertionError(name)
    checks.append(name)


def page(touch=False):
    w, h = (390, 844) if touch else (1280, 720)
    p = browser.new_page(offline=True, locale='zh-CN', has_touch=touch,
                         viewport=dict(width=w, height=h))
    p.set_default_timeout(8000)
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.on('request', lambda r: network.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
    p.goto(url)
    p.wait_for_selector('#start')
    return p


def functional():
    p = page()
    check('zh menu', '开始游戏' in p.inner_text('#start'))
    p.click('#language')
    p.reload()
    check('English persists', 'Play' in p.inner_text('#start'))
    p.goto(url + '?lang=zh')
    check('URL override', '开始游戏' in p.inner_text('#start'))
    p.click('#start')
    p.wait_for_function('Number(distance.textContent)>2')
    p.keyboard.press('p')
    p.wait_for_selector('#resume')
    before = p.inner_text('#distance')
    p.wait_for_timeout(300)
    check('pause', before == p.inner_text('#distance'))
    p.click('#resume')
    p.wait_for_function('n=>+distance.textContent>+n', arg=before)
    check('resume', True)
    p.keyboard.press('r')
    p.wait_for_function('Number(distance.textContent)<2')
    p.mouse.move(550, 300)
    p.mouse.down()
    check('restart and mouse jump input', p.locator('#do-jump.press').count())
    p.mouse.up()
    p.wait_for_selector('#retry', timeout=15000)
    p.click('#home')
    p.reload()
    check('saved endless and replay', p.evaluate("""() => Records.best('endless')?.distance>0 &&
          Records.replay('endless')?.inputs.length>=2"""))
    p.click('#records')
    p.click('[data-do=watch-endless]')
    p.wait_for_selector('#race', timeout=15000)
    check('replay ends', '回放结束' in p.inner_text('#curtain'))
    p.click('#race')
    check('same route ghost', p.evaluate('!!Records.ghost(0)'))
    p.reload()
    p.click('#mode')
    p.fill('#routeSeed', '12345')
    p.click('[data-mode=sprint]')
    p.click('#start')
    p.wait_for_function('Number(distance.textContent)>0')
    p.keyboard.press('Escape')
    check('custom sprint', '#12345' in p.inner_text('#curtain') and '千米' in p.inner_text('#curtain'))
    p.close()
    p = page(True)
    p.tap('#prevMode')
    p.tap('#start')
    p.tap('#do-jump')
    p.wait_for_function('Number(distance.textContent)>=28')
    d = int(p.inner_text('#distance'))
    p.tap('#rewind')
    check('portrait touch practice rewind', int(p.inner_text('#distance')) < d-10)
    p.close()


def issues():
    p = page()
    p.click('#start')
    for key in ['ArrowDown', 's']:
        p.keyboard.down(key)
    p.keyboard.up('s')
    probes['slideHeldAfterAliasRelease'] = bool(p.locator('#do-slide.press').count())
    p.keyboard.up('ArrowDown')
    p.close()
    p = page()
    p.add_init_script("""let queue=[], now=0;
        window.requestAnimationFrame=f=>queue.push(f);
        window.advance=n=>{while(n--){now+=1000/60;const list=queue;queue=[];
          for(const f of list) f(now)}}""")
    p.reload()
    p.evaluate('advance(1)')
    for sel in ['#help','[data-do=tab1]','[data-do=learn-roll]']:
        p.locator(sel).evaluate('el=>el.click()')
    p.evaluate('advance(177)')
    before = p.inner_text('#distance')
    p.keyboard.press('z')
    after = p.inner_text('#distance')
    p.evaluate('advance(40)')
    probes['drillRewind'] = dict(before=before, after=after, ended=bool(p.locator('#retry').count()))
    p.close()
    p = page()
    p.evaluate("""() => {
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(k,v){
        if(k==='rooftop.run.v1.ghosts') throw new DOMException('full','QuotaExceededError');
        return set.call(this,k,v)
      }
    }""")
    p.click('#start')
    p.wait_for_selector('#retry', timeout=15000)
    state = "[Records.persistent, !!Records.best('endless'), !!Records.replay('endless')]"
    probes['quotaBeforeReload'] = p.evaluate(state)
    check('quota warning',p.evaluate("Records.traceError && document.querySelector('#notice').textContent.includes('空间不足')"))
    check('multi-source slide',probes['slideHeldAfterAliasRelease'])
    check('rewind cancels pending end',int(before)>int(after) and not probes['drillRewind']['ended'])
    p.reload()
    probes['quotaAfterReload'] = p.evaluate(state)
    p.close()


def measure(quality, weather, theme=0):
    p = page()
    p.evaluate('s=>{Records.set(s)}', dict(quality=quality, weather=weather, climate=False, theme=theme))
    p.reload()
    p.click('#prevMode')
    p.click('#start')
    p.wait_for_timeout(2000)
    intervals = p.evaluate("""() => new Promise((resolve,reject)=>{
      let a=[],prev;
      function frame(t){
        if(document.querySelector('#resume')) return reject(Error('unexpected pause'));
        if(prev!==undefined) a.push(t-prev);
        prev=t;
        if(a.length===600) resolve(a); else requestAnimationFrame(frame)
      }
      requestAnimationFrame(frame)
    })""")
    check(f'practice advancing {quality}/{weather}/{theme}', int(p.inner_text('#distance')) > 20)
    ordered = sorted(intervals)
    samples.append(dict(theme=theme, quality=quality, weather=weather, n=len(intervals),
                        rafHz=round(1000*len(intervals)/sum(intervals),2),
                        ms=[round(ordered[math.ceil(q*len(intervals))-1],2) for q in (.5,.95,.99,1)],
                        over25=sum(i>25 for i in intervals), over50=sum(i>50 for i in intervals)))
    p.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'),
                                 headless=True, args=['--disable-gpu'])
    report['chromium'] = browser.version
    try:
        functional()
        issues()
        for config in [('auto',0), ('high',2), ('low',2), ('auto',2,4), ('auto',0,3)]:
            measure(*config)
        check('no uncaught errors or HTTP requests', not errors and not network)
    finally:
        browser.close()
        print(json.dumps(report, indent=2))
