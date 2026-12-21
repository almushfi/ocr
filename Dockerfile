FROM python:3.12-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
WORKDIR /build
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY sera_ocr ./sera_ocr
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN groupadd --system --gid 10001 sera && useradd --system --uid 10001 --gid sera --home /app sera
WORKDIR /app
COPY --from=builder --chown=sera:sera /build/.venv .venv
COPY --chown=sera:sera sera_ocr sera_ocr
COPY --chown=sera:sera alembic alembic
COPY --chown=sera:sera alembic.ini pyproject.toml ./
RUN mkdir -p /data/storage /data/models && chown -R sera:sera /data
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=3)"
CMD ["sera-ocr-api"]
