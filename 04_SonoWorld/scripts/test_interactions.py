"""Validate real playback, pose response and a continuous local demo session."""
from pathlib import Path
import base64, json, math, statistics, sys, time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/python'))
from playwright.sync_api import sync_playwright

def main():
    errors=[];failed=[];external=[];checks={};measurements={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True,args=['--autoplay-policy=no-user-gesture-required','--enable-gpu','--use-angle=d3d11'])
        context=browser.new_context(viewport={'width':1440,'height':900},device_scale_factor=1)
        def route(r):
            if r.request.url.startswith('http://127.0.0.1:8767/'):r.continue_()
            else:external.append(r.request.url);r.abort()
        context.route('**/*',route)
        page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('response',lambda r:failed.append({'url':r.url,'status':r.status}) if r.status>=400 else None)
        page.goto('http://127.0.0.1:8767/',wait_until='networkidle')
        page.locator('#loadGaussianScene').click()
        page.wait_for_function('window.sonoDebug && window.sonoDebug.snapshot().ready && window.sonoDebug.snapshot().sourceCount===13',timeout=120000)
        page.wait_for_timeout(2500)
        checks['full_scene_and_13_sources']=True
        page.locator('#localSolo').click()
        page.evaluate('window.sonoDebug.setArea(false)')
        def pose(name,position,yaw):
            page.evaluate('p=>window.sonoDebug.setPose(p.position,p.yaw)',{'position':position,'yaw':yaw})
            page.wait_for_timeout(600)
            samples=[]
            for _ in range(16):
                samples.append(page.evaluate('window.sonoDebug.snapshot().rms'))
                page.wait_for_timeout(100)
            rms=[math.sqrt(sum(s[i]**2 for s in samples)/len(samples)) for i in range(2)]
            snapshot=page.evaluate('window.sonoDebug.snapshot()')
            measurements[name]={'rms':rms,'gain':next(s['nativeGain'] for s in snapshot['sources'] if s['label']=='fountain'),'pose':position,'yaw':yaw}
            return rms
        # Keep direction/elevation fixed while changing only source-listener distance.
        x,y,z=0.4299969077,-0.5360535383,-2.4017860889
        far=pose('far',[x,y,z+6],0)
        near=pose('near',[x,y,z+1.5],0)
        checks['distance_gain_ratio_4x']=abs(measurements['near']['gain']/measurements['far']['gain']-4)<0.02
        checks['near_audio_louder']=sum(near)>sum(far)*2
        left=pose('source_left',[x,y,z+3],-math.pi/2)
        right=pose('source_right',[x,y,z+3],math.pi/2)
        checks['left_source_louder_left_ear']=left[0]>left[1]*1.1
        checks['right_source_louder_right_ear']=right[1]>right[0]*1.1
        # Pause/resume is checked through the actual UI and AudioContext state.
        page.locator('#togglePlay').click();page.wait_for_timeout(300)
        checks['pause']=page.evaluate('window.sonoDebug.snapshot().audioState')=='suspended'
        page.locator('#togglePlay').click();page.wait_for_timeout(400)
        checks['resume']=page.evaluate('window.sonoDebug.snapshot().audioState')=='running'
        # The original filter mode is kept as a labelled experimental comparison.
        page.locator('#spatialMode').select_option('official-foa');page.wait_for_timeout(700)
        official=page.evaluate('window.sonoDebug.snapshot()')
        checks['official_foa_mode_connected']=official['filterCount']==4 and max(official['rms'])>1e-7
        page.locator('#spatialMode').select_option('native-hrtf')
        page.locator('#localSolo').click()
        page.evaluate('window.sonoDebug.setArea(true);window.sonoDebug.setPose([0,0,0]);window.sonoDebug.resetStats()')
        page.wait_for_timeout(1000)
        print('Controls and direction checks complete: '+json.dumps(checks),flush=True)
        # Actual WebGL canvas and actual WebAudio output, not a synthetic video.
        recording=page.evaluate('window.sonoDebug.recordTour(16,true)')
        # The MIME codec list itself contains a comma (vp8,opus).
        # Split on the base64 delimiter, not the first comma in the data URL.
        video_bytes = base64.b64decode(recording.split(';base64,', 1)[1], validate=True)
        assert video_bytes.startswith(bytes.fromhex('1a45dfa3')), 'Missing WebM EBML header'
        (ROOT/'evidence/fountain-walkthrough.webm').write_bytes(video_bytes)
        print('Recorded a 16-second audio-visual walkthrough.',flush=True)
        stability=[]
        for i in range(6):
            page.wait_for_timeout(5000)
            snapshot=page.evaluate('window.sonoDebug.snapshot()')
            stability.append({'fps':snapshot['fps'],'rms':snapshot['rms'],'peak':snapshot['peak'],'audioState':snapshot['audioState']})
            if i in (2,5):print(f'Stability observation {5*(i+1)} / 30 seconds.',flush=True)
        checks['continuous_audio_context']=all(s['audioState']=='running' for s in stability)
        checks['nonzero_output_in_observations']=all(max(s['rms'])>1e-5 for s in stability)
        checks['observed_output_peak_below_full_scale']=all(s['peak']<0.99 for s in stability)
        checks['no_script_errors']=not errors
        checks['no_failed_requests']=not failed
        checks['all_runtime_requests_local']=not external
        page.screenshot(path=str(ROOT/'evidence/fountain-final.png'))
        final=page.evaluate('window.sonoDebug.snapshot()')
        result={'checks':checks,'all_passed':all(checks.values()),'measurements':measurements,'stability':stability,'final':final,'errors':errors,'failed_requests':failed,'external_requests':external,'scope':'Real local browser test; sampled output is not a subjective listening or audio-underrun study.'}
        (ROOT/'evidence/interaction-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({'checks':checks,'measurements':measurements,'final_fps':final['fps'],'observed_peak':final['peak']},ensure_ascii=True),flush=True)
        browser.close()
        assert all(checks.values()),'Inspect interaction-validation.json'

if __name__=='__main__':main()
