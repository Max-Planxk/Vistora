# Phase 05: Vistora recommendation engine

Notebooks are for experiments; an importable Python package is for inference.
This phase adds a reusable engine and a command-line interface (CLI).
It does not retrain the models, read the test split, or require a web server.

## File structure

- `vistora/engine.py`: loads saved artifacts, aligns IDs, filters, ranks and returns structured recommendations.
- `vistora/__init__.py`: exports the public classes.
- `vistora/__main__.py`: parses commands and formats results.
- `tests/test_engine.py`: integration checks against real saved artifacts.
- `requirements.txt`: packages required by the notebooks and engine.

## Run from the repository root

Activate your existing virtual environment. If the dependencies are missing, install them with
`python -m pip install -r requirements.txt`. Run all cells of Notebooks 02 and 03 first if
their ignored artifacts are absent. Notebook 04 is evaluation only and isn't needed for serving.

```bash
python -m vistora --help
python -m vistora genres
python -m vistora recommend --user 1 --model als --k 10
python -m vistora recommend --user 1 --model popularity --k 5
python -m vistora recommend --user 1 --model content --genre sci_fi --min-year 1980 --k 5
python -m vistora recommend --model weighted --k 5
python -m vistora search "Star Wars"
python -m vistora similar 50 --k 5
python -m vistora --json recommend --user 1 --model item_knn --k 3
python -m unittest discover -s tests -v
```

The file IDs are original MovieLens IDs, not row offsets. Every known user has their training-rated
movies excluded. An unknown or omitted user receives a non-personalized fallback for personalized models.
Filters require all specified genres and never reintroduce excluded films. A restrictive filter may return
fewer than k movies. ALS uses the raw ranking score (which can be outside 1–5); content uses cosine
similarity; popularity uses rating count. These scores are not comparable across models.

## Use the engine from another Python program

```python
from vistora import RecommendationEngine

engine = RecommendationEngine()
for movie in engine.recommend(user_id=1, model="als", k=5, genres=["action"]):
    print(movie.title, movie.score, movie.source)
```

## Data flow

MovieLens raw data → Notebook 02 preprocessing → Notebook 03 trained artifacts →
RecommendationEngine → CLI / future API / future UI.

Notebook 04's held-out evaluation is a separate branch, not an inference input.
The trained artifacts stay inside ignored datasets/processed. Do not add them to Git.

The catalogue is MovieLens 100K (mostly older movies). It has genre and release-year metadata,
not runtimes, watch availability or a reliable mood label. Natural-language preference interpretation,
new-user preference collection and a web API/UI are future phases; this engine is their shared foundation.
