# Бэкенд: FastAPI + агент + Qdrant-клиент.
# Контекст сборки — корень репо (см. docker-compose.yml), поэтому пути
# начинаются с backend/ и data/.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/root/.cache/huggingface

WORKDIR /srv

COPY backend/requirements.txt .
# CPU-only torch: на сервере без GPU не тянем CUDA-колёса (~несколько ГБ).
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# приложение и корпус карточек
COPY backend/app ./app
COPY data ./data

EXPOSE 8000
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
