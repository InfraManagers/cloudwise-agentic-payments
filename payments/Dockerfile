FROM python:3.13-slim

ARG APP_UID=1000
ARG APP_GID=1000

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AWS_EC2_METADATA_DISABLED=true

WORKDIR /app

COPY payments/requirements.txt /app/payments/requirements.txt
RUN pip install --no-cache-dir -r payments/requirements.txt

RUN groupadd --gid ${APP_GID} app \
    && useradd --uid ${APP_UID} --gid app --create-home app

COPY --chown=app:app payments ./payments
COPY --chown=app:app seller ./seller
COPY --chown=app:app contracts ./contracts

USER app

CMD ["python", "-m", "payments.check_kms"]
