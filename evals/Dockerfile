FROM python:3.12-slim

WORKDIR /workspace

RUN pip install --no-cache-dir uv \
    && pip install --no-cache-dir pytest pytest-asyncio pytest-xdist pyyaml httpx deepeval langfuse

COPY backend/pyproject.toml /workspace/backend/pyproject.toml
COPY evals /workspace/evals
COPY evaluation /workspace/evaluation

ENV PYTHONUNBUFFERED=1

CMD ["pytest", "-q", "evals"]
