# Phase 09 — Vistora Cinema Universe

Vistora now uses separate HTTP pages served by the existing FastAPI app:

| Page | Function |
|---|---|
| / | Interactive Three.js cinema reel and classic poster gallery |
| /discover | Natural-language queries, model switching, results |
| /catalogue | Title search, genre browsing and similar movies |
| /lab | Real benchmark results at K=5, 10, 20 |
| /watchlist | Locally stored saved movies |
| /credits | Image and software sources |

## Run

```bash
source .venv/bin/activate
python -m uvicorn vistora.api:app --reload
```

Open http://127.0.0.1:8000/. No Node.js or new Python dependencies are required.
The included Three.js r160.1 ES module is served locally under its MIT license
([official installation documentation](https://threejs.org/manual/pages/installation.html)).
The 3D reel uses WebGL and pointer-controlled camera-group movement. The CSS
fallback remains usable if WebGL fails, and reduced-motion preferences disable
the animation. The watchlist uses localStorage, not a user account/database.

## Movie artwork

Eight actual classic movie posters are bundled locally from Wikimedia Commons:
Casablanca, Citizen Kane, The Maltese Falcon, It's a Wonderful Life, His Girl
Friday, The 39 Steps, Night of the Living Dead, and Charade. Each is identified
by original MovieLens ID, with source and license details in
`vistora/web/artwork/manifest.csv` and the Credits page. The images were
resized and encoded as WebP. Unmatched titles show a designed title card, not
a misleading poster from a different film.

For broader movie poster coverage, Vistora supports **optional TMDB lookup**.
Obtain an API Read Access Token via your own account
([official instructions](https://developer.themoviedb.org/docs/authentication-application)).
Then, in the same terminal before starting Uvicorn:

```bash
read -rsp "TMDB API Read Access Token: " TMDB_READ_TOKEN; echo
export TMDB_READ_TOKEN
python -m uvicorn vistora.api:app --reload
```

Never commit the token, put it in frontend Javascript, or paste it into chat.
This makes a title/year lookup only for visible cards lacking local artwork.
It does not send your preference text or user ID. Network failures, unavailable
tokens and ambiguous films fall back to title cards. Image lookups are cached
for the server process; restart it after changing the token. The app does not
save TMDB images or the token in Git. If deployed publicly, follow the provider's
terms and configure the token privately on the server.

This product uses the TMDB API but is not endorsed or certified by TMDB.
See [TMDB API FAQ](https://developer.themoviedb.org/docs/faq) and the Credits page
for attribution. The official logo sourced via Wikimedia Commons is unchanged
and distributed under CC BY-SA 4.0, with the source/license linked in the app.

## What changed

The frontend lives in `vistora/web/`: six HTML documents, shared CSS, shared
JavaScript, Three.js scene module, local artwork and vendor files. `vistora/api.py`
serves each page and adds poster metadata endpoints; `vistora/artwork.py` handles
optional lookup without touching the ML engine. All previously defined FastAPI
recommendation endpoints and CLI flows remain intact.

Run `python -m unittest discover -s tests -v` to verify routes, artwork bytes,
request validation and inference. For visual checks, open each page in a browser,
resize to phone width, try an English prompt, save/remove a movie, search a title,
and change K in the model lab.

Data is historical MovieLens 100K. It includes neither live streaming availability
nor current releases. Vistora remains an educational local app, not yet an
authenticated production service.
