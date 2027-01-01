"""Browser acceptance checks for the generated offline review."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import shutil
import sys

out=Path(sys.argv[1]).resolve()
with sync_playwright() as api:
    for graphics in (True,False):
        browser=api.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'),
                 args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'] if graphics else ['--disable-webgl'])
        for w,h in [(1280,865),(390,844)]:
            page=browser.new_page(viewport=dict(width=w,height=h))
            page.set_default_timeout(12000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('console',lambda e:errors.append(e.text) if 'INVALID_' in e.text or e.type=='error' else None)
            page.on('request',lambda r:errors.append(r.url[:60]) if r.url.startswith('http') else None)
            page.goto((out/'forms.html').as_uri())
            assert not errors,errors
            assert page.locator('#shot').evaluate('(e)=>e.naturalWidth>0')
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            page.screenshot(path=out/f'photo{w}.png',full_page=True)
            assert page.evaluate("choice==='F'")
            page.click('#try')
            assert page.is_visible('#consoleF')
            controls='#hits ' if graphics else '#consoleF '
            if graphics:
                assert page.evaluate("['lever','dial'].every(name=>meshes.F.batches.some(b=>b[6]===name))")
                # Hit the three printed legends themselves, not just DOM button centres.
                b=page.locator('#orbit').bounding_box()
                for pos,cy in [('off',.397),('arm',.471),('cut',.545)]:
                    page.mouse.click(b['x']+b['width']*(.5-59/168),b['y']+b['height']*cy)
                    assert page.evaluate('panel.pos')==pos
            page.click(controls+'[data-pos=arm]')
            page.wait_for_function("document.querySelector('#readout').innerText.includes('模拟许可')")
            page.click(controls+'[data-fn=orange]')
            assert page.evaluate('panel.rig.pc.meeting && panel.permitted(now())')
            page.click(controls+'[data-fn=white]')
            assert page.evaluate('panel.rig.pc.muted')
            page.keyboard.press('w')
            assert page.evaluate('!panel.rig.pc.muted')
            page.keyboard.press('ArrowRight')
            assert page.evaluate('panel.rig.pc.vol===47')
            page.click(controls+'[data-fn=dial]',delay=800)
            assert page.evaluate('panel.menu!==null&&!panel.rig.pc.playing')
            page.click('[data-fn=more]')
            page.click(controls+'[data-fn=dial]')
            assert page.evaluate('panel.rig.pc.projection==="extend"&&!panel.rig.pc.playing')
            page.click(controls+'[data-fn=dial]')
            assert page.evaluate('panel.rig.pc.playing')
            page.screenshot(path=out/f'test{w}_{graphics}.png',full_page=True)
            page.click('#faults summary')
            page.select_option('#fault','open')
            assert page.evaluate('!panel.permitted(now())')
            page.select_option('#fault','ok')
            page.click('#link')
            page.click('#link')
            page.keyboard.press('m')
            assert page.evaluate('!panel.rig.confirmed && panel.rig.pc.meeting')
            page.click('#sync')
            assert page.evaluate('panel.rig.confirmed&&!panel.permitted(now())')
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            page.click('#try')
            for c in 'FABC':
                page.click('[data-id='+c+']')
                assert page.locator('[data-id='+c+']').get_attribute('aria-pressed')=='true'
                if not graphics:
                    assert not page.is_visible('#views') and page.is_visible('#shot')
                    continue
                for v in ('up','back','under','side','front','home'):
                    page.click('[data-v='+v+']')
                    assert page.is_visible('#orbit')
                    assert page.evaluate('''() => {
                      draw();const px=new Uint8Array(4);
                      gl.readPixels(canvas.width/2,canvas.height/2,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
                      return gl.getError()===0 && px[3]===255
                    }'''),(w,c,v,errors)
                page.screenshot(path=out/f'orbit{w}{c}.png',full_page=True)
            if graphics:
                page.click('[data-p=ivory]')
                page.click('[data-v=scale]')
                page.click('[data-id=B]')
                assert page.evaluate('locked && paint==="ivory"')
                b=page.locator('#orbit').bounding_box()
                page.mouse.move(b['x']+100,b['y']+100)
                page.mouse.down()
                page.mouse.move(b['x']+175,b['y']+40,steps=3)
                page.mouse.up()
                assert page.evaluate('az<-.5')
                page.click('[data-v=photo]')
                assert page.is_visible('#shot') and page.evaluate('!locked && paint==="auto"')
            assert not errors,errors
            print('PASS',w,'3D' if graphics else 'static fallback',flush=True)
            page.close()
        browser.close()
