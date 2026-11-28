"""Independently inspect generated samples and exercise Edge media playback."""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import platform
import sys

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools/python'))
from playwright.sync_api import sync_playwright


def main():
    wav = ROOT / 'outputs/audio-probe/waterfall-generated.wav'
    samples, rate = sf.read(wav)
    fullscale = np.abs(samples) >= 1
    transitions = np.diff(np.r_[False, fullscale, False].astype(int))
    runs = np.flatnonzero(transitions == -1) - np.flatnonzero(transitions == 1)
    report = {
        'audio_sha256': hashlib.sha256(wav.read_bytes()).hexdigest(),
        'sample_rate': rate, 'samples': len(samples),
        'duration_seconds': len(samples) / rate,
        'peak': float(np.abs(samples).max()),
        'rms': float(np.sqrt(np.mean(samples ** 2))),
        'dc_offset': float(samples.mean()),
        'fullscale_samples': int(fullscale.sum()),
        'fullscale_fraction': float(fullscale.mean()),
        'longest_fullscale_run': int(runs.max()) if len(runs) else 0,
        'quality_note': 'Full-scale samples are present; BigVGAN uses tanh output. Raw output is preserved. These checks do not establish subjective audio quality or semantic accuracy.',
    }
    html = '<button id="play">Play</button><audio id="audio" controls src="/probe.wav"></audio><script>document.querySelector("#play").onclick=()=>document.querySelector("audio").play()</script>'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
            headless=True)
        page = browser.new_page()
        page.route('http://127.0.0.1:8767/probe.wav', lambda route: route.fulfill(path=str(wav), content_type='audio/wav'))
        page.route('http://127.0.0.1:8767/probe-check', lambda route: route.fulfill(body=html, content_type='text/html'))
        page.goto('http://127.0.0.1:8767/probe-check')
        page.wait_for_function('document.querySelector("audio").readyState >= 2')
        page.click('#play')
        page.wait_for_function('document.querySelector("audio").ended', timeout=20000)
        report['browser_playback'] = page.evaluate('''() => {
            const a = document.querySelector('audio');
            return {ended:a.ended, seconds:a.currentTime, duration:a.duration,
                    error:a.error?.message ?? null, muted:a.muted};
        }''')
        browser.close()
    generation = json.loads((wav.parent / 'generation.json').read_text(encoding='utf8'))
    checks = {
        'provenance_hash_matches': report['audio_sha256'] == generation['audio_sha256'],
        'mono_44100': samples.ndim == 1 and rate == 44100,
        'finite': bool(np.isfinite(samples).all()),
        'duration': 7.8 < report['duration_seconds'] < 8.2,
        'non_silent': report['rms'] > 1e-5,
        'browser_played_to_end': report['browser_playback']['ended'],
        'browser_no_decode_error': report['browser_playback']['error'] is None,
    }
    report.update(checks=checks, structural_and_playback_checks_passed=all(checks.values()))
    (ROOT / 'evidence/audio-probe-validation.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    packages = ['torch', 'numpy', 'scipy', 'soundfile', 'mmaudio', 'open_clip_torch',
                'timm', 'huggingface-hub', 'transformers', 'librosa', 'numba',
                'llvmlite', 'einops', 'torchdiffeq', 'av', 'hydra-core', 'omegaconf',
                'opencv-python', 'plyfile', 'kornia', 'trimesh']
    versions = {}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    environment = {'python': platform.python_version(), 'platform': platform.platform(),
                   'packages': versions,
                   'scope': 'Observed versions from successful CPU probe; not a complete official environment lock. Venv inherits system-site-packages.'}
    (ROOT / 'evidence/generation-environment.json').write_text(json.dumps(environment, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))
    assert all(checks.values())


if __name__ == '__main__':
    main()
