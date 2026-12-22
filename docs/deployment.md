# Phase 11 — Deployment readiness

Vistora can be started as a local/private educational service, or placed on a
hosting platform after reviewing the dataset terms. This phase supplies a
single-process startup command, an optional password gate, a Render Blueprint
and a Dockerfile. It does not create a hosted service or buy anything.

## 1. Repair the previous Git commit

The hidden workflow and updated ignore rules are included here. Copy both
`.gitignore` and `.github/workflows/ci.yml` into the project root. If you
previously committed the generated `artifacts/` directory:

```bash
git rm -r --cached artifacts/
```

This removes generated reports from the Git index but leaves them on disk.
It does not rewrite history. The old EDA JSON in that commit contains public
aggregate statistics, not credentials; no destructive history rewrite is needed.

## 2. Test the production-style start command locally

After building artifacts with `python scripts/bootstrap.py`:

```bash
python scripts/serve.py
```

Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/health.
Unlike development mode, this starts one worker without auto-reload.
The server reads HOST and PORT from its environment; it defaults to localhost.

To test the protected demo mode:

```bash
read -rsp "Demo password (16+ characters): " VISTORA_DEMO_PASSWORD; echo
export VISTORA_DEMO_PASSWORD
export VISTORA_REQUIRE_AUTH=1
python scripts/serve.py
```

The browser prompts for username **vistora** and your chosen password.
The health route stays available for infrastructure checks; every other route,
including the docs and static assets, requires authentication. This is a simple
shared-secret gate, not an account system. Use HTTPS outside localhost.
Stop the server with Ctrl+C and unset the variables to return to local demo mode:

```bash
unset VISTORA_DEMO_PASSWORD VISTORA_REQUIRE_AUTH
```

## 3. Optional local Docker or Podman

The code-only image omits local datasets, artifacts and credentials through
both explicit COPY directives and .dockerignore. The first container startup
downloads the official dataset and builds the model artifacts into a local
named volume, so the image is not a redistributed dataset.

```bash
docker build -t vistora-local .
docker run --rm -p 127.0.0.1:8000:8000 -v vistora-data:/app/datasets vistora-local
```

Fedora users with Podman can use the corresponding `podman build` and
`podman run` commands (use `:U` on the named volume if the non-root container
needs ownership). Do not publish images or volumes that include MovieLens data.
Stop the container with Ctrl+C. Rebuild a new local image after changes.

## 4. Optional hosted research demo on Render

The included `render.yaml` configures a **Free** Python web service,
using Python 3.12, the official build script, the /health probe and one worker.
No database, persistent disk, paid plan or TMDB key is required.
The generated password is private in the service environment settings.
Auto-deploy occurs only when repository CI checks pass.

**Before deploying:** review the
[MovieLens 100K usage terms](https://files.grouplens.org/datasets/movielens/ml-100k-README.txt).
Dataset redistribution and commercial use require separate permission.
Do not expose raw train/test files or distribute model bundles. Keep the demo
restricted to authorized noncommercial research/educational reviewers;
seek clarification from GroupLens before a broad public launch or commercial use.

Steps, after CI is green:

1. Sign in at [Render](https://dashboard.render.com/) and choose New → Blueprint.
2. Connect your GitHub account/repository, select Max-Planxk/Vistora, and inspect the generated service.
3. Confirm that the plan is **Free**, no paid resources are attached, and the
   environment includes VISTORA_REQUIRE_AUTH=1 and a generated password.
4. Apply the Blueprint when ready. Render builds the model artifacts on its
   build infrastructure, starts the service, and checks /health.
5. Read the password privately in the service Environment settings, and use
   username vistora at the provider's HTTPS URL. Do not copy it into Git or chat.
6. Test discovery, catalogue, watchlist and model lab.

For a manual Web Service setup, the same settings are:
- Build: `python -m pip install -r requirements-deploy.txt && python scripts/bootstrap.py`
- Start: `python scripts/serve.py`
- Health check: `/health`
- Environment: HOST=0.0.0.0, PYTHON_VERSION=3.12.11, OPENBLAS_NUM_THREADS=2,
  OMP_NUM_THREADS=2, VISTORA_REQUIRE_AUTH=1 and your random VISTORA_DEMO_PASSWORD.

Use a long random password and don't disclose it in public portfolio screenshots.
This gate is only lightweight private-demo protection: there are no accounts,
rate limits, database, or production identity management. Optional TMDB artwork
is disabled by default. Configure that token privately only if needed.

Render's [Free instance limitations](https://render.com/docs/free) include idle
spin-down, startup delays, ephemeral runtime storage and monthly usage quotas.
It is suitable for a small demonstration, not a guaranteed always-on production
deployment. Runtime memory performance needs verifying on the actual hosting
instance. Never upgrade the plan without deciding to pay.

## 5. Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover access protection, wrong and malformed credentials, health probes,
port validation, artifact availability and all previously implemented model/API
functionality. The actual Docker and Render builds require their respective
platforms and should be verified after choosing to deploy.
