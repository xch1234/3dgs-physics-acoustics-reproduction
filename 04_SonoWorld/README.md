# SonoWorld 本地实验：官方喷泉与单图瀑布

**GitHub 下载者先读：[下载与运行说明](docs/GITHUB.md)。完整演示资源在 Release，单独 clone 不包含模型、音频与网页依赖。**

已跑通官方预生成喷泉资产的本地 3DGS 渲染与空间音频播放，完成官方单图输入的 GeoCalib 与 MoGe 标定、全景投影预处理，并实际执行官方 MMAudio 模型生成了新的瀑布声音。六个生成阶段尚未完整跑通，也没有复现论文指标。演示可以走近、后退、转头、只听喷泉，并切换双耳渲染方式。

## 仅用这台电脑继续完成的单图版本

**最新入口：[`start_audio_stage.cmd`](start_audio_stage.cmd)**。本机现已实际执行 SonoWorld 的 `MMAudioGenerationStage` 和后续空间配置：为同一个瀑布实例生成三个不同的候选声音，每个 25 步、约 8.01 秒，经官方 −18 dB 增益处理及 `torchaudio` 重采样后输出为 48 kHz。CPU FP32 全部执行及检查耗时约 882 秒（14 分 42 秒）。网页提供候选切换和不含空间衰减的直接试听；空间播放默认仍采用浏览器 HRTF。

[阶段执行记录](outputs/fall-audio-stage/execution.json)保存参数、三个文件的 SHA-256 和测量值，8 项生成检查通过；[网页验证](evidence/audio-stage-browser-validation.json)的 16 项检查通过，包括逐个核对真实请求的音频哈希、播放非静音、距离衰减和左右耳输出。Windows 的 TorchCodec 缺少 FFmpeg 动态库，因此只将该阶段的 WAV 写入配置为 `soundfile` PCM16，保留原有推理、增益、clamp 和重采样流程。差异可在官方代码目录的 Git diff 中查看。

这次阶段执行仍以人工编写的声源描述、人工掩码及本机 MoGe 几何作为输入，**不能据此标记前四阶段或整条链路完成**。官方代码默认将第一个候选设为主音频；本地提供三个候选试听，没有新增或声称完成自动质量排序。原始单音频实验和对应网页仍保留。

```powershell
.\04_SonoWorld\start_audio_stage.cmd
# 输出已存在且成功时，生成脚本会拒绝静默覆盖，保留真实计算证据。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/run_official_audio_stage.py
# 从实际生成结果重新导出网页，服务运行时验证三个候选。
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/prepare_audio_stage_viewer.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/test_audio_stage_viewer.py
```

2026-11-28 新增了独立的 **单图瀑布本机实验**。双击 [`start_local_fall.cmd`](start_local_fall.cmd)，打开 `http://127.0.0.1:8767/fall.html`，再点“加载单图瀑布”。戴耳机，在原视角附近小幅使用 WASD 移动，或点击“自动走近 / 转头”。“查看原始照片”可用于对照。

该场景的可见几何来自官方 `test-inputs/fall.jpg` 的本机 MoGe 推理，CPU FP32 本次耗时约 61.5 秒。保存了原始深度、三维点、法线和内参，按每两个像素采样初始化了 **229,476 个高斯点**，没有进行多视图优化或训练。天空等没有有效深度的像素仅用原图作独立远景贴图，不计入三维几何。场景比例经过归一化，不能把场景单位当成实测米数。

瀑布使用[人工多边形标注](outputs/fall-local/segmentation/manual-mask-overlay.jpg)，不是 SAM3 结果。程序把标注和真实推理出的深度投影到已观察到的球面区域，调用**未修改的 SonoWorld `PointClusterOmniSpatializationStage`**，计算出包含 678 个点的声源区域和对应中心，并绑定之前真实运行 MMAudio 生成的瀑布音频。浏览器采用已有的 HRTF 播放路径。Windows 文件路径只在网页导出适配层转换成 URL 路径。

[21 项验证](evidence/fall-local-validation.json)通过，包括实际高斯数量、声源中心与掩码/深度的独立核对、真实键盘移动、暂停/恢复、距离衰减及左右耳输出。在点声源测试中，距离从 6 缩到 1.5 个场景单位，增益增至 4 倍；声源位于左侧时左耳输出更强，右侧时右耳输出更强。运行期间没有外网请求。测试首尾帧率采样约 45.5 和 59.2 FPS，不代表长期性能测评或人工听感评价。

