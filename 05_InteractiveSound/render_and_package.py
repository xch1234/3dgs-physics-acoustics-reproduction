"""CPU diagnostic rendering and checked light-pluck team handoff.

The input must come from the actual MPM job. Rendering is a local orthographic
Gaussian material-point diagnostic, not a photometrically trained 3DGS model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WIDTH, HEIGHT = 1200, 640


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_npz(path):
    with np.load(path, allow_pickle=False) as source:
        return {key: source[key].copy() for key in source.files}


def font(size=18):
    for name in ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/segoeui.ttf'):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def validate(out, release, trace):
    required = ('point_id', 'x_rest', 'x_release', 'v_release', 'fixed_mask', 'driven_mask')
    assert all(k in release for k in required), 'Missing release fields'
    n = len(release['point_id'])
    assert n and len(np.unique(release['point_id'])) == n
    for key in ('x_rest', 'x_release', 'v_release'):
        assert release[key].shape == (n, 3), (key, release[key].shape)
        assert np.isfinite(release[key]).all(), key
    for key in ('fixed_mask', 'driven_mask'):
        assert release[key].shape == (n,)
        assert np.any(release[key])
    t = np.asarray(trace['time_s'], float)
    x = np.asarray(trace['positions_m'])
    assert x.shape == (len(t), n, 3), x.shape
    assert len(t) >= 2 and np.isfinite(t).all() and np.all(np.diff(t) > 0)
    assert np.isfinite(x).all()
    assert np.allclose(x[0], release['x_rest'], atol=1e-7), 'Trajectory must start at rest'
    if 'velocities_m' in trace:
        assert trace['velocities_m'].shape == x.shape
        assert np.isfinite(trace['velocities_m']).all()
    # Support the more explicit spelling used by some solvers.
    if 'velocities_m_per_s' in trace:
        assert trace['velocities_m_per_s'].shape == x.shape
        assert np.isfinite(trace['velocities_m_per_s']).all()
    for key in ('mass_kg', 'volume_m3'):
        if key in release:
            assert release[key].shape == (n,) and np.all(release[key] > 0)
            assert np.isfinite(release[key]).all()
    displacement = release['x_release'] - release['x_rest']
    fixed = release['fixed_mask'].astype(bool)
    driven = release['driven_mask'].astype(bool)
    tip = release['x_rest'][:, 0] >= release['x_rest'][:, 0].max() - 1e-7
    scene = json.loads((out / 'scene.json').read_text(encoding='utf-8-sig'))
    release_t = release.get('release_time_s', release.get('time_s'))
    if release_t is None:
        release_t = scene.get('release_time_s', scene.get('actual_release_time_s'))
    assert release_t is not None, 'Actual release time is missing'
    release_t = float(np.asarray(release_t).reshape(-1)[0])
    assert t[0] <= release_t <= t[-1]
    before = max(0, int(np.searchsorted(t, release_t, side='right')) - 1)
    after = min(len(t)-1, int(np.searchsorted(t, release_t, side='left')))
    checks = dict(point_count=n, unique_ids=True, arrays_finite=True,
        original_material_points_preserved=True,
        root_max_displacement_mm=float(np.linalg.norm(displacement[fixed], axis=1).max()*1000),
        driven_mean_y_displacement_mm=float(displacement[driven, 1].mean()*1000),
        driven_min_y_displacement_mm=float(displacement[driven, 1].min()*1000),
        driven_max_y_displacement_mm=float(displacement[driven, 1].max()*1000),
        tip_mean_y_displacement_mm=float(displacement[tip, 1].mean()*1000),
        release_max_speed_m_per_s=float(np.linalg.norm(release['v_release'], axis=1).max()),
        fixed_particle_count=int(fixed.sum()), driven_particle_count=int(driven.sum()),
        actual_release_time_s=release_t, release_bracketing_trace_indices=[before, after],
        release_bracketing_trace_times_s=[float(t[before]), float(t[after])],
        trace_start_time_s=float(t[0]), trace_last_time_s=float(t[-1]),
        total_mass_kg=float(release['mass_kg'].sum()) if 'mass_kg' in release else None)
    if 'F_release' in release:
        f = release['F_release']
        assert f.shape == (n, 3, 3) and np.isfinite(f).all()
        checks['minimum_release_det_F'] = float(np.linalg.det(f).min())
        assert checks['minimum_release_det_F'] > 0
    return checks, scene, t, x, release_t


def projection(points):
    # A fixed oblique orthographic camera shows all three material coordinates.
    return np.column_stack((points[:, 0], points[:, 1]*.94 + points[:, 2]*.34))


def draw_gaussians(canvas, points, rest, fixed, driven, box, amplification=1.):
    # Rendering uses outer material samples only; export arrays keep every point.
    bounds = np.stack((rest.min(axis=0), rest.max(axis=0)))
    visible = np.any(np.isclose(rest, bounds[0], atol=1e-7) |
                     np.isclose(rest, bounds[1], atol=1e-7), axis=1)
    points, rest, fixed, driven = points[visible], rest[visible], fixed[visible], driven[visible]
    shown = rest + amplification*(points-rest)
    p = projection(shown)
    x0, y0, x1, y1 = box
    scale = min((x1-x0)/.15, (y1-y0)/.075)
    px = (x0+x1)/2 + p[:, 0]*scale
    py = (y0+y1)/2 - p[:, 1]*scale
    # Constant spherical kernels visualize material samples, not physical surface
    # covariances or a learned appearance. Keep this explicit in every movie.
    radius = max(2., min(7., .0018*scale))
    rgb = np.zeros((y1-y0, x1-x0, 3), np.float32)
    alpha_total = np.zeros(rgb.shape[:2], np.float32)
    order = np.argsort(shown[:, 2])
    colors = np.column_stack((.22+.45*(rest[:, 0]+.06)/.12,
                             np.full(len(rest), .47), np.full(len(rest), .68)))
    colors[fixed] = (.76, .23, .22)
    colors[driven] = (.18, .58, .35)
    for i in order:
        xx, yy = px[i]-x0, py[i]-y0
        lo_x, hi_x = max(0, int(xx-3*radius)), min(x1-x0, int(xx+3*radius)+1)
        lo_y, hi_y = max(0, int(yy-3*radius)), min(y1-y0, int(yy+3*radius)+1)
        if lo_x >= hi_x or lo_y >= hi_y:
            continue
        gy, gx = np.mgrid[lo_y:hi_y, lo_x:hi_x]
        a = .6*np.exp(-.5*((gx-xx)**2+(gy-yy)**2)/radius**2)
        sl = np.s_[lo_y:hi_y, lo_x:hi_x]
        rgb[sl] = rgb[sl]*(1-a[..., None]) + colors[i]*a[..., None]
        alpha_total[sl] = alpha_total[sl]*(1-a)+a
    pixels = (np.clip(rgb+(1-alpha_total[..., None]), 0, 1)*255).astype(np.uint8)
    canvas.paste(Image.fromarray(pixels), (x0, y0))


def frame(points, rest, fixed, driven, time_s, release_s, speed_note='Physical speed'):
    canvas = Image.new('RGB', (WIDTH, HEIGHT), 'white')
    draw_gaussians(canvas, points, rest, fixed, driven, (20, 100, 590, 560))
    draw_gaussians(canvas, points, rest, fixed, driven, (610, 100, 1180, 560), 15.)
    d = ImageDraw.Draw(canvas)
    d.text((22, 16), 'Plastic beam | 120 x 40 x 40 mm | fixed x-min face | +y pluck', fill='#151515', font=font(22))
    d.text((22, 51), f'{speed_note} | simulation t={time_s:.6f} s | release={release_s:.6f} s', fill='#353535', font=font(18))
    d.text((35, 92), 'Actual displacement x1', fill='#151515', font=font(18))
    d.text((625, 92), 'Diagnostic displacement x15', fill='#151515', font=font(18))
    d.text((22, 576), 'Red: clamped material | green: driven material | camera and scales remain fixed', fill='#353535', font=font(17))
    d.text((22, 608), 'Procedural material-point Gaussians / local CPU diagnostic renderer / no photo-trained 3DGS', fill='#353535', font=font(16))
    return canvas


def release_overlay(release, release_t):
    rest = release['x_rest']
    overlay = frame(release['x_release'], rest, release['fixed_mask'].astype(bool),
                    release['driven_mask'].astype(bool), release_t, release_t,
                    'Release snapshot / grey wireframe: rest; colored kernels: release')
    ghost = ImageDraw.Draw(overlay)
    corners = np.array([[x, y, z] for x in (rest[:, 0].min(), rest[:, 0].max())
                         for y in (rest[:, 1].min(), rest[:, 1].max())
                         for z in (rest[:, 2].min(), rest[:, 2].max())])
    reference = projection(corners)
    for box in ((20, 100, 590, 560), (610, 100, 1180, 560)):
        x0, y0, x1, y1 = box
        scale = min((x1-x0)/.15, (y1-y0)/.075)
        pixels = np.column_stack(((x0+x1)/2+reference[:, 0]*scale,
                                  (y0+y1)/2-reference[:, 1]*scale))
        for i in range(8):
            for j in range(i+1, 8):
                if np.count_nonzero(corners[i] != corners[j]) == 1:
                    ghost.line([tuple(pixels[i]), tuple(pixels[j])], fill='#888888', width=2)
    return overlay


def encode_frames(path, frames, fps, ffmpeg=None):
    if ffmpeg:
        encoders = subprocess.run([ffmpeg, '-hide_banner', '-encoders'],
            capture_output=True, text=True, check=True).stdout
        codec = 'libx264' if 'libx264' in encoders else 'mpeg4'
        quality = ['-crf', '18'] if codec == 'libx264' else ['-q:v', '2']
        command = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo',
            '-pix_fmt', 'rgb24', '-s', f'{WIDTH}x{HEIGHT}', '-r', str(fps), '-i', '-',
            '-an', '-c:v', codec, *quality, '-pix_fmt', 'yuv420p', str(path)]
        proc = subprocess.Popen(command, stdin=subprocess.PIPE)
        try:
            for im in frames:
                proc.stdin.write(np.asarray(im, np.uint8).tobytes())
        finally:
            proc.stdin.close()
        assert proc.wait() == 0
        subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', str(path),
                        '-f', 'null', '-'], check=True)
        return dict(encoder='ffmpeg/'+codec, command=command, decode_verified=True)
    # OpenCV is optional; use a fresh base-Python subprocess if this environment
    # does not include it. The fallback writes and decodes an actual silent MP4.
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError('Supply --ffmpeg <ffmpeg.exe>, or run with a Python providing cv2') from exc
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'mp4v'), fps, (WIDTH, HEIGHT))
    assert writer.isOpened(), 'MP4 encoder could not start'
    count = 0
    try:
        for im in frames:
            writer.write(np.asarray(im)[:, :, ::-1].copy())
            count += 1
    finally:
        writer.release()
    reader = cv2.VideoCapture(str(path))
    decoded = 0
    while True:
        ok, im = reader.read()
        if not ok:
            break
        assert im.shape[:2] == (HEIGHT, WIDTH)
        decoded += 1
    reader.release()
    assert decoded == count, (decoded, count)
    return dict(encoder='OpenCV/mp4v', decoded_frames=decoded, decode_verified=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=HERE/'outputs/light_pluck_compensated')
    parser.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    parser.add_argument('--fps', type=float, default=60.)
    parser.add_argument('--slow-factor', type=float, default=100.)
    parser.add_argument('--skip-slow', action='store_true')
    parser.add_argument('--skip-package', action='store_true')
    parser.add_argument('--package-only', action='store_true')
    parser.add_argument('--reuse-silent', action='store_true', help='Decode an existing normal-speed video to reuse rendered pixels')
    args = parser.parse_args()
    out = args.input.resolve()
    if args.package_only:
        package(out)
        return
    release = read_npz(out/'release.npz')
    trace = read_npz(out/'trajectory.npz')
    checks, scene, times, positions, release_t = validate(out, release, trace)
    fixed, driven = release['fixed_mask'].astype(bool), release['driven_mask'].astype(bool)
    rest = release['x_rest']
    # Preserve exact sampled trace timestamps rather than retiming data silently.
    intervals = np.diff(times)
    uniform = bool(np.allclose(intervals, intervals[0], rtol=1e-5, atol=1e-9))
    assert uniform, 'Provide uniform display samples; irregular PTS needs an explicit resampling step'
    fps = 1./float(intervals.mean())
    checks.update(video_fps=fps, video_frame_count=len(times),
        video_first_frame_simulation_time_s=float(times[0]),
        video_last_frame_simulation_time_s=float(times[-1]),
        video_container_duration_s=len(times)/fps, video_uniform_simulation_intervals=True,
        renderer='Local CPU orthographic Gaussian material-point diagnostic; procedural appearance')
    with (out/'frame_times.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['frame_index', 'video_pts_s', 'simulation_time_s'])
        for i, t in enumerate(times):
            writer.writerow([i, i/fps, f'{float(t):.12g}'])
    if not args.reuse_silent:
        frames = (frame(p, rest, fixed, driven, float(t), release_t) for t, p in zip(times, positions))
        checks['silent_video'] = encode_frames(out/'silent.mp4', frames, fps, args.ffmpeg)
    else:
        import cv2
        reader = cv2.VideoCapture(str(out/'silent.mp4'))
        decoded = []
        while True:
            ok, pixels = reader.read()
            if not ok:
                break
            decoded.append(Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB)))
        actual_fps = reader.get(cv2.CAP_PROP_FPS)
        reader.release()
        assert len(decoded) == len(times) and abs(actual_fps-fps) < .01
        checks['silent_video'] = dict(encoder='reused OpenCV/mp4v', decoded_frames=len(decoded), decode_verified=True)
    overlay = release_overlay(release, release_t)
    overlay.save(out/'overlay.png')
    if not args.skip_slow:
        # This displays existing samples slowly; it does not recover unsampled kHz vibration.
        slow_fps = min(60., fps/args.slow_factor)
        actual_factor = fps/slow_fps
        def slow_frames():
            for index, (t, p) in enumerate(zip(times, positions)):
                note = f'DIAGNOSTIC SLOW MOTION x{actual_factor:g}; sampled motion only'
                if args.reuse_silent:
                    im = decoded[index].copy()
                    draw = ImageDraw.Draw(im)
                    draw.rectangle((0, 46, WIDTH, 83), fill='white')
                    draw.text((22, 51), f'{note} | simulation t={float(t):.6f} s | release={release_t:.6f} s', fill='#353535', font=font(18))
                    yield im
                else:
                    yield frame(p, rest, fixed, driven, float(t), release_t, note)
        slow = slow_frames()
        checks['slow_video'] = encode_frames(out/'silent_slow_motion.mp4', slow, slow_fps, args.ffmpeg)
        checks['slow_motion_factor'] = actual_factor
    scene['video'] = dict(first_frame_simulation_time_s=float(times[0]),
        last_frame_simulation_time_s=float(times[-1]), fps=fps, frames=len(times),
        container_duration_s=len(times)/fps, frame_times_file='frame_times.csv',
        note='Uniform trace samples; no inference of unsampled high-frequency motion')
    (out/'scene.json').write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding='utf-8')
    copied = out/'reproduction'
    copied.mkdir(exist_ok=True)
    for path in HERE.glob('*.py'):
        shutil.copy2(path, copied/path.name)
    for path in HERE.glob('*.ps1'):
        shutil.copy2(path, copied/path.name)
    checks['source_files'] = {str(p.relative_to(out)): digest(p) for p in out.rglob('*')
        if p.is_file() and p.name not in ('README.md', 'checks.json') and p.suffix != '.log'}
    (out/'checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding='utf-8')
    readme = f'''# 塑料方梁轻拨数据交接

实际 MPM 轻拨数据：120 × 40 × 40 mm，E=1.4 GPa、密度 1070 kg/m³、泊松比 0.35。具体约束实现与坐标换算以 scene.json 和仿真脚本为准。

- 保留原始三维材料点 {checks['point_count']} 个，稳定编号唯一；位置为 m，速度为 m/s。
- 实际释放子步时间 {release_t:.9f} s。根部最大位移 {checks['root_max_displacement_mm']:.6f} mm；驱动区平均 +y 位移 {checks['driven_mean_y_displacement_mm']:.6f} mm；最末端采样层平均 +y 位移 {checks['tip_mean_y_displacement_mm']:.6f} mm。
- release.npz：原始材料点的参考位置、释放位置及速度、ID、固定/驱动掩码和可得质量等字段；不要把 point_id 当作 FEM 节点号。
- scene.json：参数、来源、边界条件、释放事件、单位、坐标换算和视频时钟。
- trajectory.npz：三维显示采样轨迹，未经过声音端映射；时序分辨率不用于恢复未采样的高频振动。
- silent.mp4：正常物理时间，无声；{len(times)} 帧、{fps:.6g} fps；首帧仿真时间 {times[0]:.9f} s。frame_times.csv 给出每帧 PTS 与真实仿真时间。
- overlay.png：实际释放状态与参考的诊断视图，左侧真实位移，右侧位移放大 15 倍。红色为固定区，绿色为驱动区。
- 若存在 silent_slow_motion.mp4，它只把已有显示采样放慢，倍数写在画面上；请勿将其与原速声音封装作为同步证据。
- checks.json：重新读取数组后的自检、毫米位移、释放相邻帧、媒体检查及文件 SHA-256。
- reproduction/：当前制作脚本与已有运行入口；仿真依赖原工作区 PhysGaussian 和 Warp 环境。实际命令及数值设置详见 scene.json 和运行日志。

## 声音端接入

用稳定编号匹配 x_rest、x_release、v_release，然后在静止几何建立到 FEM 的插值/质量加权映射。检查根部、坐标方向和投影残差，按实际释放时间初始化同一模态状态。视频起音 PTS=释放仿真时间减视频首帧仿真时间。整段使用共同输出增益。

画面是程序材料点的本地 CPU 正交高斯诊断渲染，未训练照片 3DGS，也未运行官方 CUDA 光栅器。右侧放大只是看清 1 mm 形变；包内三维数组保留物理尺度。
'''
    (out/'README.md').write_text(readme, encoding='utf-8')
    config = json.loads((out/'config.json').read_text(encoding='utf-8-sig'))
    command = ('.\\.conda\\physgaussian\\python.exe -u .\\05_InteractiveSound\\run_pluck.py '
               '--tag light_pluck_repro ' + ' '.join(
                   f'--{key.replace("_", "-")} {config[key]}' for key in
                   ('dt', 'ramp', 'hold', 'after', 'amplitude', 'spacing', 'grid', 'sample_dt', 'batch')))
    with (out/'README.md').open('a', encoding='utf-8') as f:
        f.write('\n## 实际配置复跑\n\n从原复现工作区根目录运行，另用新标签保留本次结果：\n\n    ' + command + '\n\n')
        f.write('仿真 Python、Warp、NumPy 版本和 CUDA 设备见 scene.json 的 environment；上游求解器和当前脚本 SHA-256 见 source_hashes。必须保留原目录 01_PhysGaussian/code/PhysGaussian/mpm_solver_warp 以及 01_PhysGaussian/code/warp_windows_compat.py。Windows 中文目录适配依赖已有 ASCII 环境联接 `%USERPROFILE%/.cache/3dgs-physgaussian`，创建逻辑见原工作区 01_PhysGaussian/run.ps1。\n\n')
        f.write('reproduction/ 是脚本归档。复跑前将其中脚本还原至原工作区 05_InteractiveSound/，不能从 reproduction/ 子目录直接启动，因为入口按父目录定位求解器。config.json 记录本次真实运行参数，light_pluck.log 原日志保留在工作区 05_InteractiveSound/logs/。\n\n')
        f.write('画面只渲染外层材料点以加快诊断，release.npz 和 trajectory.npz 保留全部三维材料点，未做表面化、中心线化或声音端映射。\n')
    if not args.skip_package:
        package(out)
    else:
        print(json.dumps(dict(output=str(out), checks=checks), ensure_ascii=False, indent=2))


def package(out):
    if (out/'REJECTED_NUMERICS.txt').exists():
        raise ValueError('Rejected numerical trial; package the compensated output instead')
    checks = json.loads((out/'checks.json').read_text(encoding='utf-8'))
    checks['source_files'] = {str(p.relative_to(out)): digest(p) for p in out.rglob('*')
        if p.is_file() and p.name != 'checks.json' and p.suffix != '.log'}
    (out/'checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding='utf-8')
    archive = HERE/'light_pluck.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(out.rglob('*')):
            if path.is_file() and path.suffix != '.log':
                z.write(path, path.relative_to(out))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(k in z.namelist() for k in ('release.npz','scene.json','silent.mp4',
                                              'frame_times.csv','overlay.png','README.md','checks.json'))
    print(json.dumps(dict(archive=str(archive), size_bytes=archive.stat().st_size,
        archive_sha256=digest(archive), checks=checks), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
