"""User-facing acceptance checks without bypassing browser autoplay policy."""
from pathlib import Path
import datetime, hashlib, json, sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools/python'))
from playwright.sync_api import sync_playwright


def main():
    checks, errors, external, failed, observations = {}, [], [], [], {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', headless=True,
                                    args=['--enable-gpu', '--use-angle=d3d11'])
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        def route(r):
            if r.request.url.startswith('http://127.0.0.1:8767/'):
                r.continue_()
            else:
                external.append(r.request.url)
                r.abort()
        context.route('**/*', route)
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: failed.append(r.url) if r.status >= 400 else None)
        page.goto('http://127.0.0.1:8767/', wait_until='networkidle')
        def snapshot():
            return page.evaluate('window.sonoDebug.snapshot()')
        def volume(value):
            page.locator('#masterVolume').fill(str(value))
            page.locator('#masterVolume').dispatch_event('input')
        def load():
            page.locator('#loadGaussianScene').click()
            page.wait_for_function('window.sonoDebug.snapshot().ready && window.sonoDebug.snapshot().sourceCount===13', timeout=120000)
            page.wait_for_timeout(1000)
        volume(0)
        page.locator('#spatialMode').select_option('official-foa')
        load()
        initial = snapshot()
        observations['preload_settings'] = initial
        checks['preload_mute_is_silent'] = max(initial['rms']) < 1e-7 and initial['masterVolume'] == 0
        checks['preload_mode_routes_correctly'] = initial['routeGains'] == {'native': 0, 'foa': 1}
        checks['status_matches_selected_mode'] = 'FOA' in page.locator('#localStatus').inner_text()
        checks['audio_runs_without_autoplay_override'] = initial['audioState'] == 'running'
        checks['full_splats_and_sources'] = initial['renderedSplats'] == 1801960 and initial['sourceCount'] == 13
        volume(35)
        page.wait_for_timeout(600)
        checks['foa_has_actual_output'] = max(snapshot()['rms']) > 1e-5
        page.locator('#spatialMode').select_option('native-hrtf')
        page.wait_for_timeout(600)
        native = snapshot()
        checks['switch_routes_exclusively'] = native['routeGains']['native'] > .999 and native['routeGains']['foa'] < .001
        checks['native_has_actual_output'] = max(native['rms']) > 1e-5
        # Use real keyboard events instead of changing the camera through debug APIs.
        before = snapshot()['pose']
        page.keyboard.down('w')
        page.wait_for_timeout(700)
        page.keyboard.up('w')
        after = snapshot()['pose']
        checks['keyboard_moves_viewpoint'] = sum((a-b)**2 for a,b in zip(before,after)) > .01
        page.locator('#goToOrigin').click()
        checks['reset_returns_to_origin'] = sum(v*v for v in snapshot()['pose']) < 1e-8
        page.locator('#toggleVolumeAudio').click()
        checks['point_source_toggle'] = snapshot()['areaMode'] is False
        page.locator('#toggleVolumeAudio').click()
        checks['area_source_toggle'] = snapshot()['areaMode'] is True
        page.locator('#localSolo').click()
        page.wait_for_timeout(600)
        solo = snapshot()
        checks['solo_mutes_other_sources'] = all(s['nativeGain'] < 1e-7 for s in solo['sources'] if s['label'] != 'fountain')
        page.locator('#localSolo').click()
        page.locator('#togglePlay').click()
        page.wait_for_function("window.sonoDebug.snapshot().audioState === 'suspended'", timeout=5000)
        checks['pause_from_ui'] = snapshot()['audioState'] == 'suspended'
        page.locator('#togglePlay').click()
        page.wait_for_function("window.sonoDebug.snapshot().audioState === 'running'", timeout=5000)
        checks['resume_from_ui'] = snapshot()['audioState'] == 'running'
        print('Initial controls checked; reloading full scene.', flush=True)
        volume(0)
        load()
        reloaded = snapshot()
        observations['reloaded'] = reloaded
        checks['reload_preserves_mute'] = max(reloaded['rms']) < 1e-7
        checks['reload_has_exactly_13_sources'] = reloaded['sourceCount'] == 13
        volume(35)
        page.wait_for_timeout(700)
        checks['reload_audio_recovers'] = max(snapshot()['rms']) > 1e-5
        page.locator('#localTour').click()
        page.wait_for_timeout(1500)
        checks['automatic_tour_moves'] = abs(snapshot()['pose'][2]) > .2
        page.locator('#localTour').click()
        page.locator('#goToOrigin').click()
        checks['no_script_errors'] = not errors
        checks['no_failed_requests'] = not failed
        checks['offline_runtime'] = not external
        page.screenshot(path=str(ROOT / 'evidence/acceptance-final.png'))
        report = {'timestamp_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'app_sha256': hashlib.sha256((ROOT/'app/index.html').read_bytes()).hexdigest(),
                  'browser_autoplay_override': False, 'checks': checks, 'all_passed': all(checks.values()),
                  'observations': observations, 'errors': errors, 'external_requests': external, 'failed_requests': failed,
                  'scope': 'Local pre-generated scene viewer. No new-image generation or paper metric reproduction claimed.'}
        (ROOT/'evidence/acceptance-validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
        print(json.dumps(checks, indent=2), flush=True)
        browser.close()
    assert all(checks.values()), 'Inspect acceptance-validation.json'


if __name__ == '__main__':
    main()
