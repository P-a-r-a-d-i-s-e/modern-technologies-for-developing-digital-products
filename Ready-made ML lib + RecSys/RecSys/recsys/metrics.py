import time
import tracemalloc
import numpy as np
import pandas as pd
from recsys.models import BaseRecommender


def precision_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if k <= 0:
        return 0.0
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / float(k)


def recall_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant or k <= 0:
        return 0.0
    hits = sum(1 for item in recommended[:k] if item in relevant)
    return hits / float(len(relevant))


def hit_rate_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant or k <= 0:
        return 0.0
    return 1.0 if any(item in relevant for item in recommended[:k]) else 0.0


def ndcg_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    if not relevant or k <= 0:
        return 0.0
    dcg = 0.0
    for rank, item in enumerate(recommended[:k], start=1):
        if item in relevant:
            dcg += 1.0 / np.log2(rank + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / np.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return float(dcg / idcg) if idcg > 0.0 else 0.0


def evaluate_ranking(
    model: BaseRecommender,
    test: pd.DataFrame,
    items: pd.DataFrame,
    k: int = 10,
    relevance_threshold: float = 4.0,
) -> dict[str, float]:
    relevant_by_user: dict[int, set[int]] = {}
    pos_test = test[test["rating"] >= relevance_threshold]
    for uid, group in pos_test.groupby("user_id", sort=False):
        relevant_by_user[int(uid)] = set(group["item_id"].astype(int).tolist())

    precisions = []
    recalls = []
    ndcgs = []
    hit_rates = []
    recommended_catalog: set[int] = set()

    t_pred_start = time.perf_counter()
    for uid, rel_items in relevant_by_user.items():
        recs = model.recommend(uid, top_k=k)
        recommended_catalog.update(recs)
        precisions.append(precision_at_k(recs, rel_items, k))
        recalls.append(recall_at_k(recs, rel_items, k))
        ndcgs.append(ndcg_at_k(recs, rel_items, k))
        hit_rates.append(hit_rate_at_k(recs, rel_items, k))
    pred_elapsed = time.perf_counter() - t_pred_start

    n_eval_users = max(len(relevant_by_user), 1)
    total_items = max(len(items), 1)

    return {
        "precision_at_k": float(np.mean(precisions)) if precisions else 0.0,
        "recall_at_k": float(np.mean(recalls)) if recalls else 0.0,
        "ndcg_at_k": float(np.mean(ndcgs)) if ndcgs else 0.0,
        "hit_rate_at_k": float(np.mean(hit_rates)) if hit_rates else 0.0,
        "coverage_at_k": len(recommended_catalog) / float(total_items),
        "latency_ms_per_user": (pred_elapsed * 1000.0) / n_eval_users,
        "evaluated_users": float(len(relevant_by_user)),
    }


def evaluate_model(
    model: BaseRecommender,
    train: pd.DataFrame,
    test: pd.DataFrame,
    items: pd.DataFrame,
    k: int = 10,
    relevance_threshold: float = 4.0,
) -> dict[str, float | str]:
    tracemalloc.start()
    t0 = time.perf_counter()
    model.fit(train, items)
    fit_time = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    ranking = evaluate_ranking(model, test, items, k=k, relevance_threshold=relevance_threshold)
    return {
        "model": model.name,
        **ranking,
        "fit_time_s": fit_time,
        "peak_mem_mb": peak_bytes / (1024.0 * 1024.0),
    }
