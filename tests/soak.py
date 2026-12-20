"""Short retention probe, not a leak verdict. Use the same environment as browser.py."""
import json
import os
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'),
                                 headless=True, args=['--disable-gpu'])
    p = browser.new_page(offline=True, viewport={'width':1280,'height':720})
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.goto((Path(__file__).resolve().parents[1] / 'rooftop.html').as_uri())
    cdp = p.context.new_cdp_session(p)
    p.click('#prevMode')
    p.click('#start')
    samples = []
    for i in range(1, 61):
        p.keyboard.press('r')
        p.wait_for_timeout(100)
        if i % 10 == 0:
            p.wait_for_function('Number(distance.textContent)>0', timeout=4000)
            cdp.send('HeapProfiler.collectGarbage')
            samples.append(dict(restarts=i, **cdp.send('Memory.getDOMCounters'),
                                **cdp.send('Runtime.getHeapUsage')))
    print(json.dumps(dict(chromium=browser.version, samples=samples, errors=errors), indent=2))
    browser.close()
    assert not errors
