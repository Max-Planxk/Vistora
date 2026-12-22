import json
import subprocess
import sys
import unittest

from vistora import RecommendationEngine, parse_preferences, recommend_from_query


class ParserTests(unittest.TestCase):
    def test_explicit_genre_count_and_decade(self):
        p = parse_preferences("Top 5 sci-fi comedy movies from the 90s", user_id=1)
        self.assertEqual(p.genres, ("sci_fi", "comedy"))
        self.assertEqual((p.k, p.min_year, p.max_year, p.model), (5, 1990, 1999, "als"))

    def test_or_and_negation(self):
        p = parse_preferences("Action or comedy, no horror or thriller")
        self.assertEqual(p.any_genres, ("action", "comedy"))
        self.assertEqual(p.exclude_genres, ("horror", "thriller"))

    def test_mood_mapping(self):
        p = parse_preferences("I'm bored, no horror")
        self.assertEqual(p.mood, "bored")
        self.assertIn("comedy", p.any_genres)
        self.assertEqual(p.exclude_genres, ("horror",))
        self.assertEqual(p.model, "popularity")
        p = parse_preferences("Binge watch sci-fi")
        self.assertEqual(p.genres, ("sci_fi",))
        self.assertFalse(p.any_genres)
        self.assertTrue(any("runtime" in note for note in p.notes))

    def test_year_constraints(self):
        for query, expected in [
            ("drama between 1980 and 1995", (1980, 1995)),
            ("comedy after 1990 before 1995", (1991, 1994)),
            ("romance in 1997", (1997, 1997)),
            ("crime since 1994", (1994, None)),
        ]:
            with self.subTest(query=query):
                p = parse_preferences(query)
                self.assertEqual((p.min_year, p.max_year), expected)

    def test_unsupported_metadata(self):
        p = parse_preferences("latest movies on Netflix under 90 minutes")
        self.assertEqual(p.k, 10)
        self.assertTrue(any("historical" in s for s in p.notes))
        self.assertTrue(any("streaming" in s for s in p.notes))

    def test_word_boundaries_and_override(self):
        p = parse_preferences("I'm interested in a warm movie", model="weighted")
        self.assertEqual(p.genres, ())
        self.assertEqual(p.model, "weighted")

    def test_invalid_constraints(self):
        for prompt in ("", "top 0 films", "drama before 1980 after 1990",
                       "action and comedy or drama", "horror no horror"):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                parse_preferences(prompt)


class QueryIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = RecommendationEngine()

    def test_end_to_end_filters(self):
        result = recommend_from_query(self.engine, "Top 5 comedy or sci-fi, no horror, 1990s", user_id=1)
        self.assertEqual(len(result.recommendations), 5)
        for row in result.recommendations:
            self.assertTrue(set(row.genres) & {"comedy", "sci_fi"})
            self.assertNotIn("horror", row.genres)
            self.assertTrue(1990 <= row.year <= 1999)
            self.assertFalse(self.engine.seen[self.engine.user_index[1], self.engine.movie_index[row.movie_id]])

    def test_fallback_obeys_filters(self):
        for model in self.engine.MODELS:
            result = recommend_from_query(self.engine, "top 5 action or comedy without horror", model=model)
            self.assertTrue(result.recommendations)
            for row in result.recommendations:
                self.assertTrue(set(row.genres) & {"action", "comedy"})
                self.assertNotIn("horror", row.genres)

    def test_empty_matches_not_relaxed(self):
        result = recommend_from_query(self.engine, "comedy after 2020")
        self.assertEqual(result.recommendations, ())

    def test_cli_json(self):
        proc = subprocess.run([sys.executable, "-m", "vistora", "--json", "ask",
                               "top 3 action movies before 1990", "--user", "1"],
                              capture_output=True, text=True, check=True)
        data = json.loads(proc.stdout)
        self.assertEqual(data["preferences"]["genres"], ["action"])
        self.assertEqual(data["preferences"]["max_year"], 1989)
        self.assertEqual(len(data["recommendations"]), 3)


if __name__ == "__main__":
    unittest.main()