可直接查看[正面截图](evidence/fall-local-front.png)、[侧移截图](evidence/fall-local-offset.png)和[16 秒实际视听录像](evidence/fall-local-walkthrough.webm)。录像来自实际 WebGL 画面及 WebAudio 输出，解码检查另存为 `evidence/fall-local-video-validation.json`。

**这是一条本机可运行的替代实验路线，不是完整官方六阶段复现。** 它未执行 FLUX 全景补全、GPT 场景理解、Marble 三维生成或 SAM3 分割。有效球面几何只覆盖约 6.83%，未见过的区域没有被生成。移动较大时仍会看到遮挡空洞、边缘拉伸和缺失背面；天空贴图也没有真实三维深度。点声源音频验证所用的近距离测试位置不表示该位置的视觉重建质量已通过验证。完整方法差异、哈希和耗时记录在 [`local-build.json`](outputs/fall-local/local-build.json)，没有创建冒充六阶段成功的 manifest。

```powershell
# 项目根目录执行；默认复用经过哈希核对的 MoGe 原始预测缓存。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/build_local_fall.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/prepare_local_fall_viewer.py
.\04_SonoWorld\start_local_fall.cmd
# 服务运行时检查本机单图版本并重新录制实际视听视频。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/test_local_fall.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/test_video.py --video 04_SonoWorld/evidence/fall-local-walkthrough.webm --report 04_SonoWorld/evidence/fall-local-video-validation.json
```

重算 MoGe 时给 `build_local_fall.py` 加 `--recompute-geometry`。默认离线读取已经下载的权重；音频输入来自 `outputs/audio-probe/`。上述构建会更新单图实验的输出，不更改官方喷泉资产。原来的 `start_demo.cmd` 继续打开官方预生成喷泉。

## 完整生成进展

### RTX 2050 实测更新

已在独立 `.tools/cuda/` 环境安装 PyTorch 2.11.0+cu128，保留原 CPU 环境。实际 RTX 2050 4 GB 上，MoGe 默认 `resolution_level=9` 混合精度推理成功：模型加载约 12.08 秒、推理约 4.31 秒，峰值已分配显存约 2.27 GiB、保留显存约 2.61 GiB。与同图 CPU FP32 预测相比，共同有效像素上的深度相对误差中位数约 0.074%；这只是数值一致性检查，不是几何真值评价。[实测记录](evidence/cuda-moge-validation.json)包含显卡、环境路径和原始结果。

进一步实际运行 GeoCalib + MoGe + 球面投影也成功，含模型加载和检查约 28.98 秒，峰值已分配显存约 2.39 GiB，输出 2048×1024 初始全景及掩码。记录见 [CUDA 预处理](outputs/fall-single-image-cuda/preprocessing.json)。92.35% 区域仍待补全，不能当作 FLUX 已运行。这证明本机可用显卡跑这些模块，不证明 FLUX、SAM3 或全部模型能同时放入 4 GB。

```powershell
& .\04_SonoWorld\.tools\cuda\Scripts\python.exe 04_SonoWorld/scripts/probe_local_cuda.py
& .\04_SonoWorld\.tools\cuda\Scripts\python.exe 04_SonoWorld/scripts/prepare_single_image.py --device cuda --output 04_SonoWorld/outputs/fall-single-image-cuda
```

CUDA 环境通过本地 `.pth` 复用生成环境的其他依赖，因此两个 `.tools` 子目录都需保留。CUDA 安装包从 PyTorch 官方地址断点续传并通过官方索引 SHA-256 校验，记录在 `evidence/cuda-wheel-download.json`。先前只使用 CPU 的记录是历史状态，以本节实测更新为准。

当前新增计算结果来自官方 `test-inputs/fall.jpg`。`scripts/prepare_single_image.py` 实际运行 GeoCalib 与 `Ruicheng/moge-2-vitl-normal`，调用 SonoWorld 的标定与球面投影代码，得到 [2048×1024 初始全景](outputs/fall-single-image/pano_init.png)和[补全掩码](outputs/fall-single-image/inpaint_mask.png)。其中 92.35% 的像素仍需 FLUX 生成；黑色未知区域不能当成完整全景。

