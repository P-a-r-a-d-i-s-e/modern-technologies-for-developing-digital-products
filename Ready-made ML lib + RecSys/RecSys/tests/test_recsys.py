import io
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError
import pandas as pd
from recsys.data import _download_file, temporal_split
from recsys.metrics import hit_rate_at_k, ndcg_at_k, precision_at_k, recall_at_k
from recsys.models import (
    ContentBasedRecommender,
    CoOccurrenceRecommender,
    HybridRecommender,
    ItemBasedCFRecommender,
    PopularityRecommender,
)


def _synthetic_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    items = pd.DataFrame({
        "item_id": [1, 2, 3, 4, 5, 6],
        "title": [
            "Space Wars",
            "Star Odyssey",
            "Galactic Battle",
            "Romantic Autumn",
            "Love in Paris",
            "Comedy Night",
        ],
        "genres": [
            "Action Sci-Fi",
            "Action Sci-Fi",
            "Sci-Fi Adventure",
            "Drama Romance",
            "Romance Comedy",
            "Comedy",
        ],
    })
    rows = [
        (1, 1, 5.0, 10),
        (1, 2, 5.0, 20),
        (1, 4, 1.0, 30),
        (2, 1, 5.0, 10),
        (2, 2, 4.0, 20),
        (2, 3, 5.0, 30),
        (3, 4, 5.0, 10),
        (3, 5, 5.0, 20),
        (3, 6, 4.0, 30),
        (4, 1, 5.0, 10),
        (4, 3, 5.0, 20),
    ]
    ratings = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "timestamp"])
    return ratings, items


class TestMetrics(unittest.TestCase):
    def test_ranking_metrics(self) -> None:
        rec = [10, 20, 30, 40]
        rel = {20, 40, 50}
        self.assertAlmostEqual(precision_at_k(rec, rel, 4), 0.5)
        self.assertAlmostEqual(recall_at_k(rec, rel, 4), 2.0 / 3.0)
        self.assertEqual(hit_rate_at_k(rec, rel, 4), 1.0)
        self.assertGreater(ndcg_at_k(rec, rel, 4), 0.0)
        self.assertLessEqual(ndcg_at_k(rec, rel, 4), 1.0)


class TestTemporalSplit(unittest.TestCase):
    def test_split_preserves_order(self) -> None:
        rows = [(1, i, 4.0, i * 10) for i in range(1, 11)]
        df = pd.DataFrame(rows, columns=["user_id", "item_id", "rating", "timestamp"])
        train, test = temporal_split(df, test_ratio=0.2, min_interactions=5)
        self.assertEqual(len(train), 8)
        self.assertEqual(len(test), 2)
        self.assertLess(train["timestamp"].max(), test["timestamp"].min())


class TestModels(unittest.TestCase):
    def test_all_models_recommend_unseen(self) -> None:
        ratings, items = _synthetic_data()
        models = [
            PopularityRecommender(),
            CoOccurrenceRecommender(),
            ContentBasedRecommender(),
            ItemBasedCFRecommender(k_neighbors=3),
            HybridRecommender(alpha=0.7, k_neighbors=3, min_cf_items=2),
        ]
        for model in models:
            model.fit(ratings, items)
            recs = model.recommend(user_id=1, top_k=3)
            self.assertGreater(len(recs), 0)
            self.assertTrue(set(recs).isdisjoint({1, 2, 4}))
            cold_recs = model.recommend(user_id=999, top_k=3)
            self.assertEqual(len(cold_recs), 3)

    def test_cooccurrence_similar(self) -> None:
        ratings, items = _synthetic_data()
        cooc = CoOccurrenceRecommender().fit(ratings, items)
        sim = cooc.recommend_similar(item_id=1, top_k=2)
        self.assertIn(2, sim)


class TestDownloadFallback(unittest.TestCase):
    def test_download_ssl_fallback(self) -> None:
        calls = 0

        def fake_urlopen(url: str, context=None, timeout=30):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise URLError(ssl.SSLCertVerificationError("certificate verify failed"))
            return io.BytesIO(b"zip-payload")

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "ml-100k.zip"
            with patch("recsys.data.urlopen", side_effect=fake_urlopen):
                _download_file("https://example.com/ml-100k.zip", dest)
            self.assertEqual(dest.read_bytes(), b"zip-payload")
            self.assertGreaterEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
