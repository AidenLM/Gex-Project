"""GEX ML servisi: feature/ml-model dalındaki experience_model.joblib'i yükler,
23 ham metriği alır, train.py'deki ön işlemeyi uygular ve tahmin döner."""
import os

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

MODEL_PATH = os.getenv("MODEL_PATH", "/app/models/experience_model.joblib")
# Başvuranın commit sayısı bunun altındaysa tahmin yine yapılır ama uyarı döner (SRS 5a).
MIN_COMMITS = int(os.getenv("MIN_COMMITS", "3"))

bundle = joblib.load(MODEL_PATH)  # Sadece ekibin train.py ile ürettiği dosyayı yükleyin
model = bundle["model"]
FEATURES: list[str] = bundle["features"]
POSITIVE: str = bundle["positive_label"]
LOG_COLUMNS = [c for c in bundle["log_columns"] if c in FEATURES]
POS_INDEX = list(model.classes_).index(POSITIVE)

app = FastAPI(title="GEX ML Service")


class Metrics(BaseModel):
    metrics: dict[str, float]


def prepare(raw: dict[str, float]) -> pd.DataFrame:
    """train.py'deki prepare_features ile aynı: log(x+1), sonra DiP yuvarla ve 0 ise 1 yap."""
    X = pd.DataFrame([[raw[f] for f in FEATURES]], columns=FEATURES)
    for c in LOG_COLUMNS:
        X[c] = np.log(X[c] + 1)
    X["DiP"] = X["DiP"].round().replace(0, 1)
    return X


@app.get("/health")
def health():
    return {"status": "ok", "model": os.path.basename(MODEL_PATH), "features": FEATURES}


@app.post("/predict")
def predict(body: Metrics):
    missing = [f for f in FEATURES if f not in body.metrics]
    if missing:
        raise HTTPException(422, f"Eksik metrikler: {missing}")
    p = float(model.predict_proba(prepare(body.metrics))[0][POS_INDEX])
    low_data = body.metrics["NoC"] < MIN_COMMITS
    return {"experienced": p >= 0.5, "probability": round(p, 4), "low_data_warning": low_data}