[预处理记录](outputs/fall-single-image/preprocessing.json)包含输入和输出的 SHA-256、模型版本、视场角与计算时间。水平视场角约 83.87°，CPU FP32 预处理本次耗时约 51 秒（权重已缓存）。本地修改让 MoGe 在 CPU 上使用 FP32，保留同一模型、输入尺寸和默认 token 数；CUDA 路径仍使用默认混合精度。官方代码差异可通过 `git -C 04_SonoWorld/code/sonoworld diff` 查看。

完整复现的后续验收顺序是：

1. **全景补全**：执行 FLUX 与 WorldGen LoRA，生成未知区域；目前只完成前置标定和投影。
2. **声源理解**：执行官方 GPT 阶段，保存声源类别、描述和空间属性。
3. **三维场景生成**：按默认流程将全景交给 Marble，取得新生成的高斯模型，并计算几何。
4. **声源分割**：执行 SAM3，保存各声源实例掩码。
5. **音频生成**：已实际运行官方阶段，完成三个候选、增益处理和 48 kHz 重采样；输入仍为人工描述和标注，尚未接通官方 GPT/SAM3 结果。
6. **空间配置**：已在本机 MoGe 可见几何、人工掩码与实际生成音频上运行官方代码并验证渲染；尚无完整前四阶段产物可供整链路验收。

单场景链路全部通过后，再扩展 SonoScene360 多场景，并用官方 `inference.py`、`evaluate.py` 检查空间相关性、角度误差及音频语义指标。浏览器播放通过不代表生成和评估步骤通过。

[环境与访问检查](evidence/generation-prerequisites.json)记录了当前阻碍：未登录时 FLUX 与 SAM3 请求均返回 HTTP 401；未检测到 GPT 凭据；默认 Marble 后端需外部生成结果；WSL 启动返回 `HCS_E_SERVICE_NOT_AVAILABLE`。最初检查针对 CPU 环境；新增 CUDA 环境已在 RTX 2050 上完成 MoGe 和 GeoCalib 预处理，详见本节实测更新。不能用现成输出替代这些步骤后将其标记为完成。

环境位于 `.tools/generation/`，模型缓存位于 F 盘的 `.tools/model-cache/`。MoGe 固定到 2.0 提交 `b942f00bdc2a2a23ebb474fbe034d487e6dcceec`，避免新版 3.0 改变方法。GeoCalib 权重通过长度与 ZIP CRC 校验，记录在 `evidence/geocalib-checkpoint.json`。

```powershell
# 从项目根目录执行；只重跑标定与投影。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/prepare_single_image.py
# 检查完整生成的前置条件，不打印密钥。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/audit_generation.py
```

## 明天直接体验

1. 双击本目录的 `start_demo.cmd`，浏览器会打开 `http://127.0.0.1:8767/`。启动的命令窗口保持打开。
2. 戴耳机，点击左上角“加载喷泉场景”，等模型与 13 路声音加载完成。
3. 先点“只听喷泉”，再点“自动走近 / 转头”，体验 16 秒的距离与方位变化。
4. 自由操作时，WASD 移动；点击画面后用鼠标转头；Esc 释放鼠标。可暂停、调音量或回到起点。

另外可以直接打开这次新生成的 [8 秒瀑布音频](outputs/audio-probe/waterfall-generated.wav)。这是本机运行 MMAudio 得到的独立模块结果，尚未替换喷泉演示中的官方音频。

首次烟雾测试加载约需 10 秒，浏览器和机器负载会影响耗时。场景资源和浏览器依赖已在本地，运行无需 API 密钥或外网。请通过启动脚本打开，不能直接双击 `app/index.html`。

已有服务时启动脚本会复用它。若默认端口被其他程序占用，可以执行 `start_demo.cmd --port 8768`。停止服务可关闭原启动窗口或按 Ctrl+C。

直接查看已生成的证据：[场景截图](evidence/fountain-final.png)、[16 秒视听演示](evidence/fountain-walkthrough.webm)、[交互检查结果](evidence/interaction-validation.json)。视频记录实际 WebGL 画面和 WebAudio 输出，不包含左侧控制面板。

## 实际音频生成与复跑

