FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY mock_services ./mock_services
COPY seed ./seed
COPY contracts ./contracts
COPY docker ./docker
COPY alembic.ini pyproject.toml ./

RUN useradd --create-home --uid 10001 berri && chmod +x docker/entrypoint.sh
USER berri

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"

ENTRYPOINT ["./docker/entrypoint.sh"]
