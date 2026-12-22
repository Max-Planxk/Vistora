"""Serve the trained MovieLens models without rerunning the notebooks.

Only training interactions, catalogue metadata and frozen artifacts are loaded.
The held-out test split is deliberately never read at inference time.
"""
from dataclasses import dataclass
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy import sparse


@dataclass(frozen=True)
class Recommendation:
    movie_id: int
    title: str
    year: int | None
    genres: tuple[str, ...]
    score: float
    score_type: str
    source: str
    training_rating_count: int


class RecommendationEngine:
    MODELS = ("popularity", "weighted", "content", "user_knn", "item_knn", "als")

    def __init__(self, data_dir: str | Path | None = None):
        self.data_dir = Path(data_dir) if data_dir is not None else (
            Path(__file__).resolve().parents[1] / "datasets" / "processed"
        )
        self.model_dir = self.data_dir / "models"
        try:
            self._load()
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"Missing processed data/model artifact: {exc.filename}. "
                "Run Notebooks 02 and 03 first."
            ) from exc

    def _npz(self, filename):
        with np.load(self.model_dir / filename, allow_pickle=False) as z:
            return {name: z[name] for name in z.files}

    @staticmethod
    def _alignment(source_ids, target_ids):
        index = pd.Index(source_ids)
        if not index.is_unique or len(index) != len(target_ids):
            raise ValueError("Artifact IDs do not match catalogue dimensions.")
        positions = index.get_indexer(target_ids)
        if (positions < 0).any():
            raise ValueError("Artifact IDs do not match catalogue.")
        return positions

    def _load(self):
        mapping = json.loads((self.data_dir / "index_mappings.json").read_text())
        self.user_ids = np.asarray(mapping["user_ids"], dtype=np.int64)
        self.movie_ids = np.asarray(mapping["movie_ids"], dtype=np.int64)
        self.user_index = {int(uid): i for i, uid in enumerate(self.user_ids)}
        self.movie_index = {int(mid): i for i, mid in enumerate(self.movie_ids)}
        self.movies = pd.read_csv(self.data_dir / "movies.csv").set_index("movie_id").loc[self.movie_ids]
        self.genres = tuple(json.loads((self.model_dir / "content_config.json").read_text())["genre_columns"])
        self.genre_flags = self.movies.loc[:, list(self.genres)].to_numpy(dtype=bool)
        train_matrix = sparse.load_npz(self.data_dir / "train_matrix.npz")
        self.seen = train_matrix.toarray() > 0
        shape = (len(self.user_ids), len(self.movie_ids))
        if self.seen.shape != shape:
            raise ValueError("Training matrix shape mismatch.")
        self.counts = self.seen.sum(axis=0)
        pop = pd.read_csv(self.model_dir / "popularity_scores.csv").set_index("movie_id").loc[self.movie_ids]
        if not np.array_equal(self.counts, pop.n_ratings.to_numpy()):
            raise ValueError("Popularity counts mismatch. Regenerate Notebook 03 artifacts.")
        self.weighted = pop.weighted_rating.to_numpy(dtype=float)
        content = self._npz("content_model.npz")
        u = self._alignment(content["user_ids"], self.user_ids)
        m = self._alignment(content["movie_ids"], self.movie_ids)
        self.genre_vectors = content["genre_vectors"][m]
        self.user_profiles = content["user_profiles"][u]
        if self.genre_vectors.shape != (shape[1], len(self.genres)) or self.user_profiles.shape != (shape[0], len(self.genres)):
            raise ValueError("Content artifact dimensions mismatch.")
        self.predictions = {}
        self.support = {}
        for file, keys in [
            ("collaborative_model.npz", [("user_knn", "user_predictions", "user_support"), ("item_knn", "item_predictions", "item_support")]),
            ("matrix_factorization_model.npz", [("als", "ranking_scores", "support")]),
        ]:
            model = self._npz(file)
            u = self._alignment(model["user_ids"], self.user_ids)
            m = self._alignment(model["movie_ids"], self.movie_ids)
            for name, score_key, support_key in keys:
                self.predictions[name] = model[score_key][np.ix_(u, m)]
                self.support[name] = model[support_key][np.ix_(u, m)].astype(bool)
                if self.predictions[name].shape != shape or not np.isfinite(self.predictions[name]).all():
                    raise ValueError(f"Invalid prediction matrix: {name}")
        if not np.isfinite(self.weighted).all() or not np.isfinite(self.genre_vectors).all() or not np.isfinite(self.user_profiles).all():
            raise ValueError("Non-finite model scores.")

    @staticmethod
    def _check_k(k):
        if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= 100:
            raise ValueError("k must be an integer between 1 and 100.")

    def _filter(self, genres=(), min_year=None, max_year=None, *, any_genres=(), exclude_genres=()):
        """All requested genres must match. Unknown years fail year filters."""
        mask = np.ones(len(self.movie_ids), dtype=bool)
        def genre_columns(values):
            if isinstance(values, str):
                values = (values,)
            columns = []
            for genre in values:
                normalized = genre.strip().lower().replace("-", "_").replace(" ", "_")
                if normalized not in self.genres:
                    raise ValueError(f"Unknown genre {genre!r}. Available: {', '.join(self.genres)}")
                columns.append(self.genres.index(normalized))
            return columns

        required = genre_columns(genres)
        alternatives = genre_columns(any_genres)
        forbidden = genre_columns(exclude_genres)
        if required:
            mask &= self.genre_flags[:, required].all(axis=1)
        if alternatives:
            mask &= self.genre_flags[:, alternatives].any(axis=1)
        if forbidden:
            mask &= ~self.genre_flags[:, forbidden].any(axis=1)
        if min_year is not None and max_year is not None and min_year > max_year:
            raise ValueError("min_year must not exceed max_year.")
        years = self.movies.release_year.to_numpy(dtype=float, na_value=np.nan)
        if min_year is not None:
            mask &= years >= min_year
        if max_year is not None:
            mask &= years <= max_year
        return mask

    def _rank(self, mask, score, k, tie_count=False):
        indices = np.flatnonzero(mask)
        # np.lexsort uses the LAST key as the primary sort key.
        if tie_count:
            keys = (self.movie_ids[indices], -self.counts[indices], -score[indices])
        else:
            keys = (self.movie_ids[indices], -score[indices])
        return indices[np.lexsort(keys)[:k]]

    def _result(self, idx, score, score_type, source):
        movie = self.movies.iloc[idx]
        return Recommendation(
            movie_id=int(self.movie_ids[idx]),
            title=str(movie.title),
            year=None if pd.isna(movie.release_year) else int(movie.release_year),
            genres=tuple(g for g, flag in zip(self.genres, self.genre_flags[idx]) if flag),
            score=float(score),
            score_type=score_type,
            source=source,
            training_rating_count=int(self.counts[idx]),
        )

    def recommend(self, user_id=None, model="als", k=10, genres=(), min_year=None, max_year=None, *, any_genres=(), exclude_genres=()):
        """Return up to k unseen movies from the chosen recommender.

        Unknown users receive the original model's non-personalized fallback.
        Filters apply to both the main ranking and every fallback.
        """
        self._check_k(k)
        if model not in self.MODELS:
            raise ValueError(f"Unknown model: {model}. Choose from {self.MODELS}.")
        mask = self._filter(genres, min_year, max_year, any_genres=any_genres, exclude_genres=exclude_genres)
        user = self.user_index.get(user_id)
        if user is not None:
            mask &= ~self.seen[user]
        measured = mask & (self.counts > 0)

        if model == "popularity":
            indices = self._rank(measured, self.counts, k)
            return [self._result(i, self.counts[i], "rating_count", "popularity") for i in indices]
        if model == "weighted" or (model in ("user_knn", "item_knn", "als") and (user is None or not self.seen[user].any())):
            indices = self._rank(measured, self.weighted, k)
            source = "weighted_rating" if model == "weighted" else "weighted_fallback"
            return [self._result(i, self.weighted[i], "weighted_rating", source) for i in indices]
        if model == "content":
            similarity = np.zeros(len(self.movie_ids)) if user is None else np.clip(
                self.genre_vectors @ self.user_profiles[user], 0, 1
            )
            indices = self._rank(mask & (similarity > 0), similarity, k, tie_count=True)
            results = [self._result(i, similarity[i], "cosine_similarity", "genre_profile") for i in indices]
            if len(results) < k:
                measured[indices] = False
                fallback = self._rank(measured, self.counts, k - len(results))
                results.extend(self._result(i, self.counts[i], "rating_count", "popularity_fallback") for i in fallback)
            return results

        score = self.predictions[model][user]
        indices = self._rank(mask, score, k, tie_count=True)
        score_type = "raw_als_ranking_score" if model == "als" else "predicted_rating"
        return [
            self._result(i, score[i], score_type, model if self.support[model][user, i] else "fallback")
            for i in indices
        ]

    def search(self, query, k=10):
        """Case-insensitive literal title search, sorted by training popularity."""
        self._check_k(k)
        if not query.strip():
            raise ValueError("Enter a non-empty movie title.")
        mask = self.movies.title.str.contains(query.strip(), case=False, regex=False).to_numpy()
        return [self._result(i, self.counts[i], "rating_count", "title_search")
                for i in self._rank(mask, self.counts, k)]

    def similar(self, movie_id, k=10, genres=()):
        """Content-based movie-to-movie similarity, excluding the seed."""
        self._check_k(k)
        if movie_id not in self.movie_index:
            raise ValueError(f"Unknown movie ID: {movie_id}")
        seed = self.movie_index[movie_id]
        mask = self._filter(genres)
        mask[seed] = False
        similarity = np.clip(self.genre_vectors @ self.genre_vectors[seed], 0, 1)
        return [self._result(i, similarity[i], "cosine_similarity", "similar_movie")
                for i in self._rank(mask & (similarity > 0), similarity, k, tie_count=True)]
