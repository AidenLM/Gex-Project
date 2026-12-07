# Experience model

Random Forest that predicts whether a developer is an experienced software engineer (ESE)
from 23 software metrics. It reproduces the approach of Perez et al. (2022, ENASE) on their
public dataset (Perez et al., 2023, Data in Brief).

## Files

| File | What it is |
|---|---|
| `train.py` | Trains and evaluates the model, then saves it |
| `output/experience_model.joblib` | The trained model (scaler + K-Means SMOTE + Random Forest pipeline) |
| `output/metrics.json` | 4-fold cross-validation scores and the feature list |
| `requirements.txt` | Pinned library versions the model was trained with |

## Results (stratified 4-fold cross-validation)

| Metric | Value |
|---|---|
| F1 (ESE class) | 0.772 |
| Precision | 0.873 |
| Recall | 0.693 |
| Balanced accuracy | 0.838 |

Perez et al. report F1 between 0.76 and 0.79 depending on the setting. Our value is slightly
lower because scaling and oversampling are fitted on the training folds only.

## Data and labels

- 703 developers from 17 open-source Java/Spring projects; 98 are labelled experienced
  (`ESE` and `SA` in the `job` column), the other 605 are not.
- 23 features after dropping identity columns, `followers`, the structure (`SM`) metrics and the
  `SumAddDel*` totals, as in the original notebooks. `log(x + 1)` is applied to size-like columns.

## Train

```bash
pip install -r ml/requirements.txt
python3 ml/train.py                                   # uses feature_extraction/data/dataset_dev_anonymized.csv
python3 ml/train.py path/to/dataset_dev_anonymized.csv
```

## Use

```python
import joblib
bundle = joblib.load("ml/output/experience_model.joblib")
model, features = bundle["model"], bundle["features"]

# X: a DataFrame with the 23 columns in `features`, log-transformed like in train.py
experienced = model.predict(X) == bundle["positive_label"]      # Boolean per developer
confidence = model.predict_proba(X)[:, list(model.classes_).index("ESE")]
```

Only load model files produced by this script: joblib files can run code when loaded.
