"""Verify all real generated candidates load and spatialize in the browser."""
from pathlib import Path
import hashlib
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools/python'))
from playwright.sync_api import sync_playwright


def main():
    export = json.loads((ROOT / 'evidence/audio-stage-viewer-export.json').read_text(encoding='utf8'))
    execution = json.loads((ROOT / 'outputs/fall-audio-stage/execution.json').read_text(encoding='utf8'))
    assert execution['status'] == 'complete'
    checks, snapshots, requested, errors, failed, external = {}, [], [], [], [], []
    checks['page_matches_export'] = hashlib.sha256((ROOT / 'app/fall-stage.html').read_bytes()).hexdigest() == export['page_sha256']
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
                                     headless=True, args=['--enable-gpu', '--use-angle=d3d11'])
        context = browser.new_context(viewport={'width':1440,'height':900})
        def route(r):
            if r.request.url.startswith('http://127.0.0.1:8767/'):
                requested.append(r.request.url)
                r.continue_()
            else:
                external.append(r.request.url)
                r.abort()
        context.route('**/*', route)
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: failed.append(r.url) if r.status >= 400 else None)
        page.goto('http://127.0.0.1:8767/fall-stage.html', wait_until='networkidle')
        for item in export['exports']:
            index = item['candidate']
            page.select_option('#GsceneSelect', item['app_scene'])
            page.click('#loadGaussianScene')
            page.wait_for_function('window.sonoDebug.snapshot().ready && window.sonoDebug.snapshot().sourceCount===1', timeout=120000)
            page.wait_for_timeout(800)
            snapshot = page.evaluate('window.sonoDebug.snapshot()')
            snapshots.append(snapshot)
            url = f"http://127.0.0.1:8767/{item['app_scene']}/audio/{item['audio_path']}"
            actual_hash = hashlib.sha256(page.request.get(url).body()).hexdigest()
            checks[f'candidate_{index}_correct_audio_requested'] = url in requested and actual_hash == item['audio_sha256']
            checks[f'candidate_{index}_rendered'] = snapshot['renderedSplats'] == 229476
            checks[f'candidate_{index}_audible_output'] = snapshot['audioState'] == 'running' and min(snapshot['rms']) > 1e-6
        # Check distance and ear response on the last generated candidate.
        position = snapshots[-1]['sources'][0]['position']
        page.evaluate('window.sonoDebug.setArea(false)')
        measurements = {}
        for name, distance, yaw in [('far',6,0),('near',1.5,0),('left',3,-math.pi/2),('right',3,math.pi/2)]:
            pose = [position[0], position[1], position[2]+distance]
            page.evaluate('p=>window.sonoDebug.setPose(p.pos,p.yaw)',{'pos':pose,'yaw':yaw})
            page.wait_for_timeout(500)
            samples = []
            for _ in range(10):
                samples.append(page.evaluate('window.sonoDebug.snapshot().rms'))
                page.wait_for_timeout(100)
            rms = [math.sqrt(sum(s[i]**2 for s in samples)/len(samples)) for i in range(2)]
            measurements[name] = rms
        checks['near_louder'] = sum(measurements['near']) > 2*sum(measurements['far'])
        checks['left_ear_dominant'] = measurements['left'][0] > 1.1*measurements['left'][1]
        checks['right_ear_dominant'] = measurements['right'][1] > 1.1*measurements['right'][0]
        page.click('#goToOrigin')
        page.evaluate('window.sonoDebug.setArea(true)')
        page.wait_for_timeout(400)
        page.screenshot(path=str(ROOT / 'evidence/fall-audio-stage.png'))
        checks.update(no_errors=not errors, no_failed_requests=not failed, offline=not external)
        browser.close()
    result = {'checks':checks,'all_passed':all(checks.values()), 'snapshots':snapshots,
              'measurements':measurements,'errors':errors,'failed':failed,'external':external,
              'scope':'Actual candidate loading and rendered audio; no subjective quality ranking or full-pipeline claim.'}
    (ROOT / 'evidence/audio-stage-browser-validation.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps({'checks':checks,'measurements':measurements},indent=2))
    assert result['all_passed']


if __name__ == '__main__':
    main()
