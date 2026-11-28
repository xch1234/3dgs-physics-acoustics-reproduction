# 同次求解声学参考数据包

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

    .\.conda\acoustics\python.exe .\05_InteractiveSound\prepare_acoustic_reference.py

只重读已有数值结果、核查和复制打包；不重求FEM或训练网络。包内verification.json列出原始来源、数组清单和文件哈希。
