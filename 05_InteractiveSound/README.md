# 塑料方梁轻拨数据交接

这次提供配套的 FEM／声学参考结果，以及游戏本实际运行的第一次约 1 mm 轻拨释放状态，供声音端建立材料点映射、生成模态初值。尚未合成本次拨动的声音。

## 队友直接下载

- [声学配套包 acoustic_reference.zip](https://github.com/xch1234/3dgs-physics-acoustics-reproduction/releases/download/light-pluck-handoff-2026-11-28/acoustic_reference.zip)（约 26 MB）：含 `official_fem_result.npz`、`pressure_audio_raw.npz`、网格、听点及核验记录。
- [轻拨数据包 light_pluck.zip](https://github.com/xch1234/3dgs-physics-acoustics-reproduction/releases/download/light-pluck-handoff-2026-11-28/light_pluck.zip)（约 50 MB）：含原始三维材料点、释放状态、无声视频、帧时间、形变叠图、配置与源码。
- [100 倍慢放预览](https://github.com/xch1234/3dgs-physics-acoustics-reproduction/releases/download/light-pluck-handoff-2026-11-28/silent_slow_motion.mp4) · [全部附件与说明](https://github.com/xch1234/3dgs-physics-acoustics-reproduction/releases/tag/light-pluck-handoff-2026-11-28) · [SHA-256](docs/SHA256SUMS.txt)。

两个 ZIP 内文件直接位于压缩包根目录。只接收和映射数据时，解压到任意两个独立目录，用 NumPy 读取即可，不需要 CUDA。若想恢复代码默认的数据位置，在仓库根目录执行：

```powershell
Expand-Archive .\acoustic_reference.zip .\05_InteractiveSound\acoustic_reference -Force
Expand-Archive .\light_pluck.zip .\05_InteractiveSound\outputs\light_pluck_compensated -Force
```

## 对象、动作和实测结果

对象是程序生成的 120 × 40 × 40 mm 塑料方梁；E=1.4 GPa、密度 1070 kg/m³、泊松比 0.35。固定 x 最小端面，自由端面沿 +y 缓慢移动；尺寸与材料为预设，未做实物标定。

- 0.12 s 缓慢拨动，保持 0.02 s；在实际子步边界 **0.14 s** 解除自由端驱动，根部继续固定；再自由运动 0.06 s。
- 保留 **14161 个原始三维材料点**，稳定编号唯一；释放时驱动区平均位移 **1.000002 mm**，固定端漂移 **0 mm**。
- 主运行时间步 1 µs，复核时间步 0.5 µs；释放位置最大差异约 **0.000015 mm**，速度最大差异约 **0.000034 m/s**。

![释放状态与静止形状叠图，左侧真实位移，右侧放大15倍](docs/overlay.png)

## 声音端接入

`release.npz` 包含 `point_id`、`x_rest`、`x_release`、`v_release`、`fixed_mask`、`driven_mask`、`mass_kg`、`volume_m3`、`release_time_s` 等字段。位置和速度数组为 N×3，单位是 m 和 m/s；数据保留体积内部材料点，未投影到中心线或表面。

这些数组已经转换到梁中心为原点的物体坐标：原仿真位置减去 (0.1, 0.1, 0.1) m，速度不变。**不要重复减去偏移，也不要把 point_id 当作 FEM 节点编号。** 在静止几何上建立空间插值与质量加权投影，再用释放位置与速度求模态初值。

声学包的两份目标 NPZ 已实际读取并核对配套关系。FEM 为 63 个三维节点、12 阶质量归一模态，前 6 阶对应 3 个听点 × 6 阶复传递。沿用相同振型顺序、符号和简并模态基。旧 `modal_response` 来自冲量激励，不是本次轻拨；应替换初值。旧 pressure 输出使用传递幅值，保相位辅助结果和函数另附，详见[声学参考说明](acoustic_reference/README.md)。

正常视频 `silent.mp4` 为 201 帧、1000 fps、0.201 s；帧 140（从 0 计数）对应 0.14 s 松手。`frame_times.csv` 给出视频 PTS 与仿真时间。100 倍慢放只用于看动作，不能直接搭配原速声音作为同步证据。

## 数值实现与限制

使用 PhysGaussian 上游应力、P2G 和网格核，以及局部 G2P 精度适配。在缓慢驱动下，原 float32 绝对坐标累计会吞掉微小位移；本地副本为位置和形变梯度加入 Kahan 补偿累计。原始上游文件保持不变。

G2P 副本来源：[PhysGaussian mpm_utils.py，提交 8339ed6](https://github.com/XPandora/PhysGaussian/blob/8339ed6aa2cd5d50e1001a254a3d95aea678a956/mpm_solver_warp/mpm_utils.py)；修改限于本实验纯弹性路径的累计精度。来源与许可继续适用仓库的 [THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md)。

本次核验的是**释放状态**。释放后两次计算的端面平均位移最大相差约 0.138 mm；后续自由振动幅相尚未证明收敛，也未验证 MPM 与 FEM 频率一致性。视频为程序材料点的本地诊断渲染，未训练实拍 3DGS，未运行官方 CUDA 光栅器。1 ms 的显示采样不足以恢复所有高频振动，声音端应使用释放快照。

本轮只交轻拨，较深拨动等待声音端读通后再跑。

## 查看证据与复跑

[参数](docs/config.json) · [坐标与场景](docs/scene.json) · [数值复核](docs/numerical_validation.json) · [实际命令与源码版本](docs/provenance.json) · [发布清单](docs/delivery-manifest.json)。完整数据包还附了半步释放快照、执行日志、复跑源码和逐文件校验值。

复跑仿真需要按 [PhysGaussian 说明](../01_PhysGaussian/README.md) 恢复上游源码、配置 Windows CUDA／Warp 0.10.1 环境及 ASCII 环境联接；已跟踪的 `01_PhysGaussian/code/warp_windows_compat.py` 与 `01_PhysGaussian/run.ps1` 提供兼容实现。完整本机工作区可运行：

```powershell
.\.conda\physgaussian\python.exe .\05_InteractiveSound\run_pluck.py --tag light_pluck_repro --dt 1e-6 --ramp .12 --hold .02 --after .06 --sample-dt .001
.\.conda\physgaussian\python.exe .\05_InteractiveSound\run_pluck.py --tag light_pluck_repro_dt05us --dt 5e-7 --ramp .12 --hold .02 --after .06 --sample-dt .001
.\.conda\acoustics\python.exe .\05_InteractiveSound\validate_release_pair.py --input .\05_InteractiveSound\outputs\light_pluck_repro --reference .\05_InteractiveSound\outputs\light_pluck_repro_dt05us
```

`validate_release_pair.py` 还会比较两次完整轨迹。发布包仅包含半步释放快照，**仅下载两个 ZIP 不能重跑全部时间步比较**；读取和映射释放状态不受影响。已有完整本机工作区或重新执行上述两次仿真后才可运行该比较。已完成的结果目录受保护，复跑使用新标签。
