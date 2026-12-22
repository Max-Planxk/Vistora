# Phase 07 — FastAPI service

The engine is now exposed over HTTP, ready for a frontend. FastAPI is the web
framework, Uvicorn is the ASGI server, and Pydantic validates incoming requests
and describes response shapes. The service loads the trained artifacts once at
startup and does not train on requests.

## Start locally

From the project root, activate your virtual environment and install dependencies:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn vistora.api:app --reload
```

Open **http://127.0.0.1:8000/docs** for interactive Swagger UI. Keep the terminal
running while testing. Stop the server with Ctrl+C. The default bind is localhost;
this demonstration has no authentication and is not intended for public deployment.

## HTTP endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | Confirm model artifacts loaded |
| GET | /api/models | Available models and score metadata |
| GET | /api/genres | Available genre names |
| GET | /api/recommend | Structured recommendations |
| POST | /api/ask | English preference interpreter and recommendations |
| GET | /api/search | Literal movie title search |
| GET | /api/similar/{movie_id} | Genre-similar movies |
| GET | /api/evaluation | Optional aggregate Notebook 04 benchmark |

```bash
curl 'http://127.0.0.1:8000/health'
curl 'http://127.0.0.1:8000/api/recommend?user_id=1&model=als&k=5'
curl 'http://127.0.0.1:8000/api/search?q=Star%20Wars'
curl 'http://127.0.0.1:8000/api/similar/50?k=5'
curl -X POST 'http://127.0.0.1:8000/api/ask' \
  -H 'Content-Type: application/json' \
  -d '{"query":"Top 5 sci-fi comedy movies from the 90s","user_id":1}'
```

The ask endpoint returns JSON with two keys: **preferences** and **recommendations**.
The frontend can show the interpreted constraints and each movie's genres, year,
score type, source and training rating count. Raw ALS ranking scores are not stars.

Structured recommendations accept repeated query parameters, for example
`?any_genres=action&any_genres=comedy&exclude_genres=horror&k=5`.
Unknown users receive fallback results; restrictive filters can yield an empty
list (HTTP 200). Invalid types/counts return HTTP 422, invalid semantic constraints
return HTTP 400, and unknown similar-movie IDs return HTTP 404.

## Architecture

```text
Frontend or curl → FastAPI route → Pydantic validation → RecommendationEngine
                                               ↘ Preferences parser (ask only)
            ← JSON response ← ranking + filter ← trained model artifacts
```

The server has no API key, database, or external service. Data remains in
`datasets/processed`; Notebook 04's optional aggregate evaluation report is
separate from inference. Use `VISTORA_DATA_DIR` to point at an alternate processed
data directory. The next phase adds a same-origin web UI.

## Tests

```bash
python -m unittest discover -s tests -v
```

These integration tests require completed Notebook 02 and 03 artifacts. Notebook
04 is only required for the optional evaluation route. Tests exercise HTTP status
codes, schema, filters, fallbacks, and parity with the underlying engine.
