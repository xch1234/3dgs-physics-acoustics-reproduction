# 塑料方梁轻拨交接

本轮与队友约定的对象为程序生成塑料方梁：120 × 40 × 40 mm，E=1.4 GPa，密度 1070 kg/m³，泊松比 0.35；固定 x 最小端面，沿 +y 拨动。尺寸与材料是预设参数，未做实物标定。

交给声音端的文件：

- `acoustic_reference.zip`：配套的 `official_fem_result.npz`、`pressure_audio_raw.npz`，以及网格、听点、来源和核验记录。两份目标文件均已实际读取，不缺数组。旧冲量响应不是本次轻拨声音；接入时保留原振型顺序、符号和传递矩阵，用新释放状态生成模态初值。
- `light_pluck.zip`：修正累计精度后实际运行的轻拨数据、无声视频、逐帧时间、叠图、配置、数值复核和源码。包内 `release.npz` 保留全部 14161 个三维材料点及质量；稳定编号不是 FEM 节点号。

最终轻拨源目录为 `outputs/light_pluck_compensated/`。`outputs/light_pluck/` 和 `outputs/light_pluck_dt05us/` 是发现单精度累计锁死后的废弃试跑，已有 `REJECTED_NUMERICS.txt` 标记，不能用于交接。

动作先用 0.12 s 缓慢拨至约 1 mm，再保持 0.02 s，于仿真时间 0.14 s 解除自由端驱动。固定端始终保留，随后自由运动 0.06 s。静止、释放位置已转换至梁中心为原点的米制坐标；速度单位为 m/s。原仿真坐标到物体坐标是减去 (0.1, 0.1, 0.1) m，数组已经完成转换，声音端不要重复减去。

原 PhysGaussian 的应力、P2G 和网格核保持不变，局部 G2P 副本为位置和形变梯度加入补偿累计，避免慢拨时微小增量被 float32 舍入吞掉。主运行时间步 1 µs，另以 0.5 µs 复跑；释放位置最大差异约 0.000015 mm，速度最大差异约 0.000034 m/s。两次均稳定，固定端漂移为 0。

这个核验针对交接的释放状态。释放后两次计算的端面平均位移最大相差约 0.138 mm，后续自由振动幅相尚未证明收敛，也未验证 MPM 与 FEM 的频率一致性。详细数值见 `numerical_validation.json`，声音端应从释放快照投影，不从低采样率视频反求振动。

`silent.mp4` 使用真实物理时间；201 帧，1000 fps，容器时长 0.201 s，最后一帧对应 0.2 s。`silent_slow_motion.mp4` 是单独标注的 100 倍慢放，用于看清动作；音视频同步应使用正常时间视频及 `frame_times.csv`。画面为材料点的本地诊断渲染，不是实拍训练的 3DGS，也未运行官方 CUDA 光栅器；全部原始三维数据均保留。

在完整工作区根目录运行以下命令，可复核释放状态或重新打包已有最终目录：

```powershell
.\.conda\acoustics\python.exe .\05_InteractiveSound\validate_release_pair.py
python .\05_InteractiveSound\render_and_package.py --package-only
```

精确仿真复跑参数、环境、代码版本及各文件说明见包内 README、config.json、scene.json 和 provenance.json。本轮仅交第一份轻拨；较深拨动等待声音端确认读通后再做。
