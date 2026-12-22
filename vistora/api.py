"""HTTP interface for the existing Vistora engine.

Run from the repository root:
    python -m uvicorn vistora.api:app --reload

The lifespan loads frozen artifacts once per server process. All request handlers
only read the engine; no model is retrained when a client asks a question.
"""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
import os

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from .engine import RecommendationEngine
from .preferences import recommend_from_query

Model = Literal["popularity", "weighted", "content", "user_knn", "item_knn", "als"]
UserID = Annotated[int, Field(ge=1)]
Limit = Annotated[int, Field(ge=1, le=100)]
Year = Annotated[int, Field(ge=1800, le=2100)]


class MovieResponse(BaseModel):
    """Stable, machine-readable shape returned by each movie endpoint."""
    model_config = ConfigDict(from_attributes=True)
    movie_id: int
    title: str
    year: int | None
    genres: list[str]
    score: float
    score_type: str
    source: str
    training_rating_count: int


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    user_id: UserID | None = None
    model: Model | None = None
    k: Limit = 10


class PreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    query: str
    model: Model
    k: int
    genres: list[str]
    any_genres: list[str]
    exclude_genres: list[str]
    min_year: int | None
    max_year: int | None
    mood: str | None
    notes: list[str]


class AskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    preferences: PreferencesResponse
    recommendations: list[MovieResponse]


class RatingMetric(BaseModel):
    model: str
    test_ratings: int
    MAE: float
    RMSE: float


class RankingMetric(BaseModel):
    model: str
    k: int
    users: int
    precision: float
    recall: float
    ndcg: float
    hit_rate: float
    catalogue_coverage: float
    mean_train_count: float
    cold_item_share: float


class EvaluationResponse(BaseModel):
    rating_metrics: list[RatingMetric]
    ranking_metrics: list[RankingMetric]


MODEL_INFO = {
    "popularity": {"name": "Popularity", "personalized": False, "score_type": "rating_count"},
    "weighted": {"name": "Weighted rating", "personalized": False, "score_type": "weighted_rating"},
    "content": {"name": "Genre content", "personalized": True, "score_type": "cosine_similarity"},
    "user_knn": {"name": "User-based KNN", "personalized": True, "score_type": "predicted_rating"},
    "item_knn": {"name": "Item-based KNN", "personalized": True, "score_type": "predicted_rating"},
    "als": {"name": "Matrix factorization (ALS)", "personalized": True, "score_type": "raw_als_ranking_score"},
}


def create_app(data_dir: str | Path | None = None) -> FastAPI:
    """App factory so testing and deployment can select the artifact location."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = data_dir if data_dir is not None else os.getenv("VISTORA_DATA_DIR")
        app.state.engine = RecommendationEngine(configured)
        try:
            yield
        finally:
            del app.state.engine

    app = FastAPI(
        title="Vistora Movie Recommendation API",
        version="0.7.0",
        description=(
            "MovieLens 100K recommenders, genre filtering, title search and "
            "rule-based English preferences. Scores differ by algorithm. "
            "This historical dataset does not provide live trends or streaming availability."
        ),
        lifespan=lifespan,
    )

    def engine_for(request: Request) -> RecommendationEngine:
        # Lifespan guarantees this object exists before traffic is accepted.
        return request.app.state.engine

    @app.get("/", tags=["Service"])
    def root():
        return {"service": "Vistora", "docs": "/docs", "health": "/health"}

    @app.get("/health", tags=["Service"])
    def health(request: Request):
        engine = engine_for(request)
        return {"status": "ok", "users": len(engine.user_ids), "movies": len(engine.movie_ids),
                "models": list(engine.MODELS)}

    @app.get("/api/models", tags=["Catalogue"])
    def models():
        return [{"id": model, **info} for model, info in MODEL_INFO.items()]

    @app.get("/api/genres", tags=["Catalogue"])
    def genres(request: Request):
        return list(engine_for(request).genres)

    @app.get("/api/recommend", response_model=list[MovieResponse], tags=["Recommendations"])
    def recommend(
        request: Request,
        user_id: Annotated[int | None, Query(ge=1)] = None,
        model: Model = "als",
        k: Annotated[int, Query(ge=1, le=100)] = 10,
        genres: Annotated[list[str] | None, Query()] = None,
        any_genres: Annotated[list[str] | None, Query()] = None,
        exclude_genres: Annotated[list[str] | None, Query()] = None,
        min_year: Annotated[int | None, Query(ge=1800, le=2100)] = None,
        max_year: Annotated[int | None, Query(ge=1800, le=2100)] = None,
    ):
        try:
            return engine_for(request).recommend(
                user_id=user_id, model=model, k=k, genres=genres or (),
                min_year=min_year, max_year=max_year, any_genres=any_genres or (),
                exclude_genres=exclude_genres or (),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/ask", response_model=AskResponse, tags=["Recommendations"])
    def ask(payload: AskRequest, request: Request):
        try:
            return recommend_from_query(
                engine_for(request), payload.query, user_id=payload.user_id,
                default_k=payload.k, model=payload.model,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/search", response_model=list[MovieResponse], tags=["Catalogue"])
    def search(
        request: Request,
        q: Annotated[str, Query(min_length=1, max_length=200)],
        k: Annotated[int, Query(ge=1, le=100)] = 10,
    ):
        try:
            return engine_for(request).search(q, k)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/similar/{movie_id}", response_model=list[MovieResponse], tags=["Recommendations"])
    def similar(movie_id: int, request: Request, k: Annotated[int, Query(ge=1, le=100)] = 10):
        engine = engine_for(request)
        if movie_id not in engine.movie_index:
            raise HTTPException(status_code=404, detail=f"Unknown movie ID: {movie_id}")
        return engine.similar(movie_id, k)

    @app.get("/api/evaluation", response_model=EvaluationResponse, tags=["Evaluation"])
    def evaluation(request: Request):
        directory = engine_for(request).data_dir / "evaluation"
        try:
            rating = pd.read_csv(directory / "rating_metrics.csv")
            ranking = pd.read_csv(directory / "ranking_metrics.csv")
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Run Notebook 04 to generate evaluation reports.") from exc
        # Only aggregate benchmark results are served, never per-user test records.
        return {"rating_metrics": rating.to_dict("records"),
                "ranking_metrics": ranking.to_dict("records")}

    return app


app = create_app()
