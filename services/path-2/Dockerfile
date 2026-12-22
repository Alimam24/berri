FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --index-url https://download.pytorch.org/whl/cu130 torch==2.14.1+cu130 torchvision==0.29.1+cu130
RUN python -m pip install -r requirements.txt && python -m pip check && python -c "import torch; assert torch.version.cuda == '13.0'"
COPY app.py drawings.py model.py schemas.py store.py validate_model.py ./
COPY tests ./tests
COPY training ./training
COPY contracts ./contracts
COPY scenes ./scenes
RUN useradd --create-home --uid 10001 berri && mkdir /data && chown berri:berri /data
USER berri
ENV BERRI_PATH2_DB=/data/path2.sqlite3 HF_HOME=/data/huggingface PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
EXPOSE 8002
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8002", "--workers", "1", "--no-access-log"]
