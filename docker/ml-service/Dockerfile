# Build context: repo kökü (docker-compose.yml bunu ayarlar)
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# 1) Önce bağımlılıklar (değişmedikçe önbellekten gelir, build hızlanır)
COPY docker/ml-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Servis kodu ve ekibin eğittiği model (ml/train.py çıktısı)
COPY docker/ml-service/app/ ./app/
COPY ml/output/experience_model.joblib ./models/

WORKDIR /app/app
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
