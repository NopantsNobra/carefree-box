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
            for c in 'ABC':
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
