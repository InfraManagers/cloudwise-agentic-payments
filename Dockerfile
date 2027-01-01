FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
COPY payments/requirements.txt ./payments/requirements.txt
COPY seller/requirements-integration.txt ./seller/requirements-integration.txt

RUN pip install --no-cache-dir -r seller/requirements-integration.txt \
    && pip check

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app

COPY --chown=app:app seller ./seller
COPY --chown=app:app payments ./payments
COPY --chown=app:app contracts ./contracts

COPY --chown=app:app buyer/__init__.py ./buyer/__init__.py
COPY --chown=app:app buyer/adapters ./buyer/adapters
COPY --chown=app:app buyer/api ./buyer/api
COPY --chown=app:app buyer/core ./buyer/core
COPY --chown=app:app buyer/models ./buyer/models
COPY --chown=app:app buyer/repositories ./buyer/repositories
COPY --chown=app:app buyer/services ./buyer/services

USER app

EXPOSE 8000

CMD ["uvicorn", "seller.app:app", "--host", "0.0.0.0", "--port", "8000"]
