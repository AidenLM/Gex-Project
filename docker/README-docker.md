# GEX – Docker kurulumu (taslak)

## Ne var?
| Servis | Ne yapar | Port |
|---|---|---|
| `ml-service` | Python + FastAPI. 23 metriği alır, "deneyimli mi?" tahmini döner | 8000 |
| `metrics-service` | (yorum satırında) Deniz ve Batuhan'ın metrik kodu hazır olunca | 8001 |
| `backend` | (yorum satırında) hazır olunca açılacak | 8080 |
| `frontend` | (yorum satırında) hazır olunca açılacak | 3000 |

Veritabanı Supabase'de (Akif). Docker'da veritabanı yok; backend Supabase'e `.env`'deki `SUPABASE_URL` / `SUPABASE_KEY` ile bağlanacak.

## Çalıştırma
1. Docker Desktop'ı kurun ve açın.
2. `docker/` klasöründe: `.env.example` dosyasını kopyalayıp adını `.env` yapın (Supabase bilgilerini Akif'ten alın).
3. `docker/` klasöründe: `docker compose up --build`
4. Tarayıcıda http://localhost:8000/docs açın; `/predict` uç noktasını oradan deneyebilirsiniz.
5. Durdurmak için: `docker compose down`.

## Model
Servis, repodaki `ml/output/experience_model.joblib` dosyasını kullanır (`ml/train.py` çıktısı,
`feature/ml-model` dalı). Model yeniden eğitilirse `docker compose up --build` yeterli.
Servis, `ml/train.py`'deki ön işlemeyi (log(x+1), DiP yuvarlama) kendisi uygular; ham metrik gönderin.

## Örnek istek
```
POST /predict
{"metrics": {"NoC": 9, "NoAB": 0, ... 23 metriğin hepsi (liste: GET /health) ...}}
→ {"experienced": true, "probability": 0.87}
```
