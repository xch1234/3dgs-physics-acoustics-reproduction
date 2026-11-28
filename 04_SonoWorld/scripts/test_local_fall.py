"""Validate the local alternative's geometry, real rendering and spatial audio."""
from pathlib import Path
import base64
import hashlib
import json
import math
import sys
import numpy as np
from PIL import Image
from plyfile import PlyData

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools/python'))
from playwright.sync_api import sync_playwright


def main():
    output = ROOT / 'outputs/fall-local'
    report = json.loads((output / 'local-build.json').read_text(encoding='utf8'))
    spatial = json.loads((output / 'spatial/summary.json').read_text(encoding='utf8'))
    checks = {}
    points = np.load(output / 'visual_scene/points.npy')
    depth = np.load(output / 'visual_scene/panorama_depth.npy')
    mask = np.array(Image.open(output / 'segmentation/waterfall-pano.png')) > 0
    # Independent reproduction of area weights; normals explicitly disabled.
    phi = np.arange(depth.shape[0])[:, None] / depth.shape[0] * np.pi
    weights = np.minimum(depth ** 2 * np.sin(phi), 1e5)[mask]
    expected_pano = (points[mask] * (weights / weights.sum())[:, None]).sum(0)
    centroid = np.array(report['source_centroid_viewer'])
    checks['centroid_matches_mask_and_depth'] = bool(np.allclose(centroid, expected_pano[[1, 2, 0]], atol=1e-4))
    checks['finite_observed_source_geometry'] = bool(np.isfinite(points[mask]).all() and (depth[mask] > 0).all())
    checks['no_unseen_geometry_claimed'] = report['official_six_stage_complete'] is False and report['observed_panorama_fraction'] < 0.2
    checks['gaussian_count'] = len(PlyData.read(str(output / 'geometry/gaussian.ply'))['vertex']) == report['gaussian_count'] > 10000
    checks['artifact_hashes_match'] = all(hashlib.sha256((output / name).read_bytes()).hexdigest() == digest for name, digest in report['artifacts_sha256'].items())
    source = spatial['sources'][0]
    cloud = source['point_cloud']
    checks['official_spatial_stage_exported_cluster'] = cloud['num_downsampled_points'] > 20 and cloud['num_full_points'] >= cloud['num_downsampled_points']
    errors, failures, external = [], [], []
    measurements = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', headless=True,
            args=['--enable-gpu', '--use-angle=d3d11'])
        context = browser.new_context(viewport={'width':1440, 'height':900}, device_scale_factor=1)
        def route(request):
            if request.request.url.startswith('http://127.0.0.1:8767/'):
                request.continue_()
            else:
                external.append(request.request.url)
                request.abort()
        context.route('**/*', route)
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: failures.append({'url':r.url,'status':r.status}) if r.status >= 400 else None)
        page.goto('http://127.0.0.1:8767/fall.html', wait_until='networkidle')
        page.locator('#loadGaussianScene').click()
        page.wait_for_function('window.sonoDebug?.snapshot().ready && window.sonoDebug.snapshot().sourceCount===1', timeout=120000)
        page.wait_for_timeout(1500)
        initial = page.evaluate('window.sonoDebug.snapshot()')
        checks['actual_splats_rendered'] = initial['renderedSplats'] == report['gaussian_count']
        checks['correct_scene_source'] = initial['sources'][0]['label'] == 'waterfall'
        checks['playback_from_user_gesture'] = initial['audioState'] == 'running'
        page.screenshot(path=str(ROOT / 'evidence/fall-local-front.png'))
        page.evaluate('window.sonoDebug.setPose([0.35,0,0])')
        page.wait_for_timeout(500)
        page.screenshot(path=str(ROOT / 'evidence/fall-local-offset.png'))
        page.evaluate('window.sonoDebug.setArea(false)')
        def measure(name, distance, yaw):
            pos = (centroid + [0, 0, distance]).tolist()
            page.evaluate('p => window.sonoDebug.setPose(p.pos,p.yaw)', {'pos':pos,'yaw':yaw})
            page.wait_for_timeout(400)
            samples = []
            for _ in range(16):
                samples.append(page.evaluate('window.sonoDebug.snapshot().rms'))
                page.wait_for_timeout(100)
            snapshot = page.evaluate('window.sonoDebug.snapshot()')
            rms = [math.sqrt(sum(s[i] ** 2 for s in samples) / len(samples)) for i in range(2)]
            measurements[name] = {'rms':rms,'gain':snapshot['sources'][0]['nativeGain'],'position':pos,'yaw':yaw}
            return rms
        far = measure('far', 6, 0)
        near = measure('near', 1.5, 0)
        checks['distance_gain_fourfold'] = abs(measurements['near']['gain'] / measurements['far']['gain'] - 4) < 0.02
        checks['near_output_louder'] = sum(near) > sum(far) * 2
        left = measure('left', 3, -math.pi/2)
        right = measure('right', 3, math.pi/2)
        checks['left_ear_dominant_when_source_left'] = left[0] > left[1] * 1.1
        checks['right_ear_dominant_when_source_right'] = right[1] > right[0] * 1.1
        page.locator('#togglePlay').click()
        page.wait_for_timeout(200)
        checks['pause'] = page.evaluate('window.sonoDebug.snapshot().audioState') == 'suspended'
        page.locator('#togglePlay').click()
        page.wait_for_timeout(300)
        checks['resume'] = page.evaluate('window.sonoDebug.snapshot().audioState') == 'running'
        page.evaluate('window.sonoDebug.setPose([0,0,0]);window.sonoDebug.setArea(true);window.sonoDebug.resetStats()')
        page.keyboard.down('KeyW')
        page.wait_for_timeout(500)
        page.keyboard.up('KeyW')
        checks['keyboard_moves_viewpoint'] = page.evaluate('window.sonoDebug.snapshot().pose[2]') < -0.005
        page.locator('#goToOrigin').click()
        checks['reset_camera'] = max(abs(x) for x in page.evaluate('window.sonoDebug.snapshot().pose')) < 1e-6
        print('Geometry and interaction checks complete.', flush=True)
        recording = page.evaluate('window.sonoDebug.recordTour(16,true)')
        video = base64.b64decode(recording.split(';base64,',1)[1], validate=True)
        assert video.startswith(bytes.fromhex('1a45dfa3'))
        (ROOT / 'evidence/fall-local-walkthrough.webm').write_bytes(video)
        checks['no_page_errors'] = not errors
        checks['no_failed_requests'] = not failures
        checks['runtime_offline'] = not external
        final = page.evaluate('window.sonoDebug.snapshot()')
        checks['observed_output_below_fullscale'] = final['peak'] < 0.99
        result = {'checks':checks,'all_passed':all(checks.values()),'initial':initial,'final':final,
                  'measurements':measurements,'errors':errors,'failed_requests':failures,'external_requests':external,
                  'scope':'Local single-view alternative only; not end-to-end official generation or subjective audio evaluation.'}
        (ROOT / 'evidence/fall-local-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2), encoding='utf8')
        print(json.dumps(result,ensure_ascii=True,indent=2), flush=True)
        browser.close()
    assert all(checks.values()), 'See evidence/fall-local-validation.json'


if __name__ == '__main__':
    main()
