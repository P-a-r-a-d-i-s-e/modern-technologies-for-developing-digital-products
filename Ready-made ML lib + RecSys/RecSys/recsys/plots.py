from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def _short_name(name: str) -> str:
    mapping = {
        "Popularity (Bayesian WR)": "Popularity",
        "Co-Occurrence (Heuristic)": "Co-Occurrence",
        "Content-Based (TF-IDF)": "Content-Based",
        "Item-Based CF (KNN)": "Item-Based CF",
        "Hybrid (CF + Content)": "Hybrid",
    }
    return mapping.get(name, name)


def generate_charts(
    results: list[dict[str, float | str]],
    alpha_sweep: list[dict[str, float]],
    out_dir: Path,
) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.8,
    })
    generated: list[Path] = []

    names = [_short_name(str(r["model"])) for r in results]
    x = np.arange(len(names))
    width = 0.2

    fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=220)
    metrics_cfg = [
        ("precision_at_k", "Precision@10", "#1b4965"),
        ("recall_at_k", "Recall@10", "#2a9d8f"),
        ("ndcg_at_k", "NDCG@10", "#e76f51"),
        ("coverage_at_k", "Coverage@10", "#6d597a"),
    ]
    for offset_idx, (key, label, color) in enumerate(metrics_cfg):
        vals = [float(r[key]) for r in results]
        bars = ax.bar(x + (offset_idx - 1.5) * width, vals, width, label=label, color=color)
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.3f}",
                xy=(bar.get_x() + bar.get_width() / 2.0, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylabel("Значение метрики")
    ax.set_title("Сравнение моделей рекомендаций (Top-10, MovieLens 100K)")
    ax.set_ylim(0.0, max(max(float(r[k]) for r in results) for k, _, _ in metrics_cfg) * 1.18)
    ax.grid(axis="y", linestyle="--", alpha=0.45)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    p1 = out_dir / "metrics_comparison.png"
    fig.savefig(p1, bbox_inches="tight")
    plt.close(fig)
    generated.append(p1)

    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=220)
    latencies = [float(r["latency_ms_per_user"]) for r in results]
    ndcgs = [float(r["ndcg_at_k"]) for r in results]
    mems = [float(r["peak_mem_mb"]) for r in results]
    palette = ["#64748b", "#2a9d8f", "#457b9d", "#e76f51", "#1b4965"]
    offsets = {
        "Popularity": (10, 4),
        "Co-Occurrence": (-110, -22),
        "Content-Based": (24, -4),
        "Item-Based CF": (16, 8),
        "Hybrid": (-120, -4),
    }
    for idx, (lat, ndcg, mem, lbl) in enumerate(zip(latencies, ndcgs, mems, names)):
        ax.scatter(lat, ndcg, s=max(90.0, mem * 11.0), color=palette[idx % len(palette)], alpha=0.88, edgecolors="#0f172a", linewidth=0.8)
        dx, dy = offsets.get(lbl, (8, 4))
        ax.annotate(
            f"{lbl} ({mem:.1f} MB)",
            xy=(lat, ndcg),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8,
        )
    ax.set_xlabel("Время инференса на пользователя (мс)")
    ax.set_ylabel("NDCG@10")
    ax.set_title("Компромисс: качество ранжирования и задержка инференса")
    ax.grid(True, linestyle="--", alpha=0.45)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(left=-0.1, right=max(latencies) * 1.28 + 0.1)
    ax.set_ylim(bottom=0.0, top=max(ndcgs) * 1.2)
    fig.tight_layout()
    p2 = out_dir / "latency_vs_quality.png"
    fig.savefig(p2, bbox_inches="tight")
    plt.close(fig)
    generated.append(p2)

    if alpha_sweep:
        alphas = [row["alpha"] for row in alpha_sweep]
        a_ndcg = [row["ndcg_at_k"] for row in alpha_sweep]
        a_cov = [row["coverage_at_k"] for row in alpha_sweep]
        fig, ax1 = plt.subplots(figsize=(7.2, 3.8), dpi=220)
        l1 = ax1.plot(alphas, a_ndcg, marker="o", color="#1b4965", linewidth=2.0, label="NDCG@10")
        ax1.set_xlabel("Вес коллаборативной компоненты (alpha)", labelpad=8)
        ax1.set_ylabel("NDCG@10", color="#1b4965")
        ax1.tick_params(axis="y", labelcolor="#1b4965")
        ax1.grid(True, linestyle="--", alpha=0.45)
        ax1.spines["top"].set_visible(False)
        ax2 = ax1.twinx()
        l2 = ax2.plot(alphas, a_cov, marker="s", linestyle="--", color="#e76f51", linewidth=1.8, label="Coverage@10")
        ax2.set_ylabel("Coverage@10", color="#e76f51")
        ax2.tick_params(axis="y", labelcolor="#e76f51")
        ax2.spines["top"].set_visible(False)
        lines = l1 + l2
        labels = [line.get_label() for line in lines]
        ax1.legend(lines, labels, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=2)
        ax1.set_title("Чувствительность гибридной модели к коэффициенту alpha")
        fig.tight_layout()
        p3 = out_dir / "hybrid_alpha_curve.png"
        fig.savefig(p3, bbox_inches="tight")
        plt.close(fig)
        generated.append(p3)

    return generated
