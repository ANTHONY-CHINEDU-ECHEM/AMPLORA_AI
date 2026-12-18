# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------- build stage
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --wheel-dir /wheels .

# ---------------------------------------------------------------- runtime stage
FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.title="Amplora" \
      org.opencontainers.image.description="Autonomous, provider-agnostic AI agent for digital marketing" \
      org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    AMPLORA_DATA_DIR=/data AMPLORA_LOG_JSON=true AMPLORA_ENV=production
RUN useradd --create-home --uid 10001 amplora && mkdir -p /data && chown amplora /data
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels
WORKDIR /app
COPY --chown=amplora examples ./examples
USER amplora
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"
CMD ["amplora", "serve", "--host", "0.0.0.0", "--port", "8000"]
