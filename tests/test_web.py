import unittest
from fastapi.testclient import TestClient
from vistora.api import create_app


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = TestClient(create_app())
        cls.client = cls.context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.context.__exit__(None, None, None)

    def test_home_and_pages(self):
        for path, target in [("/", 'id="cinema-scene"'), ("/discover", 'id="ask-form"'),
                             ("/catalogue", 'id="search-form"'), ("/lab", 'id="benchmark"'),
                             ("/watchlist", 'id="watchlist-results"'), ("/credits", 'id="credits-list"')]:
            with self.subTest(path=path):
                r = self.client.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertIn("text/html", r.headers["content-type"])
                self.assertIn(target, r.text)
                self.assertIn("/static/app.js", r.text)
                self.assertIn("/static/style.css", r.text)
                self.assertIn('href="/discover"',r.text)

    def test_static_assets(self):
        js = self.client.get("/static/app.js")
        css = self.client.get("/static/style.css")
        scene = self.client.get("/static/scene.js")
        library = self.client.get("/static/vendor/three.module.min.js")
        self.assertEqual(js.status_code, 200)
        self.assertEqual(css.status_code, 200)
        self.assertEqual(scene.status_code, 200)
        self.assertEqual(library.status_code, 200)
        self.assertIn("/api/ask", js.text)
        self.assertIn("/api/evaluation", js.text)
        self.assertIn("THREE.WebGLRenderer", scene.text)
        self.assertGreater(len(library.content), 100000)
        self.assertIn("text/css", css.headers["content-type"])

    def test_artwork_links_and_image_bytes(self):
        r = self.client.get("/api/artwork")
        self.assertEqual(r.status_code, 200)
        rows = r.json()["posters"]
        self.assertEqual(len(rows), 8)
        engine = self.client.app.state.engine
        for row in rows:
            self.assertEqual(engine.movies.loc[row["movie_id"], "title"], row["title"])
            pic = self.client.get(row["url"])
            self.assertEqual(pic.status_code, 200)
            self.assertEqual(pic.headers["content-type"],"image/webp")
            self.assertEqual(pic.content[:4],b"RIFF")
            self.assertEqual(self.client.get("/api/artwork/"+str(row["movie_id"])).json(),row)
        self.assertEqual(self.client.get("/api/artwork/999999").status_code,404)

    def test_existing_api_works(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        result = self.client.post("/api/ask", json={"query": "top 3 comedy movies"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()["recommendations"]), 3)


if __name__ == "__main__":
    unittest.main()
