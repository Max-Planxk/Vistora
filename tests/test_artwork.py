import io
import json
import os
import unittest
from unittest.mock import patch
from vistora.artwork import clean_title, remote_poster


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        remote_poster.cache_clear()
    def tearDown(self):
        remote_poster.cache_clear()

    def test_title_cleaning(self):
        self.assertEqual(clean_title("Maltese Falcon, The (1941)"), "The Maltese Falcon")

    def test_no_key_no_network(self):
        with patch.dict(os.environ, {"TMDB_READ_TOKEN": ""}), patch("vistora.artwork.urlopen") as call:
            self.assertIsNone(remote_poster(50,"Star Wars (1977)",1977))
            call.assert_not_called()

    def test_exact_title_and_year(self):
        results={"results":[{"title":"Star Wars","release_date":"2005-01-01","poster_path":"/wrong.jpg","id":2},
                            {"title":"Star Wars","release_date":"1977-05-25","poster_path":"/right.jpg","id":11}]}
        with patch.dict(os.environ, {"TMDB_READ_TOKEN": "not-a-real-token"}), patch("vistora.artwork.urlopen",return_value=io.BytesIO(json.dumps(results).encode())):
            row=remote_poster(50,"Star Wars (1977)",1977)
            self.assertEqual(row["url"],"https://image.tmdb.org/t/p/w500/right.jpg")
            self.assertEqual(row["source"],"https://www.themoviedb.org/movie/11")

    def test_reject_wrong_title(self):
        results={"results":[{"title":"Different movie","release_date":"1977-05-25","poster_path":"/wrong.jpg","id":2}]}
        with patch.dict(os.environ, {"TMDB_READ_TOKEN": "not-a-real-token"}), patch("vistora.artwork.urlopen",return_value=io.BytesIO(json.dumps(results).encode())):
            self.assertIsNone(remote_poster(50,"Star Wars (1977)",1977))


if __name__ == "__main__":
    unittest.main()
