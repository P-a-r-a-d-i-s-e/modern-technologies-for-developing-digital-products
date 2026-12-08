import argparse
import json
from pathlib import Path
from recsys.data import load_movielens, temporal_split
from recsys.metrics import evaluate_model, evaluate_ranking
from recsys.models import (
    ContentBasedRecommender,
    CoOccurrenceRecommender,
    HybridRecommender,
    ItemBasedCFRecommender,
    PopularityRecommender,
)
from recsys.plots import generate_charts


def format_table(results: list[dict[str, float | str]], k: int) -> str:
    header = (
        f"{'Model':<28} | {'P@'+str(k):>7} | {'R@'+str(k):>7} | "
        f"{'NDCG@'+str(k):>8} | {'HR@'+str(k):>7} | {'Cov@'+str(k):>7} | "
        f"{'Fit(s)':>7} | {'Lat(ms)':>8} | {'RAM(MB)':>8}"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for r in results:
        lines.append(
            f"{str(r['model']):<28} | "
            f"{float(r['precision_at_k']):>7.4f} | "
            f"{float(r['recall_at_k']):>7.4f} | "
            f"{float(r['ndcg_at_k']):>8.4f} | "
            f"{float(r['hit_rate_at_k']):>7.4f} | "
            f"{float(r['coverage_at_k']):>7.4f} | "
            f"{float(r['fit_time_s']):>7.3f} | "
            f"{float(r['latency_ms_per_user']):>8.3f} | "
            f"{float(r['peak_mem_mb']):>8.2f}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="MovieLens 100K RecSys Benchmark")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--alpha", type=float, default=0.75)
    parser.add_argument("--k-neighbors", type=int, default=40)
    parser.add_argument("--user-id", type=int, default=196)
    parser.add_argument("--item-id", type=int, default=50)
    parser.add_argument("--output-json", type=Path, default=Path("reports/metrics.json"))
    parser.add_argument("--plots", action="store_true")
    args = parser.parse_args()

    ratings, items = load_movielens(args.data_dir)
    train, test = temporal_split(ratings, test_ratio=0.2, min_interactions=10)
    title_map = dict(zip(items["item_id"].astype(int), items["title"].astype(str)))

    models = [
        PopularityRecommender(),
        CoOccurrenceRecommender(),
        ContentBasedRecommender(),
        ItemBasedCFRecommender(k_neighbors=args.k_neighbors),
        HybridRecommender(alpha=args.alpha, k_neighbors=args.k_neighbors),
    ]

    results = [evaluate_model(m, train, test, items, k=args.top_k) for m in models]

    print(f"Dataset: MovieLens 100K | Train: {len(train)} | Test: {len(test)} | Items: {len(items)}")
    print(format_table(results, args.top_k))

    hybrid_model = models[-1]
    cooc_model = models[1]
    print(f"\nTop-{args.top_k} Hybrid recommendations for user_id={args.user_id}:")
    for rank, iid in enumerate(hybrid_model.recommend(args.user_id, top_k=args.top_k), start=1):
        print(f"  {rank:>2}. [{iid}] {title_map.get(iid, 'Unknown')}")

    if isinstance(cooc_model, CoOccurrenceRecommender):
        print(f"\nAlso watched with item_id={args.item_id} ({title_map.get(args.item_id, 'Unknown')}):")
        for rank, iid in enumerate(cooc_model.recommend_similar(args.item_id, top_k=5), start=1):
            print(f"  {rank:>2}. [{iid}] {title_map.get(iid, 'Unknown')}")

    alpha_sweep = []
    if args.plots and isinstance(hybrid_model, HybridRecommender):
        original_alpha = hybrid_model.alpha
        for a in [0.0, 0.25, 0.5, 0.75, 0.85, 1.0]:
            hybrid_model.alpha = a
            res = evaluate_ranking(hybrid_model, test, items, k=args.top_k)
            alpha_sweep.append({
                "alpha": a,
                "ndcg_at_k": float(res["ndcg_at_k"]),
                "coverage_at_k": float(res["coverage_at_k"]),
                "precision_at_k": float(res["precision_at_k"]),
            })
        hybrid_model.alpha = original_alpha
        generate_charts(results, alpha_sweep, Path("reports/figures"))

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "dataset": {
            "total_ratings": int(len(ratings)),
            "train_ratings": int(len(train)),
            "test_ratings": int(len(test)),
            "n_users": int(ratings["user_id"].nunique()),
            "n_items": int(len(items)),
        },
        "top_k": args.top_k,
        "results": results,
        "alpha_sweep": alpha_sweep,
    }
    args.output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
