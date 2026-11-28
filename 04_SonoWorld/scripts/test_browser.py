"""Exercise the real local viewer in isolated Edge, with no external requests."""
from pathlib import Path
import base64, json, sys, time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/python'))
from playwright.sync_api import sync_playwright

def main():
    failures=[];errors=[];external=[];messages=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True,args=['--autoplay-policy=no-user-gesture-required','--enable-gpu','--use-angle=d3d11'])
        context=browser.new_context(viewport={'width':1440,'height':900},device_scale_factor=1)
        def route(request):
            if request.request.url.startswith('http://127.0.0.1:8767/'):
                request.continue_()
            else:
                external.append(request.request.url);request.abort()
        context.route('**/*',route)
        page=context.new_page()
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:messages.append({'type':m.type,'text':m.text}))
        page.on('response',lambda r:failures.append({'url':r.url,'status':r.status}) if r.status>=400 else None)
        page.goto('http://127.0.0.1:8767/',wait_until='networkidle')
        print('Viewer opened.',flush=True)
        try:
            page.wait_for_function('Boolean(window.sonoDebug)',timeout=20000)
            start=time.monotonic()
            page.locator('#loadGaussianScene').click()
            page.wait_for_function('window.sonoDebug.snapshot().ready && window.sonoDebug.snapshot().sourceCount === 13',timeout=120000)
            loaded=time.monotonic()-start
            print(f'Full scene and 13 sources loaded in {loaded:.2f}s',flush=True)
            page.wait_for_timeout(3000)
            initial=page.evaluate('window.sonoDebug.snapshot()')
            renderer=page.evaluate('''() => { const c=document.querySelector('canvas');const gl=c.getContext('webgl2')||c.getContext('webgl');const ext=gl.getExtension('WEBGL_debug_renderer_info');return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'unavailable'; }''')
            page.screenshot(path=str(ROOT/'evidence/fountain-loaded.png'))
            (ROOT/'evidence/browser-smoke.json').write_text(json.dumps({'load_seconds':loaded,'renderer':renderer,'snapshot':initial,'errors':errors,'failed_requests':failures,'external_requests':external,'console':messages},ensure_ascii=False,indent=2),encoding='utf8')
            print(json.dumps({'load_seconds':loaded,'renderer':renderer,'snapshot':initial,'errors':errors,'failed_requests':failures,'external_requests':external},ensure_ascii=True),flush=True)
            assert initial['binaural'] and initial['filterCount']==4
            assert initial['audioState']=='running'
            assert max(initial['rms'])>0.00001,'Silent output'
            assert not errors and not failures and not external
        except Exception:
            page.screenshot(path=str(ROOT/'logs/browser-debug.png'))
            print(json.dumps({'errors':errors,'failures':failures,'external':external,'console':messages[-15:]},ensure_ascii=True),flush=True)
            raise
        finally:browser.close()

if __name__=='__main__':main()
