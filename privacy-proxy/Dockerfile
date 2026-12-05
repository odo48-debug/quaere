# syntax=docker/dockerfile:1

# ---------------------------------------------------------------- stage 1: build
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# Descargar modelo NER multilingüe de PII (Piiranha-v1 INT8 ONNX) en build-time
# para arranque instantáneo y soporte 100% air-gapped en VPC/on-premise.
ARG PIIRANHA_BASE_URL=https://huggingface.co/onnx-community/piiranha-v1-detect-personal-information-ONNX/resolve/main
RUN mkdir -p /build/models/piiranha \
    && curl -fsSL "${PIIRANHA_BASE_URL}/onnx/model_int8.onnx" -o /build/models/piiranha/model_int8.onnx \
    && curl -fsSL "${PIIRANHA_BASE_URL}/tokenizer.json" -o /build/models/piiranha/tokenizer.json \
    && curl -fsSL "${PIIRANHA_BASE_URL}/config.json" -o /build/models/piiranha/config.json

# ---------------------------------------------------------------- stage 2: runtime
FROM python:3.11-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libgomp1 libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /build/models/piiranha /app/models/piiranha
COPY app ./app

ENV PP_ONNX_MODEL_DIR=/app/models/piiranha

EXPOSE 8000

USER appuser

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD sh -c "curl -fsS http://localhost:${PORT:-8000}/health || exit 1"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}"]