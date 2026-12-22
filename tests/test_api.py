"""Exercise the HTTP contract using FastAPI's in-process test client."""
import unittest

from fastapi.testclient import TestClient

from vistora.api import create_app


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client_context = TestClient(cls.app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def test_health_and_metadata(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertEqual(len(r.json()["models"]), 6)
        self.assertEqual(len(self.client.get("/api/models").json()), 6)
        self.assertIn("sci_fi", self.client.get("/api/genres").json())
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_recommend_matches_engine(self):
        r = self.client.get("/api/recommend", params={"user_id": 1, "model": "als", "k": 5})
        self.assertEqual(r.status_code, 200)
        engine = self.app.state.engine
        self.assertEqual([x["movie_id"] for x in r.json()], [x.movie_id for x in engine.recommend(1, "als", 5)])
        self.assertEqual(r.json()[0]["score_type"], "raw_als_ranking_score")

    def test_filters(self):
        r = self.client.get("/api/recommend", params=[
            ("user_id", 1), ("model", "weighted"), ("k", 5),
            ("any_genres", "comedy"), ("any_genres", "sci_fi"),
            ("exclude_genres", "horror"), ("min_year", 1990),
        ])
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json())
        for movie in r.json():
            self.assertTrue({"comedy", "sci_fi"} & set(movie["genres"]))
            self.assertNotIn("horror", movie["genres"])
            self.assertGreaterEqual(movie["year"], 1990)

    def test_ask(self):
        r = self.client.post("/api/ask", json={"query": "Top 5 sci-fi comedy movies from the 90s", "user_id": 1})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["preferences"]["genres"], ["sci_fi", "comedy"])
        self.assertEqual(len(body["recommendations"]), 5)
        for movie in body["recommendations"]:
            self.assertTrue({"sci_fi", "comedy"} <= set(movie["genres"]))
            self.assertTrue(1990 <= movie["year"] <= 1999)

    def test_search_and_similar(self):
        r = self.client.get("/api/search", params={"q": "Star Wars"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()[0]["movie_id"], 50)
        r = self.client.get("/api/similar/50", params={"k": 5})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 5)
        self.assertNotIn(50, [movie["movie_id"] for movie in r.json()])

    def test_fallback_and_empty_result(self):
        r = self.client.get("/api/recommend", params={"user_id": 999999, "model": "als", "k": 3})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(all(movie["source"] == "weighted_fallback" for movie in r.json()))
        r = self.client.post("/api/ask", json={"query": "comedy after 2020"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["recommendations"], [])

    def test_invalid_requests(self):
        self.assertEqual(self.client.get("/api/recommend?k=0").status_code, 422)
        self.assertEqual(self.client.get("/api/recommend?model=invalid").status_code, 422)
        self.assertEqual(self.client.get("/api/recommend?genres=invalid").status_code, 400)
        self.assertEqual(self.client.get("/api/recommend?min_year=2000&max_year=1990").status_code, 400)
        self.assertEqual(self.client.post("/api/ask", json={"query": ""}).status_code, 422)
        self.assertEqual(self.client.post("/api/ask", json={"query": "   "}).status_code, 400)
        self.assertEqual(self.client.get("/api/similar/999999").status_code, 404)

    def test_evaluation(self):
        r = self.client.get("/api/evaluation")
        # Notebook 04 is optional at inference time.
        if r.status_code == 404:
            self.assertIn("Notebook 04", r.json()["detail"])
        else:
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.json()["rating_metrics"]), 5)
            self.assertEqual(len(r.json()["ranking_metrics"]), 18)


if __name__ == "__main__":
    unittest.main()
