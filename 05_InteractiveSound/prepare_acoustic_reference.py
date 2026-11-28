"""Verify and package the same-run FEM and acoustic arrays for team handoff."""
from pathlib import Path
import hashlib
import json
import shutil
import sys
import zipfile
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
OUT = HERE / 'acoustic_reference'
FEM = ROOT / 'verification_20261101/fresh_cpu_pipeline_retry/fem/official_fem_result.npz'
PAT = ROOT / 'remediation_20261101/pat_phase/outputs/pat_pipeline'
PHASE = ROOT / 'remediation_20261101/pat_phase/outputs/phase_preserving/raw.npz'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def opened(path):
    with np.load(path, allow_pickle=False) as z:
        arrays = {key: z[key].copy() for key in z.files}
    assert arrays and all(a.size and np.isfinite(a).all() for a in arrays.values()), str(path)
    return arrays

def describe(arrays):
    return {key: dict(shape=list(a.shape), dtype=str(a.dtype), finite=bool(np.isfinite(a).all()))
            for key, a in arrays.items()}

def main():
    fem = opened(FEM)
    raw = opened(PAT / 'pressure_audio_raw.npz')
    surface = opened(PAT / 'surface_mesh.npz')
    phase = opened(PHASE)
    vertices = fem['vertices_m']
    free = fem['free_dofs']
    omega = 2 * np.pi * fem['frequencies_Hz'][:6]
    phi = np.zeros((vertices.size, 6))
    phi[free] = fem['clamped_modes_mass_normalized'][:, :6]
    orth_error = float(np.linalg.norm(phi.T @ fem['M_kg'] @ phi - np.eye(6)))
    assert orth_error < 1e-8
    kv = (fem['K_N_per_m'] @ phi)[free]
    mv = (fem['M_kg'] @ phi * omega**2)[free]
    eigen_residual = float(np.linalg.norm(kv-mv) / (np.linalg.norm(kv)+np.linalg.norm(mv)))
    assert eigen_residual < 1e-8
    assert np.allclose(np.ptp(vertices, axis=0), [.12, .04, .04], rtol=0, atol=1e-12)
    fixed = np.flatnonzero(np.isclose(vertices[:, 0], vertices[:, 0].min()))
    assert np.max(np.abs(phi.reshape(-1, 3, 6)[fixed])) == 0
    assert raw['transfer_bem'].shape == raw['transfer_pat'].shape == (3, 6)
    assert np.iscomplexobj(raw['transfer_bem'])
    t = raw['time_s']
    assert raw['modal_response'].shape == (6, len(t))
    assert np.allclose(np.diff(t), 1/48000)
    hit = int(np.argmax(vertices @ np.array([1., .1, .01])))
    modal_impulse = phi.reshape(-1, 3, 6)[hit, 1] * .001
    decay = (30 + 1e-6 * omega**2) / 2
    wd = np.sqrt(omega**2 - decay**2)
    expected = modal_impulse[:, None] / wd[:, None] * np.exp(-decay[:, None]*t) * np.sin(wd[:, None]*t)
    q_error = float(np.linalg.norm(expected-raw['modal_response']) / np.linalg.norm(expected))
    assert q_error < 1e-12, 'FEM basis is not paired with this modal trajectory'
    for label in ('bem', 'pat'):
        assert np.allclose(np.abs(raw['transfer_'+label]) @ expected,
                           raw['pressure_'+label+'_Pa'], rtol=1e-12, atol=1e-12)
        assert np.array_equal(raw['transfer_'+label], phase['transfer_'+label])
    assert np.array_equal(raw['modal_response'], phase['modal_response'])
    sys.path.insert(0, str(ROOT / '02_PAT/code'))
    import run_pat as pat
    from phase_audio import synthesize_phase_preserving
    sv, sf, sm = pat.beam_surface(fem)
    sv, sf, sm = pat.refine(sv, sf, sm)
    assert np.array_equal(sv, surface['vertices_m'])
    assert np.array_equal(sf, surface['faces'])
    mesh = pat.panels(sv, sf)
    residuals = []
    listener_errors = []
    for j, w in enumerate(omega):
        mode = opened(PAT / ('mode_%02d_transfer.npz' % (j+1)))
        g = 1.225*w*w*np.einsum('ij,ij->i', sm[sf, :, j].mean(axis=1), mesh[1])
        # Match the air density in run_pat.main; check its scale as well as basis.
        k = w/343
        rhs = pat.bem_operator(mesh, k) @ mode['bem_single_layer_density']
        ratio = float(np.real(np.vdot(g, rhs) / np.vdot(g, g)))
        assert abs(ratio-1) < 1e-8
        residual = float(np.linalg.norm(rhs-g) / np.linalg.norm(rhs))
        assert residual < 1e-8
        residuals.append(dict(mode=j+1, relative_boundary_residual=residual,
                              inferred_air_density_kg_m3=1.225*ratio))
        evaluated = pat.bem_pressure(surface['listeners_m'], mesh, k, mode['bem_single_layer_density'])
        error = float(np.linalg.norm(evaluated-raw['transfer_bem'][:,j]) / np.linalg.norm(evaluated))
        assert error < 1e-12
        listener_errors.append(error)
    phase_checks = {}
    for label in ('bem', 'pat'):
        check = synthesize_phase_preserving(raw['transfer_'+label], expected)
        phase_checks[label] = float(np.linalg.norm(check-phase['pressure_'+label]) / np.linalg.norm(check))
        assert phase_checks[label] < 1e-12
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {
        'official_fem_result.npz': FEM,
        'pressure_audio_raw.npz': PAT / 'pressure_audio_raw.npz',
        'surface_mesh.npz': PAT / 'surface_mesh.npz',
        'phase_preserving_raw.npz': PHASE,
        'phase_audio.py': ROOT / '02_PAT/code/phase_audio.py',
        'provenance_run_phase_audio.py': ROOT / 'remediation_20261101/run_phase_audio.py',
    }
    manifest = {}
    for name, source in sources.items():
        target = OUT / name
        shutil.copy2(source, target)
        assert digest(source) == digest(target)
        manifest[name] = dict(source=str(source.relative_to(ROOT)), bytes=target.stat().st_size,
                              sha256=digest(target))
    checks = dict(passed=True, fem_arrays=describe(fem), acoustic_arrays=describe(raw),
                  surface_arrays=describe(surface), phase_arrays=describe(phase),
                  dimensions_m=np.ptp(vertices, axis=0).tolist(), mass_kg=float(fem['M_kg'][0::3,0::3].sum()),
                  material=dict(E_Pa=1.4e9, density_kg_m3=1070, poisson_ratio=.35),
                  fixed_boundary='x-min face, all 3 translations',
                  listeners_m=surface['listeners_m'].tolist(), frequencies_Hz=(omega/(2*np.pi)).tolist(),
                  mass_orthogonality_error=orth_error, eigen_residual=eigen_residual,
                  known_impulse_node_index=hit, known_impulse_Ns=[0,.001,0],
                  modal_trajectory_relative_error=q_error,
                  FEM_basis_to_stored_BEM_boundary_checks=residuals,
                  stored_BEM_to_listener_transfer_errors=listener_errors,
                  phase_resynthesis_relative_errors=phase_checks,
                  time_convention='exp(+i omega t); outgoing exp(-i k r)',
                  provenance='run_phase_audio.py explicitly selects this FEM file; numerical boundary, trajectory and transfer checks also passed',
                  files=manifest)
    (OUT/'verification.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding='utf-8')
    readme = '''# 同次求解声学参考数据包

本包是 120 × 40 × 40 mm 程序生成塑料方梁的已有数值结果。E=1.4 GPa、密度1070 kg/m³、泊松比0.35；x最小端面三个平移自由度固定。尺寸和材料为预设，无实物标定。

## 直接读取

- official_fem_result.npz：vertices_m 为63×3米制节点；K_N_per_m、M_kg为189×189；free_dofs为162；clamped_modes_mass_normalized为162×12；frequencies_Hz有12阶。用全零189×12数组在free_dofs处填入模态，恢复全节点振型。前6阶与本包声学传递一一配套。
- pressure_audio_raw.npz：transfer_bem、transfer_pat均为3×6复数，行对应surface_mesh.npz中listeners_m的三个听点，列对应FEM前6阶。modal_response为6×144000，time_s为144000，48kHz、3秒。既有轨迹来自自由端角点+y方向0.001 N·s冲量，是旧基线，并非本次1mm轻拨轨迹。
- surface_mesh.npz：配套表面网格、法向、面面积和三个听点坐标，均使用同一物体坐标系（米）。
- phase_preserving_raw.npz、phase_audio.py：后续保留复传递相位的合成结果和函数；使用real(H @ hilbert(q))。pressure_audio_raw.npz中的pressure_bem_Pa和pressure_pat_Pa沿用旧abs(H) @ q路径，勿将其误认为保相位结果。

## 配对证据与使用方式

provenance_run_phase_audio.py明确将verification_20261101/fresh_cpu_pipeline_retry/fem/official_fem_result.npz设为声学求解输入。本次实际np.load读取全部数组，检查有限值、几何、质量正交、特征对残差；以所存FEM振型复算已知冲量轨迹，并以存档BEM边界密度核对FEM法向模态边界和听点复传递，结果见verification.json。复制后逐文件核对SHA-256。

接入轻拨时保留同一模态排序、符号和简并子空间基，不重新求模态后直接沿用旧H。将材料点释放位移/速度投影成q0、qdot0，替换旧modal_response，使用同一组阻尼和传递。旧阻尼振幅衰减率d=(30+1e-6*(2*pi*f)^2)/2，单位s^-1；这是预设而非实测材料阻尼。不同操作使用共同固定播放增益，避免逐段归一化。原common_gain只适用于旧基线尺度，不能自动当作所有新操作的安全峰值限制。

声学传递含固定听点的方向和距离因素；不要当作未空间化干声再次叠加同样距离衰减。保相位函数是窄带近似，有有限窗Hilbert边缘效应，不含完整因果传播延迟与接触声学。频率和网格仍属于既有小规模数值实验范围。

## 重做本次核查

在完整复现工作区根目录运行：

    .\\.conda\\acoustics\\python.exe .\\05_InteractiveSound\\prepare_acoustic_reference.py

只重读已有数值结果、核查和复制打包；不重求FEM或训练网络。包内verification.json列出原始来源、数组清单和文件哈希。
'''
    (OUT/'README.md').write_text(readme, encoding='utf-8')
    archive = HERE/'acoustic_reference.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(OUT.iterdir()):
            if path.is_file(): z.write(path, path.name)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(sources).issubset(z.namelist())
    print(json.dumps(dict(passed=True, archive=str(archive), bytes=archive.stat().st_size,
                          sha256=digest(archive), q_error=q_error,
                          max_boundary_residual=max(r['relative_boundary_residual'] for r in residuals),
                          paired_frequencies_Hz=checks['frequencies_Hz'], listeners_m=checks['listeners_m']), ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
