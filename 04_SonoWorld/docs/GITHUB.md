# GitHub 下载与运行

本次是 SonoWorld **部分复现与本机替代实验**，不是完整六阶段或论文指标复现。

## 下载即体验

从 [本次 Release](https://github.com/xch1234/3dgs-physics-acoustics-reproduction/releases/tag/sonoworld-partial-2026-11-28) 下载 `sonoworld-local-demo.zip`，完整解压后进入 `04_SonoWorld`，双击 `start_audio_stage.cmd`，再点击“加载单图瀑布”。下拉框是同一个场景的三个声音候选，不是质量排名。

需要 Python 3.11+ 和 Edge/Chrome；播放不需要模型权重、CUDA、API 或第三方 Python 包。启动脚本优先使用本机 Anaconda 路径，其他电脑自动尝试 `python`。也可执行 `python 04_SonoWorld/scripts/launch.py --page fall-stage.html`。浏览器网页不能直接作为本地文件双击打开。

`start_local_fall.cmd` 打开早期单图实验；`start_demo.cmd` 打开作者的预生成喷泉演示。图片、声音、模型和浏览器依赖均在包中。离线包只包含运行和核查这些结果需要的资源，不含虚拟环境或下载的模型权重。

## Git 与 Release 的区别

Git 保存本地脚本、官方 SonoWorld 源码快照及本地补丁、研究文档、JSON 验证记录和截图。较大的高斯模型、数组、音频、视频和网页依赖放在 ZIP，解压到仓库根目录即可补齐 README 的资源链接；只 clone 仓库不能直接运行演示。压缩包的文件清单与 SHA-256 见 `sharing/sonoworld-release.json`。

## 重新计算

生成/测试脚本所需 PyTorch、MoGe、MMAudio、GeoCalib、Playwright 等不包含在效果包里。README 的 `.tools` 命令指原实验电脑环境，新电脑须另行安装依赖并准备权重。`evidence/generation-environment.json` 是历史版本快照，不是完整安装锁文件。上游 MoGe/MMAudio 固定提交已添加到 `sharing/upstream.json`；通用 `tools/fetch_upstream.py` 会获取清单内所有论文的源码。官方 SonoWorld 快照提交为 `83e8ae8b738fb0a2d56d8cf15fe814c632adedcf`，本地变更另外保存在 `docs/local-upstream.patch`。

FLUX、GPT、Marble、SAM3 尚未在同一条官方链路中完成；本机音频阶段使用人工描述/掩码和 MoGe 可见几何。CUDA 上实测成功的是 MoGe 和 GeoCalib 预处理，不能理解为全部模型都能运行于 4 GB。详细范围见 README。

验证记录中保留原实验的本机路径和时间；其中的文件路径是来源记录，不是新电脑的配置。第三方源码及浏览器库保留其许可，官方示例来源见 `docs/asset-manifest.json`。