`scripts/generate_audio_probe.py` 调用 SonoWorld 原有 `MMAudioDiffusion`，使用默认 `large_44k_v2` 模型、25 步、guidance 7.5、种子 20261128，以人工编写的瀑布描述生成声音。运行设备为 CPU，精度为 FP32。本次模型加载约 119 秒，包含加载的总耗时约 368 秒，输出 44.1 kHz 单声道、8.01 秒 FLOAT WAV。没有把下载的示例音频当成生成结果。

[生成记录](outputs/audio-probe/generation.json)保存提示词、参数、时间和输出 SHA-256。[独立验证](evidence/audio-probe-validation.json)的 7 项结构与播放检查全部通过，包含 Edge 点击播放后正常结束、没有解码错误。峰值为 1.0，353,280 个采样中有 63 个达到满幅（约 0.018%，最长连续 2 个）；BigVGAN 输出使用 tanh。原始文件已保留，播放通过不代表无饱和失真，也不代表已通过人工听感或语义质量评价。

MMAudio 源码固定于提交 `974010a026c731054592d8f777218bd9d85a6c24`。主模型、VAE、同步网络权重按上游 MD5 校验，并记录 SHA-256；CLIP 与 BigVGAN 文件按 Hugging Face 固定版本元数据验证大小和哈希。记录分别位于 [MMAudio 权重清单](evidence/mmaudio-checkpoints.json)和[特征与声码器清单](evidence/audio-feature-checkpoints.json)。[环境版本](evidence/generation-environment.json)是成功运行时的版本快照；该环境继承系统包，仅验证了实际推理所需依赖，不等于已安装完整官方训练和评估环境。

```powershell
# 模型已在本机缓存；重新生成会覆盖独立音频实验的输出。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/generate_audio_probe.py
# 检查生成记录、采样数据及浏览器播放。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/check_audio_probe.py
# 检查六阶段 manifest 和引用文件；通过也仅代表结构完整。
& .\04_SonoWorld\.tools\generation\Scripts\python.exe 04_SonoWorld/scripts/check_generation_manifest.py 04_SonoWorld/outputs/fall-single-image --report 04_SonoWorld/evidence/full-generation-check.json
```

完整链路下一步需要在受支持的 Linux GPU 环境中取得 FLUX 和 SAM3 权重访问权限、配置 GPT 服务访问，并取得 Marble 生成的三维结果。随后按六阶段顺序运行同一张输入图，最后用新生成的几何、分割和音频完成空间配置。当前各模块结果不属于一次完整场景生成，完整性检查仍为失败。

## 复现范围与本地改动

官方模型资产包含 1,801,960 个高斯点，13 路静态声源覆盖喷泉、树木、道路与车辆。画面是可移动视点的三维高斯渲染；声音使用官方预生成音频循环播放，根据听者位置和朝向实时空间化。

默认音频采用浏览器原生 HRTF 双耳定位。区域声源模式用官方点簇计算距离权重，但 HRTF 的方向使用声源中心，因此不能将默认模式称为论文原样的区域 Ambisonics 渲染。下拉菜单保留“官方 FOA 滤波器”对照路径；该路径也包含本地坐标映射与重复衰减修正，不是未经修改的原版。它通过了有输出的检查，但没有通过主观定位质量评测。

本地改动还包括固定依赖版本并离线化、关闭重复加载完整模型的小地图、统一相机坐标、增加音量控制、自动移动、单独试听和错误提示。原始网页保存在 `code/official_demo.html`，改动脚本为 `scripts/customize_demo.py` 和 `scripts/viewer_extensions.js`。

## 实测结果

2026-11-28 在本机 Edge 的隔离自动化浏览器中完成检查，测试阻止了所有非本机网络请求。

- 完整加载 1,801,960 个高斯点、13 路声源和 4 个 FOA 滤波器。
- 重新执行的 14 项交互与输出检查全部通过，无脚本错误、失败请求或外部请求。
- 单独试听喷泉、点声源模式下，距离从 6 缩短至 1.5 个场景单位，增益为原来的 4 倍；实际左右声道 RMS 均由约 0.0042 增至 0.0175。
- 转头使声源落在左侧时，左/右 RMS 约为 0.0138/0.0054；落在右侧时约为 0.0053/0.0135。
- 暂停与恢复有效。额外 30 秒观察中，六次采样均有声音输出，帧率约 59.4–60.0 FPS，观察到的峰值约 0.199，低于数字满幅。

