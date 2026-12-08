from abc import ABC, abstractmethod
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize


def _minmax(values: np.ndarray) -> np.ndarray:
    v_min = float(values.min())
    v_max = float(values.max())
    if v_max - v_min < 1e-12:
        return np.zeros_like(values, dtype=np.float32)
    return ((values - v_min) / (v_max - v_min)).astype(np.float32)


class BaseRecommender(ABC):
    name: str = "Base"

    def _init_index(self, train: pd.DataFrame, items: pd.DataFrame) -> None:
        self.item_ids = items["item_id"].to_numpy(dtype=int)
        self.item_to_idx = {int(iid): idx for idx, iid in enumerate(self.item_ids)}
        self.user_ids = np.sort(train["user_id"].unique())
        self.user_to_idx = {int(uid): idx for idx, uid in enumerate(self.user_ids)}
        self.user_seen: dict[int, set[int]] = {}
        for uid, group in train.groupby("user_id", sort=False):
            self.user_seen[int(uid)] = set(group["item_id"].astype(int).tolist())

    @abstractmethod
    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "BaseRecommender":
        raise NotImplementedError

    @abstractmethod
    def score_all(self, user_id: int) -> np.ndarray:
        raise NotImplementedError

    def recommend(self, user_id: int, top_k: int = 10) -> list[int]:
        scores = self.score_all(user_id).copy()
        seen = self.user_seen.get(int(user_id), set())
        if seen:
            seen_idx = [self.item_to_idx[iid] for iid in seen if iid in self.item_to_idx]
            if seen_idx:
                scores[seen_idx] = -np.inf
        k = min(top_k, len(self.item_ids))
        top_idx = np.argpartition(scores, -k)[-k:]
        top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]
        return [int(self.item_ids[i]) for i in top_idx if np.isfinite(scores[i])]


class PopularityRecommender(BaseRecommender):
    name = "Popularity (Bayesian WR)"

    def __init__(self, quantile: float = 0.75) -> None:
        self.quantile = quantile
        self.pop_scores = np.array([], dtype=np.float32)

    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "PopularityRecommender":
        self._init_index(train, items)
        stats = train.groupby("item_id")["rating"].agg(["count", "mean"])
        c_global = float(train["rating"].mean())
        m = float(stats["count"].quantile(self.quantile)) if len(stats) > 0 else 1.0
        m = max(m, 1.0)
        scores = np.full(len(self.item_ids), c_global * 0.5, dtype=np.float32)
        for iid, row in stats.iterrows():
            idx = self.item_to_idx.get(int(iid))
            if idx is not None:
                v = float(row["count"])
                r = float(row["mean"])
                scores[idx] = (v / (v + m)) * r + (m / (v + m)) * c_global
        self.pop_scores = scores
        return self

    def score_all(self, user_id: int) -> np.ndarray:
        return self.pop_scores


class CoOccurrenceRecommender(BaseRecommender):
    name = "Co-Occurrence (Heuristic)"

    def __init__(self, min_rating: float = 4.0) -> None:
        self.min_rating = min_rating
        self.cooc_matrix = np.array([], dtype=np.float32)
        self.user_pos_matrix = csr_matrix((0, 0), dtype=np.float32)
        self.fallback = PopularityRecommender()

    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "CoOccurrenceRecommender":
        self._init_index(train, items)
        self.fallback.fit(train, items)
        pos = train[train["rating"] >= self.min_rating]
        valid = [
            (self.user_to_idx[int(u)], self.item_to_idx[int(i)])
            for u, i in zip(pos["user_id"], pos["item_id"])
            if int(u) in self.user_to_idx and int(i) in self.item_to_idx
        ]
        n_users = len(self.user_ids)
        n_items = len(self.item_ids)
        if valid:
            r_idx, c_idx = zip(*valid)
            vals = np.ones(len(valid), dtype=np.float32)
            mat = csr_matrix((vals, (r_idx, c_idx)), shape=(n_users, n_items), dtype=np.float32)
        else:
            mat = csr_matrix((n_users, n_items), dtype=np.float32)
        self.user_pos_matrix = mat
        raw_cooc = (mat.T @ mat).toarray().astype(np.float32)
        np.fill_diagonal(raw_cooc, 0.0)
        deg = np.asarray(mat.sum(axis=0)).ravel().astype(np.float32)
        denom = np.sqrt(np.outer(deg, deg))
        denom[denom == 0.0] = 1.0
        self.cooc_matrix = (raw_cooc / denom).astype(np.float32)
        return self

    def score_all(self, user_id: int) -> np.ndarray:
        uidx = self.user_to_idx.get(int(user_id))
        if uidx is None:
            return self.fallback.score_all(user_id)
        u_vec = self.user_pos_matrix[uidx]
        if u_vec.nnz == 0:
            return self.fallback.score_all(user_id)
        return (self.cooc_matrix[:, u_vec.indices] @ u_vec.data).astype(np.float32)

    def recommend_similar(self, item_id: int, top_k: int = 10) -> list[int]:
        idx = self.item_to_idx.get(int(item_id))
        if idx is None:
            return []
        scores = self.cooc_matrix[idx].copy()
        scores[idx] = -np.inf
        k = min(top_k, len(self.item_ids) - 1)
        top_idx = np.argpartition(scores, -k)[-k:]
        top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]
        return [int(self.item_ids[i]) for i in top_idx if scores[i] > 0]


