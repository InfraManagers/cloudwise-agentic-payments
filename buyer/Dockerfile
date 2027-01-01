FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY buyer/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir -r requirements.txt \
    && pip check

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app

COPY --chown=app:app buyer/__init__.py ./buyer/__init__.py
COPY --chown=app:app buyer/adapters ./buyer/adapters
COPY --chown=app:app buyer/agent ./buyer/agent
COPY --chown=app:app buyer/api ./buyer/api
COPY --chown=app:app buyer/core ./buyer/core
COPY --chown=app:app buyer/models ./buyer/models
COPY --chown=app:app buyer/repositories ./buyer/repositories
COPY --chown=app:app buyer/services ./buyer/services
COPY --chown=app:app buyer/tools ./buyer/tools
COPY --chown=app:app buyer/main.py ./buyer/main.py
COPY --chown=app:app contracts ./contracts

USER app

EXPOSE 8001

CMD ["uvicorn", "buyer.main:app", "--host", "0.0.0.0", "--port", "8001"]
