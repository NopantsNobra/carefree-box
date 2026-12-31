"""Exercise the actual distribution HTML on a real Chrome engine in CI."""
from pathlib import Path
from build import build
from report import build_report
import json
import shutil
import sys

from playwright.sync_api import sync_playwright

def test(out):
    file = build(out/'carefree-study.html')
    report = build_report(out/'study-report.html')
    with sync_playwright() as p:
        binary = shutil.which('google-chrome')
        browser = p.chromium.launch(executable_path=binary, headless=True)
        for w, h in [(1280,900),(390,844)]:
            errors,network=[],[]
            page=browser.new_page(viewport=dict(width=w,height=h))
            page.set_default_timeout(4500)
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('request',lambda r:network.append(r.url) if not r.url.startswith(('file:','blob:')) else None)
            page.goto(file.as_uri())
            def click(s):
                page.locator(s).click()
            def switch(tab):
                click('nav [data-tab='+tab+']')
            def text(s):
                return page.locator(s).inner_text()
            def settled():
                page.wait_for_function("!document.querySelector('#feedback').innerText.includes('已提交')")
            def check():
                assert page.evaluate('document.body.scrollWidth<=innerWidth'),(w,text('h1'))
            check()
            page.screenshot(path=out/f'desk-{w}.png',full_page=True)
            click('#start')
            assert page.evaluate("document.getElementById('controls').getBoundingClientRect().bottom <= innerHeight")
            page.keyboard.press('2')
            assert '误选 1' in text('#trialStatus')
            page.keyboard.press('1')
            settled()
            assert '部分完成' in text('#trialStatus') and '未锁屏' in text('#feedback')
            click('[data-action=restore]')
            settled()
            assert '有声' in text('#facts')
            click('[data-profile=dial]')
            click('#knob')
            settled()
            page.keyboard.press('ArrowDown')
            page.keyboard.press('Enter')
            settled()
            assert '有声' in text('#facts')
            page.locator('#knob').hover()
            page.mouse.wheel(0,100)
            page.wait_for_function("document.getElementById('display').textContent==='扬声器静音'")
            page.screenshot(path=out/f'dial-{w}.png', full_page=True)
            click('#direct')
            click('#cw')
            settled()
            assert '47%' in text('#display')
            click('#knob')
            settled()
            assert '播放中' in text('#facts')
            click('#ccw')
            settled()
            assert '42%' in text('#display')
            click('[data-profile=keyboard]')
            page.keyboard.press('4')
            settled()
            assert '静音' in text('#facts') and '未验证' in text('#facts')
            page.select_option('#cut','off')
            assert '假设断开' in text('#facts')
            switch('journal')
            assert '还没有' in text('#needs') and '三键直达' in text('#stats')
            page.fill('#baseline','2.35')
            click('#record')
            assert '2350' in text('#needs')
            with page.expect_download() as d:
                click('#export')
            j=json.loads(d.value.path().read_text(encoding='utf-8'))
            assert len(j['needs'])==len(j['trials'])==1 and j['trials'][0]['errors']==1
            check()
            page.reload()
            assert page.locator('#controls.keyboard').count()==1
            switch('journal')
            assert '离席' in text('#needs') and '2350' in text('#needs')
            click('#undo')
            assert '还没有' in text('#needs')
            switch('bench')
            page.select_option('#speed','slow')
            page.uncheck('#external')
            click('#save')
            click('#fail')
            assert '保留版本 A' in text('#faultMsg')
            click('#upgrade')
            assert text('#version')=='B'
            page.select_option('#fault','lost')
            check()
            switch('desk')
            page.keyboard.press('3')
            page.wait_for_function("document.getElementById('connect').textContent==='重新连接'")
            click('#connect')
            assert '待读回' in text('#facts')
            click('#sync')
            assert '静音' in text('#facts')
            page.keyboard.press('8')
            settled()
            assert '找不到外接屏' in text('#feedback')
            page.keyboard.press('6')
            click('#reboot')
            page.wait_for_timeout(950)
            click('#sync')
            assert '42%' in text('#facts')
            click('[data-profile=keys]')
            click('#menu')
            click('#next')
            click('#go')
            settled()
            check()
            switch('bench')
            page.locator('#trace details').first.locator('summary').click()
            check()
            page.goto(report.as_uri())
            check()
            assert page.locator('h2').count()==10 and page.locator('table').count()>=6
            assert text('#total')=='360.00 元' and text('#threshold')=='5.89 秒'
            page.fill('#times','0')
            assert text('#threshold')=='无使用量'
            page.fill('#rate','0')
            assert text('#total')=='检查输入'
            click('#resetBudget')
            assert text('#benefit')=='-176.67 元'
            page.set_input_files('#file',dict(name='logs.json',mimeType='application/json',buffer=b'{}'))
            page.wait_for_function("document.getElementById('digest').textContent.includes('无法读取')")
            page.set_input_files('#file',dict(name='logs.json',mimeType='application/json',buffer=json.dumps(j).encode()))
            page.wait_for_function("document.getElementById('digest').textContent.includes('真实需求 1 条')")
            assert '离席' in text('#digest') and '遇到困难 0 次' in text('#digest')
            check()
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=out/f'report-{w}.png')
            page.locator('#cost').scroll_into_view_if_needed()
            page.screenshot(path=out/f'budget-{w}.png')
            assert not errors and not network,(errors,network)
            print('Chrome offline flows passed',w,h, browser.version)
            page.close()
        browser.close()

if __name__=='__main__':
    test(Path(sys.argv[1]))
