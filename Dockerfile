# syntax=docker/dockerfile:1
# One file, two images:  docker build --target api .   |   docker build --target dashboard .

FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

FROM builder AS api-deps
RUN pip install ".[api]"

FROM builder AS dashboard-deps
RUN pip install ".[dashboard]"

FROM python:3.12-slim AS runtime
# LightGBM links against OpenMP, which the slim image leaves out.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
# The package lives in site-packages, so it cannot find data/ and models/ relative to itself.
ENV NBAWIN_ROOT=/app PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY models ./models
COPY data ./data
USER app

FROM runtime AS dashboard
COPY --from=dashboard-deps /opt/venv /opt/venv
COPY reports ./reports
COPY dashboard ./dashboard
COPY .streamlit ./.streamlit
ENV PORT=8501
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ['PORT']}/_stcore/health\", timeout=4)"]
CMD ["sh", "-c", "exec streamlit run dashboard/app.py --server.address=0.0.0.0 --server.port=$PORT --server.headless=true --browser.gatherUsageStats=false"]

# Last, so that a build without --target (as on Render) produces the API.
FROM runtime AS api
COPY --from=api-deps /opt/venv /opt/venv
ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ['PORT']}/health\", timeout=4)"]
CMD ["sh", "-c", "exec uvicorn nbawin.api.main:app --host 0.0.0.0 --port $PORT"]
