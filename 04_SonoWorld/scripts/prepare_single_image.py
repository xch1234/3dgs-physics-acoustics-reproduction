"""Run the official GeoCalib + MoGe preprocessing, without claiming outpainting."""
from pathlib import Path
import argparse, datetime, hashlib, json, os, sys, time, traceback

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('HF_HOME', str(ROOT/'.tools/model-cache/huggingface'))
os.environ.setdefault('TORCH_HOME', str(ROOT/'.tools/model-cache/torch'))
sys.path.insert(0, str(ROOT/'code/sonoworld'))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--device', choices=['cpu','cuda'], default='cpu')
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/fall-single-image')
    args=parser.parse_args()
    import torch
    import numpy as np
    from PIL import Image
    from sonoworld.core.config import load_config
    from sonoworld.core.stage import StageContext
    from sonoworld.stages.outpainting.flux_fill import FluxOutpaintingStage
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT/'code/sonoworld/test-inputs/fall.jpg'
    config = load_config(ROOT/'code/sonoworld/configs/default.yaml')
    config['runtime']['device'] = args.device
    if args.device == 'cuda':
        assert torch.cuda.is_available(), 'CUDA unavailable in this interpreter.'
        torch.cuda.reset_peak_memory_stats()
    ctx = StageContext(scene_root=output, config=config, device=args.device)
    stage = FluxOutpaintingStage()
    torch.set_num_threads(4)
    report = {'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'input': str(source.relative_to(ROOT)), 'input_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'device':args.device, 'moge_precision':'mixed_float16' if args.device=='cuda' else 'float32', 'torch':torch.__version__, 'status':'running',
              'scope':'Official image calibration and spherical projection only; FLUX inference is not run.',
              'moge_commit':'b942f00bdc2a2a23ebb474fbe034d487e6dcceec'}
    report_path=output/'preprocessing.json'
    report_path.write_text(json.dumps(report,indent=2),encoding='utf8')
    started=time.monotonic()
    try:
        print(f'Running official GeoCalib and MoGe on fall.jpg; device={args.device}.',flush=True)
        pano, mask = stage._prepare_fov_image(source, ctx)
        pano.save(output/'pano_init.png')
        Image.fromarray(mask.astype(np.uint8)*255).save(output/'inpaint_mask.png')
        report.update(status='complete', calibration=stage._last_projection_metadata,
                      panorama_size=list(pano.size), unknown_fraction=float(mask.mean()),
                      output_sha256={name:hashlib.sha256((output/name).read_bytes()).hexdigest()
                                     for name in ['pano_init.png','inpaint_mask.png']})
        assert 0 < mask.mean() < 1, 'Expected a partial panorama requiring synthesis'
        assert all(np.isfinite(v) for v in stage._last_projection_metadata.values())
    except Exception as exc:
        report.update(status='failed', error_type=type(exc).__name__, error=str(exc))
        traceback.print_exc()
        raise
    finally:
        if args.device == 'cuda':
            torch.cuda.synchronize()
            report['peak_allocated_bytes']=torch.cuda.max_memory_allocated()
            report['peak_reserved_bytes']=torch.cuda.max_memory_reserved()
        report['elapsed_seconds']=time.monotonic()-started
        report_path.write_text(json.dumps(report,indent=2),encoding='utf8')
        print(json.dumps(report,ensure_ascii=True,indent=2),flush=True)

if __name__=='__main__':main()