复查发现并修复了加载前静音不生效、预选 FOA 模式与实际音频通路不一致、录像数据地址中的编解码器逗号导致导出损坏三处问题。重复加载时还补上了本地音频节点的断开处理。

新增的 [22 项操作验收](evidence/acceptance-validation.json)全部通过，覆盖真实键盘移动、回到起点、单独试听、模式切换、静音、重复加载和自动移动。该测试没有使用绕过浏览器自动播放限制的启动参数；结果中的网页 SHA-256 与当前 `app/index.html` 一致。另重新核对了 33 个原始文件的 SHA-256，全部与下载清单一致。

重新导出的录像通过了 [6 项实际解码检查](evidence/video-validation.json)：1440×900 画面、286 个解码视频帧、约 15.9 秒时长，以及 48 kHz 非静音双声道音频。这验证了文件可以播放，不等于人工听感评价。

测试使用 Intel Iris Xe 的 ANGLE D3D11 渲染路径，不是 RTX 2050 性能测评。这是一次短时浏览器测试，不代表整夜稳定性、所有视点的帧率、主观听感、完整断音检查或实测交互延迟。详细原始结果在 `evidence/`。

## 对我们课题的用途

这一版验证了“3DGS 场景 + 声源绑定 + 位置和朝向驱动的空间音频”可以在本机交互运行。你可以先关注：移动如何改变响度、转头如何改变左右耳输出，以及声源位置如何和画面对应。

下一步最有价值的小实验，是把一个固定循环声源替换成我们根据敲击位置、力度和接触阻尼生成的声音，再接到同一条空间播放链路。该演示目前没有接触力、物体振动、按压阻尼或形变释放声音，不能作为这些功能已实现的证据。

完整单图生成是后续独立任务：官方安装说明使用 A6000、Linux 风格工具链、SAM3、MMAudio、MoGe、GeoCalib 等依赖，还需要模型权重与部分服务凭据。本机 RTX 2050 4 GB 上尚未验证整条生成链；建议先在资源更充足的 Linux GPU 环境逐阶段跑通，不能据此演示声称 4 GB 显存已足够完整复现。

进一步检查官方默认配置发现，三维场景生成采用人工 Marble 步骤：需要上传全景图并取回 `gaussian.ply`，否则该阶段返回 `waiting`。因此即使换到更大显存机器，也不能把默认流程视为已具备全自动单图生成能力。对应实现见 `code/sonoworld/sonoworld/stages/visual_scene/marble.py`。

## 文件与复跑

- `app/`：本地网页、模型、声音、滤波器与固定版本浏览器依赖。
- `code/`：官方源码快照与原始演示网页。
- `scripts/`：下载准备、本地改动、启动和检查脚本。
- `docs/asset-manifest.json`：来源、固定版本、文件大小与 SHA-256。
- `evidence/`：截图、视频与浏览器检查记录；`logs/`：调试文件。
- `outputs/`：真实单图预处理、独立音频生成，以及 `fall-local/` 单图替代实验的几何、人工标注和空间配置。
- `.tools/`：浏览器测试依赖、生成推理虚拟环境和模型缓存；不是完整官方训练环境。

从项目根目录可执行以下命令。日常体验只需第一条；重新下载会访问外网并覆盖相应本地演示资产。

```powershell
.\04_SonoWorld\start_demo.cmd
# 重新获取官方演示资源并应用本地修改
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/prepare_demo.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/customize_demo.py
# 服务启动后运行交互验证（需要 .tools 中的 Playwright）
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/test_interactions.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/test_acceptance.py
& C:\ProgramData\anaconda3\python.exe 04_SonoWorld/scripts/test_video.py
```

官方来源：[项目主页](https://humathe.github.io/sonoworld/)、[在线演示](https://humathe.github.io/sonoworld/demo.html)、[代码](https://github.com/HuMathe/sonoworld)、[论文](https://arxiv.org/abs/2603.28757)。源码快照提交为 `83e8ae8b738fb0a2d56d8cf15fe814c632adedcf`。官方代码声明 MIT；第三方库保留其许可证，演示资产的再分发条件需以各来源授权为准。本次成果保存在本地。
