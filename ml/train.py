"""Train the GEX experience model on the Perez et al. (2023) dataset.

Follows the preprocessing of the MEDOS notebooks (log transform, 23 metrics,
Min-Max scaling to [-1, 1], K-Means SMOTE on training folds only,
stratified 4-fold CV, Random Forest) and saves the final model as a joblib file.

Usage: python3 ml/train.py [path/to/dataset_dev_anonymized.csv]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import threadpoolctl

# threadpoolctl 2.x (shipped with older Anaconda) crashes on some macOS BLAS
# libraries it cannot read. Version 3+ fixed it; on 2.x we skip those libraries.
if threadpoolctl.__version__.startswith("2."):
    _original_make_module = threadpoolctl._ThreadpoolInfo._make_module_from_path

    def _skip_unreadable_library(self, filepath):
        try:
            _original_make_module(self, filepath)
        except AttributeError:
            pass

    threadpoolctl._ThreadpoolInfo._make_module_from_path = _skip_unreadable_library

import joblib
import numpy as np
import pandas as pd
from imblearn.over_sampling import KMeansSMOTE
from imblearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import MinMaxScaler

ROOT = Path(__file__).resolve().parent.parent
# Dataset of Perez et al. (2023). Pass another path as the first argument if it lives elsewhere.
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "feature_extraction" / "data" / "dataset_dev_anonymized.csv"
OUT = Path(__file__).resolve().parent / "output"

POSITIVE = "ESE"
NEGATIVE = "NON_ESE"
META_COLUMNS = ["name", "followers", "commit_count_a", "source", "job", "name_without_spaces", "project", "index"]
STRUCTURE_COLUMNS = ["AddSM", "DelSM", "ChurnSM", "SumAddDelSM"]
LOG_COLUMNS = ["SumAddDelLOC", "DiP", "NoC", "SumAddDelF", "SumAddDelSAM", "AddLOC", "DelLOC", "AddSAM", "DelSAM"]
SEED = 9090


def load_labels(df: pd.DataFrame) -> pd.Series:
    """ESE and SA (software architect) count as experienced, everything else does not."""
    return df["job"].map(lambda j: POSITIVE if j in ("ESE", "SA") else NEGATIVE)


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return the 23 metrics with the same transforms as the MEDOS notebooks."""
    logged = df.assign(**{c: np.log(df[c] + 1) for c in LOG_COLUMNS})
    dropped = logged.drop(columns=META_COLUMNS + STRUCTURE_COLUMNS)
    features = dropped.drop(columns=[c for c in dropped.columns if c.startswith("SumAddDel")])
    dip = features["DiP"].round().replace(0, 1)
    return features.assign(DiP=dip)


def make_model(n_estimators: int, max_depth: int | None) -> Pipeline:
    return Pipeline([
        ("scale", MinMaxScaler(feature_range=(-1, 1))),
        ("smote", KMeansSMOTE(sampling_strategy="minority", random_state=SEED, cluster_balance_threshold=0.1)),
        ("rf", RandomForestClassifier(criterion="gini", n_estimators=n_estimators, max_depth=max_depth,
                                      max_features="log2", random_state=0)),
    ])


def cross_validate(model_factory, X: pd.DataFrame, y: pd.Series) -> dict:
    folds = StratifiedKFold(n_splits=4, shuffle=False)
    scores = {"f1": [], "recall": [], "precision": [], "balanced_accuracy": []}
    for train_idx, test_idx in folds.split(X, y):
        model = model_factory()
        model.fit(X.iloc[train_idx], y.iloc[train_idx])
        pred = model.predict(X.iloc[test_idx])
        truth = y.iloc[test_idx]
        scores["f1"].append(f1_score(truth, pred, pos_label=POSITIVE))
        scores["recall"].append(recall_score(truth, pred, pos_label=POSITIVE))
        scores["precision"].append(precision_score(truth, pred, pos_label=POSITIVE, zero_division=0))
        scores["balanced_accuracy"].append(balanced_accuracy_score(truth, pred))
    return {k: {"mean": round(float(np.mean(v)), 4), "std": round(float(np.std(v)), 4)} for k, v in scores.items()}


def main() -> int:
    if not DATA.exists():
        print(f"Dataset not found: {DATA}", file=sys.stderr)
        return 1
    raw = pd.read_csv(DATA)
    df = raw.drop(columns=[c for c in raw.columns if c.startswith("Unnamed")])  # CSV row number, not a metric
    y = load_labels(df)
    X = prepare_features(df)
    print(f"Developers: {len(X)}  ESE: {(y == POSITIVE).sum()}  Non-ESE: {(y == NEGATIVE).sum()}  Features: {X.shape[1]}")

    configs = {
        "notebook (75 trees, no depth limit)": (75, None),
        "paper best (300 trees, depth 2)": (300, 2),
    }
    results = {}
    for name, (n, depth) in configs.items():
        results[name] = cross_validate(lambda: make_model(n, depth), X, y)
        r = results[name]
        print(f"{name}: F1 {r['f1']['mean']} ± {r['f1']['std']}, recall {r['recall']['mean']}, "
              f"precision {r['precision']['mean']}, bal. acc {r['balanced_accuracy']['mean']}")

    best_name = max(results, key=lambda k: results[k]["f1"]["mean"])
    n, depth = configs[best_name]
    final = make_model(n, depth).fit(X, y)

    OUT.mkdir(exist_ok=True)
    joblib.dump({"model": final, "features": list(X.columns), "positive_label": POSITIVE,
                 "log_columns": LOG_COLUMNS}, OUT / "experience_model.joblib")
    (OUT / "metrics.json").write_text(json.dumps({"chosen": best_name, "cv_4fold": results,
                                                   "features": list(X.columns)}, indent=2))
    print(f"Saved model ({best_name}) to {OUT / 'experience_model.joblib'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
