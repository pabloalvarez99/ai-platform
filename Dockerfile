FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN addgroup --system gateway && adduser --system --ingroup gateway gateway

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install .

USER gateway
EXPOSE 8080

CMD ["python", "-m", "uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8080"]
