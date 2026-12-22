# Build a local/private educational container. No MovieLens files or tokens
# are included in the image; preparation happens at container runtime.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 \
    HOST=0.0.0.0 PORT=8000
WORKDIR /app
RUN groupadd --gid 10001 vistora && useradd --uid 10001 --gid 10001 --no-create-home vistora
COPY requirements-deploy.txt ./
RUN python -m pip install --no-cache-dir -r requirements-deploy.txt
COPY --chown=10001:10001 vistora/ vistora/
COPY --chown=10001:10001 scripts/ scripts/
COPY --chown=10001:10001 notebooks/ notebooks/
RUN mkdir -p /app/datasets /app/artifacts /tmp/vistora-home && chown -R 10001:10001 /app/datasets /app/artifacts /tmp/vistora-home
ENV HOME=/tmp/vistora-home
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health',timeout=3).close()"
CMD ["python","scripts/serve.py","--prepare-if-missing"]
