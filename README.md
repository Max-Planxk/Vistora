<div align="center">

# VISTORA

**Cinema, reimagined through machine learning.**

A complete, explainable movie recommendation system with six ranking algorithms,
natural-language preference parsing, a FastAPI service, and an immersive Three.js web experience.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Three.js](https://img.shields.io/badge/Three.js-WebGL-111111?logo=threedotjs&logoColor=white)](https://threejs.org/)
[![MovieLens](https://img.shields.io/badge/Dataset-MovieLens%20100K-805AD5)](https://grouplens.org/datasets/movielens/100k/)
[![CI](https://github.com/Max-Planxk/Vistora/actions/workflows/ci.yml/badge.svg)](https://github.com/Max-Planxk/Vistora/actions/workflows/ci.yml)

[Quick start](#quick-start) · [How it works](#architecture) · [Models](#recommendation-models) · [Evaluation](#held-out-evaluation) · [API](#api)

</div>

## Overview

Vistora explores a practical question: **which recommendation algorithm works best for which objective?**

The project begins with exploratory data analysis, a leakage-safe training/test split, and
model comparisons on the historical MovieLens 100K dataset. The trained recommenders are then
served through an importable Python engine, a command-line application, a FastAPI backend,
and a responsive multi-page browser interface.

Rather than treating a predicted rating as the only measure of quality, Vistora compares
rating errors, top-N relevance, catalogue coverage, cold-start behavior and popularity bias.

### Features

- Six recommendation methods: popularity, Bayesian weighted rating, genre content,
  user-based KNN, item-based KNN, and biased ALS matrix factorization.
- Natural-language requests with genre, year, mood and exclusion constraints using
  deterministic rule-based NLP (no external language model or API key required).
- Recommendations exclude movies already rated in training, with a non-personalized
  fallback for unknown user IDs.
- Title search, related movie lookup, model switching, and a browser-local watchlist.
- Responsive Home, Discover, Catalogue, Model Lab, Watchlist and Credits pages.
- Interactive Three.js cinema reel, eight credited classic movie posters, optional
  TMDB artwork integration, and WebGL/reduced-motion fallbacks.
- Reproducible model generation and integration tests run by GitHub Actions.

## Quick start

**Linux/macOS, Python 3.12+ recommended.** The CI workflow uses Python 3.12; newer
versions require compatible dependency wheels.

```bash
git clone https://github.com/Max-Planxk/Vistora.git
cd Vistora
bash scripts/setup.sh
```

The setup command creates or reuses `.venv`, installs dependencies, downloads the
official MovieLens 100K ZIP if the raw files are missing, checks the publisher's
checksum, and executes Notebooks 02, 03 and 04 in separate Python processes.
Your committed notebooks are not modified.

Start the web application:

```bash
source .venv/bin/activate
python -m uvicorn vistora.api:app --reload
```

Open **http://127.0.0.1:8000/**. Interactive API documentation is at
**http://127.0.0.1:8000/docs**.

### Manual or offline setup

If you already have a working Python environment:

```bash
python -m pip install -r requirements.txt
python scripts/bootstrap.py
```

If automatic download is unavailable, download the original
[MovieLens 100K ZIP](https://files.grouplens.org/datasets/movielens/ml-100k.zip)
and use `python scripts/bootstrap.py --archive /path/to/ml-100k.zip`.

To include exploratory figures or skip held-out evaluation:

```bash
python scripts/bootstrap.py --with-eda
python scripts/bootstrap.py --skip-evaluation
```

The second option builds serving artifacts but does not refresh the benchmark
reports. Run without that option before comparing models. Generated output and
logs remain in ignored `datasets/processed/` and `artifacts/` directories.

### Try the CLI

```bash
python -m vistora recommend --user 1 --model als --k 5
python -m vistora ask "Top 5 sci-fi comedy movies from the 90s" --user 1
python -m vistora ask "Action or comedy, no horror"
python -m vistora search "Star Wars"
python -m vistora similar 50 --k 5
```

The supplied user IDs refer to historical dataset profiles, not login accounts.
Omit the user ID for an anonymous recommendation. The scores displayed by different
models have different meanings; an unclipped ALS ranking score is not a star rating.

## Architecture

```text
                    MovieLens 100K raw data
                               │
                      01 · Data exploration
                               │
                      02 · Preprocessing
                   train / test split + mappings
                               │
                      03 · Train recommenders
             popularity · content · KNNs · biased ALS
                               │
               ┌───────────────┴────────────────┐
               │                                │
       04 · Held-out evaluation         Saved model artifacts
       aggregate metric reports                 │
               │                        RecommendationEngine
               │                                │
               │                       Preference interpreter
               │                                │
               │                       ┌────────┴─────────┐
               │                       │                  │
               │                      CLI                 │
               └─────────────────── FastAPI service ◄────┘
                                       │
                               Responsive web UI
                              Three.js + watchlist
```

The CLI imports the engine directly; the browser accesses it through HTTP.
The test split is used only for evaluation, never for fitting a model.

## Recommendation models

| Method | Core technique | Rating predictor? |
| --- | --- | --- |
| Popularity | Rank by training interaction count | No |
| Weighted rating | Shrink observed movie means toward the global training mean | Yes |
| Content-based | Cosine similarity between genre vectors and user preferences | No |
| User-KNN | Positive similarity between user-centered rating vectors | Yes |
| Item-KNN | Similarity between movie rating vectors | Yes |
| Biased ALS | Regularized latent factors plus global, user and movie biases | Yes |

Models are implemented using Python, NumPy, pandas and SciPy. The ALS model uses
alternating regularized least-squares updates over observed training ratings.
The engine reuses frozen artifacts instead of retraining for each request.

## Held-out evaluation

The official `u1.base/u1.test` split is used. After removing the placeholder
movie record, the cleaned catalogue has **1,681 movies, 943 users, 79,997 training
ratings and 19,994 test ratings**.

### Rating prediction

Lower values are better.

| Model | MAE | RMSE |
| --- | ---: | ---: |
| Global mean baseline | 0.9681 | 1.1538 |
| Weighted rating | 0.8442 | 1.0506 |
| User-KNN | 0.7831 | 0.9879 |
| Item-KNN | 0.7811 | 0.9865 |
| **Biased ALS** | **0.7584** | **0.9780** |

### Top-10 recommendation ranking

The candidates are the full unseen catalogue. Test ratings of 4 or 5 are
relevant; metrics are macro-averaged across 456 users with relevant held-out
ratings. Higher relevance and coverage are generally better.

| Model | Precision@10 | Recall@10 | NDCG@10 | Hit rate | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Popularity** | **0.2136** | **0.1180** | **0.2451** | **0.7829** | 0.0303 |
| Weighted rating | 0.1511 | 0.0591 | 0.1471 | 0.5746 | 0.0232 |
| Content | 0.0656 | 0.0293 | 0.0778 | 0.3838 | **0.2516** |
| User-KNN | 0.1781 | 0.0783 | 0.1984 | 0.6469 | 0.0523 |
| Item-KNN | 0.1621 | 0.0575 | 0.1719 | 0.5724 | 0.1154 |
| ALS | 0.1550 | 0.0613 | 0.1656 | 0.5855 | 0.2040 |

**Key finding:** ALS predicts ratings most accurately in this benchmark, while
simple popularity has the highest NDCG@10. Content covers more of the catalogue.
The best algorithm depends on the objective, which is why the interface exposes
model comparisons rather than claiming a universal winner.

Results are rounded from Notebook 04; floating-point differences across numerical
library versions may slightly change rankings or errors. This is an offline
benchmark, not measured viewing behavior or current popularity.

## API

| HTTP method | Endpoint | Description |
| --- | --- | --- |
| GET | `/health` | Confirm artifact loading and model availability |
| GET | `/api/models` | List the six models and score types |
| GET | `/api/genres` | Catalogue genres |
| GET | `/api/recommend` | Structured recommendations and filters |
| POST | `/api/ask` | English preferences and recommendations |
| GET | `/api/search` | Movie title search |
| GET | `/api/similar/{movie_id}` | Similar movies by genre |
| GET | `/api/evaluation` | Aggregate benchmark reports |
| GET | `/api/artwork` | Local credited poster index |
| GET | `/api/artwork/{movie_id}` | Optional exact-title/year poster lookup |

```bash
curl -X POST http://127.0.0.1:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"query":"Top 5 sci-fi comedy movies from the 90s","user_id":1}'
```

This example sends JSON in an HTTP request; it does not create or commit any
secret file.

## Repository structure

```text
Vistora/
├── .github/workflows/ci.yml
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_data_preprocessing.ipynb
│   ├── 03_recommendation_models.ipynb
│   └── 04_model_evaluation.ipynb
├── scripts/
│   ├── setup.sh
│   ├── bootstrap.py
│   └── run_notebook.py
├── vistora/
│   ├── engine.py
│   ├── preferences.py
│   ├── api.py
│   ├── artwork.py
│   └── web/
├── tests/
├── docs/
├── requirements.txt
└── README.md
```

`datasets/` and `artifacts/` are generated locally and deliberately excluded
from version control.

## Testing and CI

```bash
python -m unittest discover -s tests -v
```

The test suite covers model output and fallback behavior, preference parsing,
HTTP routes, poster validation, static assets, and reproducible setup safety.

On pushes and pull requests to `main`, [GitHub Actions](https://github.com/Max-Planxk/Vistora/actions)
installs dependencies on a clean runner, downloads the official dataset,
rebuilds all models and evaluations, runs the tests, and checks that the build
does not modify tracked files or leave unignored generated data. It does not
upload the dataset, model artifacts or credentials.

## Artwork, data and credits

Local artwork is included with source and license details in the Credits page;
additional movie posters can be requested using an optional
[TMDB API Read Access Token](https://developer.themoviedb.org/docs/authentication-application).
Set it privately in the shell as `TMDB_READ_TOKEN` using the instructions in
[docs/web.md](docs/web.md). Never put the real token into code, commit history or
browser JavaScript. The core recommender works entirely without it.

MovieLens 100K comes from [GroupLens Research](https://grouplens.org/datasets/movielens/100k/),
University of Minnesota. The [dataset usage terms](https://files.grouplens.org/datasets/movielens/ml-100k-README.txt)
require acknowledgement and separate permission for redistribution or commercial use.
The dataset is not bundled in this repository. Citation: F. Maxwell Harper and Joseph A. Konstan,
*The MovieLens Datasets: History and Context*, ACM Transactions on Interactive Intelligent Systems (2015),
[DOI: 10.1145/2827872](https://doi.org/10.1145/2827872).

This product uses the TMDB API but is not endorsed or certified by TMDB.
The Three.js module is included under the MIT license, and the source credits
for local poster assets are available in the application's Credits page.

## Deployment readiness

Start a single local serving process with `python scripts/serve.py`.
The repository includes a code-only Dockerfile and a password-protected free Render
Blueprint for a small private educational demo. Review the dataset terms and
[deployment guide](docs/deployment.md) before creating a hosted service.
No production URL or credentials are committed.

## Limitations and next steps

- MovieLens 100K is historical and does not describe current films, streaming
  availability, runtime, or actual mood and binge suitability.
- The English preference interpreter is rule-based, not an LLM or a trained
  intent classifier.
- Demo user IDs do not implement authentication; the watchlist is stored in the browser.
- The app runs locally by default. Public deployment would require reviewing
  dataset usage terms, access controls, secrets, rate limits, and hosting resources.
- Future work: validation-based hybrid model tuning, new-user onboarding,
  richer metadata and deployment.

**Built by Manas Mishra / [Max-Planxk](https://github.com/Max-Planxk).**
