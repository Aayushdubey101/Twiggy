FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY backend/pyproject.toml backend/uv.lock ./backend/
COPY backend/src ./backend/src
COPY worker/src ./worker/src

WORKDIR /app/backend
RUN uv sync --frozen --no-dev

ENV PYTHONPATH=/app/worker/src

CMD ["uv", "run", "--no-dev", "python", "-m", "twiggy_worker.main"]
