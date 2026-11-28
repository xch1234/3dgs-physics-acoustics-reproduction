"""Measure real CUDA availability and MoGe inference on the laptop GPU."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import time

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('HF_HOME', str(ROOT / '.tools/model-cache/huggingface'))
os.environ.setdefault('TORCH_HOME', str(ROOT / '.tools/model-cache/torch'))
os.environ.setdefault('HF_HUB_OFFLINE', '1')


def main():
    import torch
    import numpy as np
    from PIL import Image
    report = {'timestamp_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'torch': torch.__version__, 'torch_file': torch.__file__,
              'cuda_runtime': torch.version.cuda, 'cuda_available': torch.cuda.is_available(),
              'scope': 'Actual CUDA and MoGe inference only; does not prove full SonoWorld fits in VRAM.',
              'attempts': []}
    destination = ROOT / 'evidence/cuda-moge-validation.json'
    def save():
        destination.write_text(json.dumps(report, indent=2), encoding='utf8')
    save()
    assert torch.cuda.is_available(), 'CUDA PyTorch is not available in this interpreter.'
    prop = torch.cuda.get_device_properties(0)
    report.update(gpu=prop.name, gpu_total_bytes=prop.total_memory)
    from moge.model.v2 import MoGeModel
    torch.set_num_threads(4)
    source = ROOT / 'code/sonoworld/test-inputs/fall.jpg'
    image = np.array(Image.open(source).convert('RGB'))
    report['input_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    print('Loading MoGe onto ' + prop.name, flush=True)
    started = time.monotonic()
    model = MoGeModel.from_pretrained('Ruicheng/moge-2-vitl-normal').eval().to('cuda')
    report['model_load_seconds'] = time.monotonic() - started
    tensor = torch.from_numpy(image).permute(2,0,1).float().to('cuda') / 255
    success = False
    for level in [9, 0]:
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        started = time.monotonic()
        print(f'Running MoGe at resolution_level={level}, mixed precision.', flush=True)
        try:
            with torch.inference_mode():
                output = model.infer(tensor, use_fp16=True, resolution_level=level)
            torch.cuda.synchronize()
            duration = time.monotonic() - started
            arrays = {name: value.cpu().numpy() for name, value in output.items()}
            del output
            destination_npz = ROOT / 'outputs/fall-local/geometry/moge-cuda-predictions.npz'
            np.savez_compressed(destination_npz, **arrays)
            cpu = np.load(ROOT / 'outputs/fall-local/geometry/moge-predictions.npz')
            valid = arrays['mask'] & cpu['mask'] & np.isfinite(arrays['depth']) & np.isfinite(cpu['depth']) & (cpu['depth'] > 0)
            relative_error = np.abs(arrays['depth'][valid] - cpu['depth'][valid]) / cpu['depth'][valid]
            attempt = {'resolution_level': level, 'status': 'complete', 'seconds': duration,
                       'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
                       'peak_reserved_bytes': torch.cuda.max_memory_reserved(),
                       'valid_pixels': int(valid.sum()), 'depth_shape': list(arrays['depth'].shape),
                       'cpu_depth_relative_error_median': float(np.median(relative_error)),
                       'cpu_depth_relative_error_p95': float(np.percentile(relative_error,95)),
                       'finite_valid_points': bool(np.isfinite(arrays['points'][valid]).all())}
            report['attempts'].append(attempt)
            success = attempt['finite_valid_points'] and attempt['valid_pixels'] > 10000
            break
        except torch.cuda.OutOfMemoryError as exc:
            report['attempts'].append({'resolution_level':level,'status':'out_of_memory','error':str(exc),
                                      'seconds':time.monotonic()-started,
                                      'peak_allocated_bytes':torch.cuda.max_memory_allocated()})
            save()
    report['inference_passed'] = success
    save()
    print(json.dumps(report, indent=2), flush=True)
    assert success, 'See recorded GPU memory failure.'


if __name__ == '__main__':
    main()
