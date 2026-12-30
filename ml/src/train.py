"""Train the classifier and choose its decision threshold."""
import os
import tarfile
import tempfile

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_recall_curve

FEATURES = [
    "service_tier", "batch_window", "change_window", "error_rate", "p95_latency_ms",
    "cpu_pct", "gc_pause_ms", "thread_pool_pct", "queue_depth", "log_anomaly_score",
    "txn_volume_ratio",
]
TARGET_RECALL = 0.90  # aimed for on validation data, above the 0.85 gate, to leave a margin


def train_model(train, validation, label_noise=0.0, seed=42):
    y = train["actionable"].to_numpy().copy()
    if label_noise > 0:
        # Only for the failure test: shuffle part of the labels to make a bad model.
        rng = np.random.default_rng(seed)
        idx = np.where(rng.random(len(y)) < label_noise)[0]
        y[idx] = y[rng.permutation(idx)]

    model = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=5, class_weight="balanced", random_state=seed)
    model.fit(train[FEATURES], y)

    # Highest threshold that still reaches the target recall on validation data.
    prob = model.predict_proba(validation[FEATURES])[:, 1]
    _, recall, thresholds = precision_recall_curve(validation["actionable"], prob)
    ok = recall[:-1] >= TARGET_RECALL
    threshold = float(thresholds[ok].max())
    return {"model": model, "threshold": threshold, "features": FEATURES}


def save_model(bundle, archive):
    """Write model.tar.gz. The inference code goes inside, so code and model share one version."""
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as folder:
        joblib.dump(bundle, f"{folder}/model.joblib")
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(f"{folder}/model.joblib", "model.joblib")
            tar.add(f"{here}/inference.py", "code/inference.py")
