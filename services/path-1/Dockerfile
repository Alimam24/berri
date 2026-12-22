FROM python:3.11-slim
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 OLLAMA_MODELS=/ollama
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home path1 && mkdir local && chown path1 local
COPY app app
COPY config config
COPY generation generation
COPY data/rag/results data/rag/results
COPY docs/assets.json docs/assets.json
USER path1
EXPOSE 8001
CMD ["python", "-m", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
