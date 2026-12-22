"""Integration tests using artifacts from Notebooks 02 and 03."""
import json
import subprocess
import sys
import unittest

import numpy as np

from vistora import RecommendationEngine


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = RecommendationEngine()

    def ids(self, rows):
        return [row.movie_id for row in rows]

    def test_all_models_return_unseen_unique_movies(self):
        e = self.engine
        for uid in (1, 2, 100, int(e.user_ids[-1])):
            observed = set(e.movie_ids[e.seen[e.user_index[uid]]])
            for model in e.MODELS:
                with self.subTest(user=uid, model=model):
                    ids = self.ids(e.recommend(uid, model, 10))
                    self.assertEqual(len(ids), 10)
                    self.assertEqual(len(set(ids)), 10)
                    self.assertFalse(set(ids) & observed)

    def test_anonymous_fallbacks(self):
        e = self.engine
        self.assertEqual(self.ids(e.recommend(None, "content")), self.ids(e.recommend(None, "popularity")))
        for model in ("user_knn", "item_knn", "als"):
            rows = e.recommend(999999, model)
            self.assertEqual(self.ids(rows), self.ids(e.recommend(None, "weighted")))
            self.assertTrue(all(x.source == "weighted_fallback" for x in rows))

    def test_genre_year_filters_and_fallback(self):
        e = self.engine
        for model in e.MODELS:
            for uid in (1, None):
                rows = e.recommend(uid, model, 10, ["sci-fi"], 1980, 1998)
                self.assertTrue(rows)
                self.assertTrue(all("sci_fi" in x.genres and 1980 <= x.year <= 1998 for x in rows))
        self.assertEqual(e.recommend(1, min_year=2020), [])

    def test_search_and_similar(self):
        e = self.engine
        results = e.search("Star Wars")
        self.assertIn(50, self.ids(results))
        similar = e.similar(50, 10)
        self.assertNotIn(50, self.ids(similar))
        self.assertTrue(all(0 < x.score <= 1 for x in similar))

    def test_als_sort(self):
        rows = self.engine.recommend(1, "als", 20)
        scores = [x.score for x in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_validation(self):
        e = self.engine
        for kwargs in ({"model": "nope"}, {"k": 0}, {"k": 101}, {"genres": ["nope"]}, {"min_year": 2000, "max_year": 1900}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                e.recommend(**kwargs)
        with self.assertRaises(ValueError):
            e.search("")
        with self.assertRaises(ValueError):
            e.similar(-1)

    def test_cli_json(self):
        result = subprocess.run([sys.executable, "-m", "vistora", "--json", "recommend", "--user", "1",
                                 "--model", "als", "--k", "5"], capture_output=True, text=True, check=True)
        rows = json.loads(result.stdout)
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["movie_id"] for r in rows], self.ids(self.engine.recommend(1, "als", 5)))

    def test_saved_ranking_parity(self):
        # Independent lexsort reference matching Notebook 04 candidate and tie rules.
        e = self.engine
        u = e.user_index[1]
        for name, values in [("popularity", e.counts), ("weighted", e.weighted)]:
            idx = np.flatnonzero(~e.seen[u] & (e.counts > 0))
            ranked = idx[np.lexsort((e.movie_ids[idx], -values[idx]))[:10]]
            self.assertEqual(self.ids(e.recommend(1, name)), e.movie_ids[ranked].tolist())
        for name in ("user_knn", "item_knn", "als"):
            idx = np.flatnonzero(~e.seen[u])
            ranked = idx[np.lexsort((e.movie_ids[idx], -e.counts[idx], -e.predictions[name][u, idx]))[:10]]
            self.assertEqual(self.ids(e.recommend(1, name)), e.movie_ids[ranked].tolist())


if __name__ == "__main__":
    unittest.main()
