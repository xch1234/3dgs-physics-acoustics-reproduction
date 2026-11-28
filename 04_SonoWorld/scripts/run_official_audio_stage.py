"""Execute the official candidate-generation stage on explicitly manual inputs."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import shutil
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('HF_HOME', str(ROOT / '.tools/model-cache/huggingface'))
os.environ.setdefault('TORCH_HOME', str(ROOT / '.tools/model-cache/torch'))
os.environ.setdefault('HF_HUB_OFFLINE', '1')
sys.path.insert(0, str(ROOT / 'code/sonoworld'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    import torch
    import torchaudio
    import soundfile as sf
    import numpy as np
    from sonoworld.core.stage import StageContext
    from sonoworld.stages.audio_generation.mmaudio import MMAudioGenerationStage
    from sonoworld.stages.audio_spatialization.point_cluster_omni import PointClusterOmniSpatializationStage
    torch.set_num_threads(4)
    torch.manual_seed(20261129)
    scene = ROOT / 'outputs/fall-audio-stage'
    prior = ROOT / 'outputs/fall-local'
    scene.mkdir(parents=True, exist_ok=True)
    report_path = scene / 'execution.json'
    if report_path.exists() and json.loads(report_path.read_text(encoding='utf8')).get('status') == 'complete':
        raise SystemExit('Completed stage output already exists; preserve it instead of regenerating silently.')
    for folder in ['segmentation', 'visual_scene']:
        shutil.copytree(prior / folder, scene / folder, dirs_exist_ok=True)
    (scene / 'understanding').mkdir(exist_ok=True)
    prompt = json.loads((ROOT / 'outputs/audio-probe/generation.json').read_text(encoding='utf8'))['prompt']
    manual = {'backend': 'manual_annotation', 'gpt_run': False,
              'objects': [{'label': 'waterfall', 'grounding_label': 'waterfall',
                           'diffusion_prompt': prompt, 'source_type': 'area',
                           'peak_db': -18.0, 'should_generate_audio': True}],
              'global_sounds': []}
    (scene / 'understanding/metadata.json').write_text(json.dumps(manual, indent=2), encoding='utf8')
    config = {'runtime': {'device': 'cpu'}, 'stages': {
        'audio_generation': {'num_candidates': 3, 'seconds_total': 8.0, 'sample_rate': 48000,
                             'model_path': str(ROOT / '.tools/model-cache/mmaudio'),
                             'model_variant': 'large_44k_v2', 'steps': 25, 'guidance_scale': 7.5,
                             'full_precision': True, 'wav_backend': 'soundfile'},
        'spatial_config': {'seed': 20261129, 'use_normals': False}}}
    (scene / 'run-config.json').write_text(json.dumps(config, indent=2), encoding='utf8')
    report = {'status': 'running', 'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'device': 'cpu', 'torch': torch.__version__, 'torchaudio': torchaudio.__version__,
              'seed': 20261129, 'official_six_stage_complete': False,
              'scope': 'Official stages 5 and 6 executed on manual description/mask and local MoGe geometry; stages 1-4 are not reproduced.',
              'io_adaptation': 'soundfile PCM_16 WAV writer; inference, gain, clamp and torchaudio resample unchanged',
              'inputs_sha256': {str(p.relative_to(scene)): digest(p) for p in
                               [scene / 'understanding/metadata.json', scene / 'segmentation/summary.json',
                                scene / 'segmentation/waterfall-pano.png', scene / 'visual_scene/points.npy',
                                scene / 'visual_scene/panorama_depth.npy']}}
    def save():
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    save()
    started = time.monotonic()
    try:
        ctx = StageContext(scene_root=scene, config=config, device='cpu')
        print('Running official MMAudioGenerationStage: 3 candidates, 25 steps, 48 kHz.', flush=True)
        audio_result = MMAudioGenerationStage().run(ctx)
        report['audio_stage_status'] = audio_result.status
        report['audio_stage_seconds'] = time.monotonic() - started
        save()
        print('Audio stage returned; validating all three candidates.', flush=True)
        summary = json.loads((scene / 'audio/summary.json').read_text(encoding='utf8'))
        assert len(summary['items']) == 1
        candidates = summary['items'][0]['candidates']
        assert len(candidates) == 3
        measurements = []
        for item in candidates:
            path = scene / item['path']['path']
            data, sr = sf.read(path)
            measurements.append({'path': str(path.relative_to(scene)), 'sha256': digest(path),
                                 'sample_rate': sr, 'duration': len(data) / sr,
                                 'rms': float(np.sqrt(np.mean(data ** 2))),
                                 'peak': float(np.max(np.abs(data))), 'finite': bool(np.isfinite(data).all())})
        checks = {'three_distinct_candidates': len({m['sha256'] for m in measurements}) == 3,
                  'all_48000_hz': all(m['sample_rate'] == 48000 for m in measurements),
                  'eight_seconds': all(7.9 < m['duration'] < 8.2 for m in measurements),
                  'finite_non_silent': all(m['finite'] and m['rms'] > 1e-5 for m in measurements),
                  'peak_gain_applied': all(0 < m['peak'] < 0.16 for m in measurements),
                  'audio_stage_done': audio_result.status == 'done'}
        spatial_result = PointClusterOmniSpatializationStage().run(ctx)
        checks['spatial_stage_done'] = spatial_result.status == 'done'
        choices = json.loads((scene / 'spatial/choice.json').read_text(encoding='utf8'))
        checks['one_bound_source'] = len(choices) == 1 and choices[0]['class_label'] == 'waterfall'
        report.update(status='complete' if all(checks.values()) else 'validation_failed',
                      candidates=measurements, checks=checks, spatial_stage=spatial_result.metadata)
        assert all(checks.values()), checks
    except Exception as exc:
        report.update(status='failed', error_type=type(exc).__name__, error=str(exc))
        traceback.print_exc()
        raise
    finally:
        report['elapsed_seconds'] = time.monotonic() - started
        save()
        print(json.dumps(report, ensure_ascii=True, indent=2), flush=True)


if __name__ == '__main__':
    main()
