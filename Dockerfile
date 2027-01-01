FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
COPY payments/requirements.txt ./payments/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app

COPY --chown=app:app seller ./seller
COPY --chown=app:app payments ./payments
COPY --chown=app:app contracts ./contracts

USER app

EXPOSE 8000

CMD ["uvicorn", "seller.app:app", "--host", "0.0.0.0", "--port", "8000"]
