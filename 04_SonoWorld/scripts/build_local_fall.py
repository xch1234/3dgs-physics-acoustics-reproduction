"""Local single-view alternative: inferred geometry + manual mask + real audio.

This deliberately does NOT mark the official six-stage pipeline complete.
No unseen panorama content or Marble reconstruction is produced.
"""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('HF_HOME', str(ROOT / '.tools/model-cache/huggingface'))
os.environ.setdefault('TORCH_HOME', str(ROOT / '.tools/model-cache/torch'))
os.environ.setdefault('HF_HUB_OFFLINE', '1')
sys.path.insert(0, str(ROOT / 'code/sonoworld'))

import numpy as np
from PIL import Image, ImageDraw
from plyfile import PlyData, PlyElement


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gaussian_ply(path, points, rgb, depth, valid, intrinsics):
    """Initialize isotropic Gaussian surfels, without multi-view optimization."""
    height, width = depth.shape
    stride = 2
    sample = valid[::stride, ::stride]
    xyz = points[::stride, ::stride][sample]
    colors = rgb[::stride, ::stride][sample].astype(np.float32) / 255
    # Radius follows the pixel footprint; this is a local approximation.
    footprint = depth[::stride, ::stride][sample] / (intrinsics[0, 0] * width)
    radius = np.maximum(footprint * stride * 0.65, 1e-5)
    names = ['x', 'y', 'z', 'nx', 'ny', 'nz', 'f_dc_0', 'f_dc_1', 'f_dc_2',
             'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3']
    data = np.zeros(len(xyz), dtype=[(name, '<f4') for name in names])
    for i, name in enumerate(['x', 'y', 'z']):
        data[name] = xyz[:, i]
        data['f_dc_' + str(i)] = (colors[:, i] - 0.5) / 0.28209479177387814
        data['scale_' + str(i)] = np.log(radius)
    data['opacity'] = np.log(0.95 / 0.05)
    data['rot_0'] = 1
    path.parent.mkdir(parents=True, exist_ok=True)
    PlyData([PlyElement.describe(data, 'vertex')], text=False).write(str(path))
    return len(xyz)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--recompute-geometry', action='store_true')
    args = parser.parse_args()
    started = time.monotonic()
    output = ROOT / 'outputs/fall-local'
    app = ROOT / 'app/local-scenes/fall'
    source = ROOT / 'code/sonoworld/test-inputs/fall.jpg'
    for folder in ['inputs', 'geometry', 'segmentation', 'visual_scene', 'audio/assets']:
        (output / folder).mkdir(parents=True, exist_ok=True)
    rgb_image = Image.open(source).convert('RGB')
    rgb = np.array(rgb_image)
    height, width = rgb.shape[:2]
    rgb_image.save(output / 'inputs/input.png')
    cache = output / 'geometry/moge-predictions.npz'
    cache_meta = cache.with_suffix('.json')
    input_sha = sha(source)
    if cache.exists() and not args.recompute_geometry:
        meta = json.loads(cache_meta.read_text(encoding='utf8'))
        if meta['input_sha256'] != input_sha or meta['cache_sha256'] != sha(cache):
            raise ValueError('Geometry cache/input mismatch; use --recompute-geometry.')
        print('Using verified MoGe geometry cache.', flush=True)
    else:
        import torch
        from moge.model.v2 import MoGeModel
        torch.set_num_threads(4)
        print('Inferring dense MoGe points, depth and normals on CPU FP32.', flush=True)
        t = time.monotonic()
        model = MoGeModel.from_pretrained('Ruicheng/moge-2-vitl-normal').eval().to('cpu')
        tensor = torch.from_numpy(rgb.copy()).permute(2, 0, 1).float() / 255
        with torch.inference_mode():
            predictions = model.infer(tensor, use_fp16=False)
        np.savez_compressed(cache, **{k: v.cpu().numpy() for k, v in predictions.items()})
        meta = {'input_sha256': input_sha, 'cache_sha256': sha(cache),
                'model': 'Ruicheng/moge-2-vitl-normal', 'device': 'cpu',
                'precision': 'float32', 'resolution_level': 9,
                'moge_commit': 'b942f00bdc2a2a23ebb474fbe034d487e6dcceec',
                'elapsed_seconds': time.monotonic() - t}
        write_json(cache_meta, meta)
        del model, tensor, predictions
    with np.load(cache) as values:
        points = values['points'].copy()
        depth = values['depth'].copy()
        intrinsics = values['intrinsics'].copy()
        valid = values['mask'].copy().astype(bool)
    valid &= np.isfinite(points).all(-1) & np.isfinite(depth) & (depth > 0)
    # Scene units are deliberately normalized, NOT measured physical meters.
    scale = 6.0 / float(np.median(depth[valid]))
    points *= scale
    depth *= scale
    # Independent Gaussian surfels do not form triangles across depth edges.
    gaussian_count = gaussian_ply(output / 'geometry/gaussian.ply', points, rgb, depth, valid, intrinsics)
    # Keep pixels with no predicted geometry as a separately labelled 2D
    # distant backdrop. Never add them to the inferred point/depth maps.
    backdrop = np.dstack([rgb, (~valid).astype('uint8') * 255])
    Image.fromarray(backdrop).save(output / 'geometry/distant-backdrop.png')

    # Visually annotated visible waterfall only. This is NOT SAM3 output.
    polygon = [(0.422, 0.421), (0.477, 0.420), (0.485, 0.457),
               (0.479, 0.529), (0.480, 0.591), (0.493, 0.633),
               (0.447, 0.649), (0.433, 0.601), (0.430, 0.537),
               (0.424, 0.476)]
    mask_image = Image.new('L', (width, height))
    ImageDraw.Draw(mask_image).polygon([(round(x * width), round(y * height)) for x, y in polygon], fill=255)
    mask_image.save(output / 'segmentation/manual-waterfall-perspective.png')
    overlay = rgb_image.copy().convert('RGBA')
    tint = Image.new('RGBA', rgb_image.size, (255, 50, 30, 0))
    tint.putalpha(mask_image.point(lambda x: int(x * 0.4)))
    Image.alpha_composite(overlay, tint).convert('RGB').save(output / 'segmentation/manual-mask-overlay.jpg')
    write_json(output / 'segmentation/annotation.json', {
        'method': 'Human-style polygon annotation by the coding agent after visual inspection',
        'automated_segmentation': False, 'sam3_run': False,
        'label': 'waterfall', 'normalized_vertices': polygon, 'input_sha256': input_sha})

    # Inverse-map an equirectangular grid into the observed perspective view.
    # Official pano XYZ becomes viewer YZX. Viewer = CV * [1,-1,-1].
    pano_h, pano_w = 512, 1024
    u, v = np.meshgrid(np.arange(pano_w) / pano_w, np.arange(pano_h) / pano_h)
    theta, phi = (1 - u) * 2 * np.pi, v * np.pi
    rays = np.stack([np.sin(phi) * np.cos(theta), np.sin(phi) * np.sin(theta), np.cos(phi)], -1).astype('float32')
    cv_rays = np.stack([rays[..., 1], -rays[..., 2], -rays[..., 0]], -1)
    front = cv_rays[..., 2] > 1e-6
    denom = np.where(front, cv_rays[..., 2], 1)
    ix = np.rint((intrinsics[0, 0] * cv_rays[..., 0] / denom + intrinsics[0, 2]) * width - 0.5).astype(int)
    iy = np.rint((intrinsics[1, 1] * cv_rays[..., 1] / denom + intrinsics[1, 2]) * height - 0.5).astype(int)
    inside = front & (ix >= 0) & (ix < width) & (iy >= 0) & (iy < height)
    ix, iy = np.clip(ix, 0, width - 1), np.clip(iy, 0, height - 1)
    observed = inside & valid[iy, ix]
    radial = np.zeros((pano_h, pano_w), 'float32')
    radial[observed] = depth[iy[observed], ix[observed]] / denom[observed]
    pano_points = radial[..., None] * rays
    np.save(output / 'visual_scene/panorama_depth.npy', radial)
    np.save(output / 'visual_scene/points.npy', pano_points)
    pano_rgb = np.zeros((pano_h, pano_w, 3), 'uint8')
    pano_rgb[observed] = rgb[iy[observed], ix[observed]]
    Image.fromarray(pano_rgb).save(output / 'visual_scene/observed-panorama.png')
    Image.fromarray(observed.astype('uint8') * 255).save(output / 'visual_scene/observed-mask.png')
    pano_mask = observed & (np.array(mask_image)[iy, ix] > 0)
    assert pano_mask.sum() > 20, 'Waterfall not projected into geometry.'
    Image.fromarray(pano_mask.astype('uint8') * 255).save(output / 'segmentation/waterfall-pano.png')
    write_json(output / 'segmentation/summary.json', {
        'backend': 'manual_polygon_projection', 'instances': [{
            'instance_id': 'waterfall_0', 'class_label': 'waterfall',
            'mask': {'path': 'segmentation/waterfall-pano.png'}}]})
    audio_source = ROOT / 'outputs/audio-probe/waterfall-generated.wav'
    audio_report = json.loads((audio_source.parent / 'generation.json').read_text(encoding='utf8'))
    assert sha(audio_source) == audio_report['audio_sha256']
    shutil.copy2(audio_source, output / 'audio/assets/waterfall-generated.wav')
    write_json(output / 'audio/summary.json', {
        'backend': 'existing_real_mmaudio_probe', 'sample_rate': 44100,
        'prompt_origin': 'Manual waterfall description, not GPT scene understanding',
        'items': [{'audio_id': 'waterfall_cpu', 'instance_id': 'waterfall_0',
                   'class_label': 'waterfall', 'grounding_label': 'waterfall',
                   'source_type': 'area', 'primary': {'path': 'audio/assets/waterfall-generated.wav'},
                   'peak_db': -18.0}]})
    from sonoworld.core.stage import StageContext
    from sonoworld.stages.audio_spatialization.point_cluster_omni import PointClusterOmniSpatializationStage
    ctx = StageContext(scene_root=output, config={'stages': {'spatial_config': {'seed': 20261128, 'use_normals': False}}}, device='cpu')
    print('Running the unmodified official spatial configuration stage.', flush=True)
    stage_result = PointClusterOmniSpatializationStage().run(ctx)
    assert stage_result.status == 'done'
    choice = json.loads((output / 'spatial/choice.json').read_text(encoding='utf8'))
    assert len(choice) == 1 and choice[0]['class_label'] == 'waterfall'

    # Export the stage's actual artifacts for the existing offline viewer.
    for folder in ['3d', 'render_cfg', 'audio']:
        (app / folder).mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, app / 'input.jpg')
    shutil.copy2(output / 'geometry/distant-backdrop.png', app / 'distant-backdrop.png')
    shutil.copy2(output / 'geometry/gaussian.ply', app / '3d/gaussian.ply')
    for item in choice:
        for key in ['pcd', 'pcd_points', 'pcd_points_down', 'pcd_weights']:
            reference = item.get(key)
            if reference:
                reference = reference.replace('\\', '/').removeprefix('spatial/')
                item[key] = reference
                dest = app / 'render_cfg' / reference
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(output / 'spatial' / reference, dest)
        # Upstream legacy audio refs remove audio/ prefix, retaining assets/.
        ref_audio = item['audio_path'].replace('\\', '/').removeprefix('audio/')
        item['audio_path'] = ref_audio
        dest = app / 'audio' / ref_audio
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output / 'audio' / ref_audio, dest)
    write_json(app / 'render_cfg/choice.json', choice)
    report = {
        'created_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'status': 'local_alternative_built', 'official_six_stage_complete': False,
        'input_sha256': input_sha, 'gaussian_count': gaussian_count,
        'scene_scale_factor': scale, 'units': 'Normalized scene units; not calibrated meters',
        'valid_perspective_pixels': int(valid.sum()), 'observed_panorama_fraction': float(observed.mean()),
        'waterfall_panorama_pixels': int(pano_mask.sum()),
        'intrinsics': intrinsics.tolist(), 'spatial_stage': stage_result.metadata,
        'source_centroid_viewer': choice[0]['centroid'],
        'geometry_inference': meta, 'elapsed_seconds': time.monotonic() - started,
        'methods': {'outpainting': 'Not run; unseen areas remain absent',
                    'understanding': 'Manual waterfall description',
                    'visual_scene': 'MoGe visible-surface Gaussian initialization; no training or Marble',
                    'distant_background': 'Original image pixels without inferred depth, shown as a separate 2D backdrop; no geometric reconstruction',
                    'segmentation': 'Manual polygon projected to the observed panorama',
                    'audio_generation': 'Previously executed official MMAudio CPU inference',
                    'spatial_config': 'Official PointClusterOmniSpatializationStage run on the above local inputs',
                    'playback': 'Browser HRTF default; not paper-identical Ambisonics'},
        'artifacts_sha256': {str(p.relative_to(output)).replace('\\', '/'): sha(p) for p in
                            [output / 'geometry/gaussian.ply', output / 'spatial/summary.json',
                             output / 'segmentation/waterfall-pano.png', output / 'audio/assets/waterfall-generated.wav']}}
    write_json(output / 'local-build.json', report)
    print(json.dumps(report, ensure_ascii=True, indent=2), flush=True)


if __name__ == '__main__':
    main()
