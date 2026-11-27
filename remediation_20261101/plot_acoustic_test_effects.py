"""Create presentation figures from already saved PAT and NeuralSound outputs.

This script only reads existing NPZ/JSON files. It does not rerun a simulation or
change any model/result. The figures are intentionally labelled as numerical
tests on procedural beams/boxes, not recordings from a reconstructed 3DGS object.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def pat_figure():
    p = ROOT / "02_PAT" / "outputs" / "pat_extended"
    raw = np.load(p / "audio_raw.npz")
    metrics = load_json(p / "metrics.json")
    mesh = np.load(p / "beam_mesh.npz")

    mode_results = metrics["mode_results"]
    freqs = np.array([m["frequency_Hz"] for m in mode_results])
    heldout = 100 * np.array([m["heldout_relative_L2"] for m in mode_results])
    fit = 100 * np.array([m["fit_relative_L2"] for m in mode_results])

    t = np.asarray(raw["time_s"])
    bem = np.asarray(raw["bem_pressure_Pa"])
    pat = np.asarray(raw["pat_pressure_Pa"])
    window = t <= 0.08
    audio_errors = 100 * np.linalg.norm(bem - pat, axis=1) / np.linalg.norm(bem, axis=1)

    fig = plt.figure(figsize=(14, 8), constrained_layout=True)
    gs = fig.add_gridspec(2, 3)

    ax = fig.add_subplot(gs[0, 0], projection="3d")
    v = mesh["vertices"]
    ax.plot_trisurf(v[:, 0], v[:, 1], v[:, 2], triangles=mesh["triangles"],
                    color="#83b8d5", alpha=0.8, linewidth=0.05, edgecolor="#496b7a")
    ax.scatter([0.3, 0, 0], [0, 0.3, 0], [0, 0, 0.3], c=["#d95f02", "#1b9e77", "#7570b3"], s=35)
    ax.set_title("Procedural beam + 3 listener positions")
    ax.set_xlabel("x (m)"); ax.set_ylabel("y (m)"); ax.set_zlabel("z (m)")
    ax.view_init(elev=20, azim=35)

    ax = fig.add_subplot(gs[0, 1:])
    colors = ["#2563eb", "#dc2626"]
    labels = ["BEM reference", "PAT approximation"]
    ax.plot(t[window] * 1000, bem[0, window], color=colors[0], lw=1.0, label=labels[0])
    ax.plot(t[window] * 1000, pat[0, window], color=colors[1], lw=1.0, ls="--", label=labels[1])
    ax.set_title("Same procedural beam, listener x: pressure waveform")
    ax.set_xlabel("Time (ms)"); ax.set_ylabel("Relative pressure (Pa)")
    ax.legend(frameon=False); ax.grid(alpha=0.25)

    ax = fig.add_subplot(gs[1, :2])
    x = np.arange(1, 13)
    ax.plot(x, heldout, "o-", color="#2563eb", label="held-out pressure error")
    ax.plot(x, fit, "s--", color="#f59e0b", label="fit error")
    ax.set_xticks(x)
    ax.set_xlabel("FEM mode"); ax.set_ylabel("Relative L2 error (%)")
    ax.set_title("PAT approximation versus BEM reference")
    ax.legend(frameon=False); ax.grid(alpha=0.25)
    ax2 = ax.twinx()
    ax2.plot(x, freqs, color="#16a34a", alpha=0.55, lw=1.5)
    ax2.set_ylabel("Mode frequency (Hz)", color="#15803d")
    ax2.tick_params(axis="y", labelcolor="#15803d")

    ax = fig.add_subplot(gs[1, 2])
    ax.bar(["x", "y", "z"], audio_errors, color=["#d95f02", "#1b9e77", "#7570b3"])
    ax.axhline(metrics["audio_relative_L2"] * 100, color="black", ls=":", lw=1,
               label=f"combined = {metrics['audio_relative_L2']*100:.2f}%")
    ax.set_title("Generated audio error")
    ax.set_xlabel("Listener position"); ax.set_ylabel("Relative L2 (%)")
    ax.legend(frameon=False, fontsize=8); ax.grid(axis="y", alpha=0.25)

    fig.suptitle("PAT test effects | procedural beam, numerical BEM reference (not a 3DGS recording)", fontsize=15)
    fig.savefig(OUT / "PAT测试效果图.png", dpi=180)
    plt.close(fig)

    (OUT / "PAT测试效果图说明.md").write_text(
        "# PAT 测试效果图说明\n\n"
        "图由已有 `02_PAT/outputs/pat_extended/` 的 NPZ/JSON 生成，没有重新运行仿真。\n\n"
        "- 左上：程序生成的小梁与三个听者位置。\n"
        "- 右上：同一梁、同一听者位置的 BEM 数值参考与 PAT 近似压力波形。\n"
        "- 左下：12 个振动模态的拟合误差和未参与拟合的外部点误差；绿色曲线为模态频率。\n"
        "- 右下：三个听者位置的音频相对误差。\n\n"
        "这些声音来自程序生成的梁和声学计算，不是 Ficus 或其他照片训练 3DGS 物体的录音。PAT 误差是相对当前 BEM 数值参考的误差。\n",
        encoding="utf-8",
    )


def neural_figure():
    p = ROOT / "remediation_20261101" / "neural" / "evaluations" / "radiation_longer"
    pred = np.load(p / "predictions.npz")
    metrics = load_json(p / "metrics.json")
    names = np.asarray(pred["sample_names"]).astype(str)
    errors = 100 * np.asarray(pred["relative_L2"], dtype=float)
    ref = np.asarray(pred["reference"])
    out = np.asarray(pred["predicted"])
    order = np.argsort(errors)
    picks = [int(order[0]), int(order[len(order) // 2]), int(order[-1])]
    labels = ["best", "middle", "worst"]

    fig = plt.figure(figsize=(15, 10), constrained_layout=True)
    gs = fig.add_gridspec(4, 3, height_ratios=[1.0, 1.3, 1.3, 1.3])
    ax = fig.add_subplot(gs[0, :])
    bars = ax.bar(np.arange(len(errors)), errors, color="#64748b")
    for i in picks:
        bars[i].set_color({picks[0]: "#16a34a", picks[1]: "#f59e0b", picks[2]: "#dc2626"}[i])
    ax.axhline(10, color="#dc2626", ls="--", lw=1, label="10% diagnostic line")
    ax.set_yscale("symlog", linthresh=10)
    ax.set_ylabel("Relative L2 error (%)")
    ax.set_xlabel("Held-out test map (24 total)")
    ax.set_title("NeuralSound radiation prediction: every held-out map")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.25)

    for row, (idx, label) in enumerate(zip(picks, labels), start=1):
        ax = fig.add_subplot(gs[row, 0])
        im = ax.imshow(ref[idx], aspect="auto", cmap="viridis")
        ax.set_title(f"{label}: reference\n{names[idx]} | {errors[idx]:.1f}%")
        ax.set_xlabel("direction sample"); ax.set_ylabel("direction sample")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        ax = fig.add_subplot(gs[row, 1])
        im = ax.imshow(out[idx], aspect="auto", cmap="viridis")
        ax.set_title(f"{label}: network prediction")
        ax.set_xlabel("direction sample"); ax.set_ylabel("direction sample")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        ax = fig.add_subplot(gs[row, 2])
        diff = np.abs(out[idx] - ref[idx])
        im = ax.imshow(diff, aspect="auto", cmap="magma")
        ax.set_title(f"{label}: absolute difference")
        ax.set_xlabel("direction sample"); ax.set_ylabel("direction sample")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

    fig.suptitle(
        "NeuralSound test effects | procedural box radiation maps, not photographs or 3DGS appearance",
        fontsize=15,
    )
    fig.savefig(OUT / "NeuralSound测试效果图.png", dpi=180)
    plt.close(fig)

    (OUT / "NeuralSound测试效果图说明.md").write_text(
        f"# NeuralSound 测试效果图说明\n\n"
        "图由已有 `remediation_20261101/neural/evaluations/radiation_longer/` 的预测数组生成，没有重新训练。\n\n"
        "- 上方：24 张未参与训练的测试声场图，按原始测试顺序排列；颜色标出最好、中间和最差样本。\n"
        "- 下方：每行分别为参考声场、网络预测和绝对差。\n"
        "- 颜色表示方向声辐射幅值，不是物体照片、位移动画或时间波形。\n\n"
        f"完整测试的平均相对 L2 误差为 {metrics['mean_relative_L2']*100:.2f}%，中位数为 {metrics['median_relative_L2']*100:.2f}%，最坏为 {metrics['maximum_relative_L2']*100:.2f}%。因此这是一张用于解释失败和误差分布的测试图，不能作为高精度通过图。\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    pat_figure()
    neural_figure()
    print(f"wrote figures to {OUT}")