class ContentBasedRecommender(BaseRecommender):
    name = "Content-Based (TF-IDF)"

    def __init__(self, min_positive: float = 3.0) -> None:
        self.min_positive = min_positive
        self.item_features = np.array([], dtype=np.float32)
        self.user_profiles: dict[int, np.ndarray] = {}
        self.fallback = PopularityRecommender()

    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "ContentBasedRecommender":
        self._init_index(train, items)
        self.fallback.fit(train, items)
        corpus = (
            items["genres"].fillna("")
            + " "
            + items["genres"].fillna("")
            + " "
            + items["title"].fillna("")
        ).tolist()
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
        self.item_features = normalize(vectorizer.fit_transform(corpus)).toarray().astype(np.float32)
        self.user_profiles = {}
        for uid, group in train.groupby("user_id", sort=False):
            weights = []
            indices = []
            for iid, r in zip(group["item_id"], group["rating"]):
                idx = self.item_to_idx.get(int(iid))
                if idx is not None and r >= self.min_positive:
                    indices.append(idx)
                    weights.append(float(r - 2.5))
            if indices:
                w = np.asarray(weights, dtype=np.float32)
                profile = (w @ self.item_features[indices]).astype(np.float32)
                norm = float(np.linalg.norm(profile))
                if norm > 1e-12:
                    self.user_profiles[int(uid)] = profile / norm
        return self

    def score_all(self, user_id: int) -> np.ndarray:
        profile = self.user_profiles.get(int(user_id))
        if profile is None:
            return self.fallback.score_all(user_id)
        return (self.item_features @ profile).astype(np.float32)


class ItemBasedCFRecommender(BaseRecommender):
    name = "Item-Based CF (KNN)"

    def __init__(self, k_neighbors: int = 40) -> None:
        self.k_neighbors = k_neighbors
        self.sim_matrix = np.array([], dtype=np.float32)
        self.rating_matrix = csr_matrix((0, 0), dtype=np.float32)
        self.fallback = PopularityRecommender()

    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "ItemBasedCFRecommender":
        self._init_index(train, items)
        self.fallback.fit(train, items)
        valid = [
            (self.user_to_idx[int(u)], self.item_to_idx[int(i)], float(r))
            for u, i, r in zip(train["user_id"], train["item_id"], train["rating"])
            if int(u) in self.user_to_idx and int(i) in self.item_to_idx
        ]
        n_users = len(self.user_ids)
        n_items = len(self.item_ids)
        if valid:
            r_idx, c_idx, vals = zip(*valid)
            self.rating_matrix = csr_matrix(
                (np.asarray(vals, dtype=np.float32), (r_idx, c_idx)),
                shape=(n_users, n_items),
                dtype=np.float32,
            )
        else:
            self.rating_matrix = csr_matrix((n_users, n_items), dtype=np.float32)
        sim = cosine_similarity(self.rating_matrix.T, dense_output=True).astype(np.float32)
        np.fill_diagonal(sim, 0.0)
        if 0 < self.k_neighbors < n_items:
            pruned = np.zeros_like(sim)
            top_idx = np.argpartition(sim, -self.k_neighbors, axis=1)[:, -self.k_neighbors :]
            rows = np.arange(n_items)[:, None]
            pruned[rows, top_idx] = sim[rows, top_idx]
            sim = pruned
        self.sim_matrix = sim
        return self

    def score_all(self, user_id: int) -> np.ndarray:
        uidx = self.user_to_idx.get(int(user_id))
        if uidx is None:
            return self.fallback.score_all(user_id)
        u_vec = self.rating_matrix[uidx]
        if u_vec.nnz == 0:
            return self.fallback.score_all(user_id)
        return (self.sim_matrix[:, u_vec.indices] @ u_vec.data).astype(np.float32)


class HybridRecommender(BaseRecommender):
    name = "Hybrid (CF + Content)"

    def __init__(self, alpha: float = 0.75, k_neighbors: int = 40, min_cf_items: int = 5) -> None:
        self.alpha = alpha
        self.min_cf_items = min_cf_items
        self.cf = ItemBasedCFRecommender(k_neighbors=k_neighbors)
        self.cb = ContentBasedRecommender()
        self.pop = PopularityRecommender()

    def fit(self, train: pd.DataFrame, items: pd.DataFrame) -> "HybridRecommender":
        self._init_index(train, items)
        self.cf.fit(train, items)
        self.cb.fit(train, items)
        self.pop.fit(train, items)
        return self

    def score_all(self, user_id: int) -> np.ndarray:
        seen_count = len(self.user_seen.get(int(user_id), set()))
        if seen_count < self.min_cf_items:
            cb_norm = _minmax(self.cb.score_all(user_id))
            pop_norm = _minmax(self.pop.score_all(user_id))
            return (0.5 * cb_norm + 0.5 * pop_norm).astype(np.float32)
        cf_norm = _minmax(self.cf.score_all(user_id))
        cb_norm = _minmax(self.cb.score_all(user_id))
        return (self.alpha * cf_norm + (1.0 - self.alpha) * cb_norm).astype(np.float32)
