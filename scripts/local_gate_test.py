"""Local failure test: a good model must pass the gate and a bad one must be rejected."""
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f"{ROOT}/ml/src")
from evaluate import check_gate, evaluate  # noqa: E402
from prepare import split  # noqa: E402
from train import train_model  # noqa: E402


def run(label_noise):
    train, validation, test = split(pd.read_csv(f"{ROOT}/data/alerts.csv"))
    metrics = evaluate(train_model(train, validation, label_noise), test)
    with open(f"{ROOT}/config/gate.json") as fh:
        return metrics, check_gate(metrics, json.load(fh))


if __name__ == "__main__":
    results = {}
    for name, noise in [("good model", 0.0), ("bad model (shuffled labels)", 1.0)]:
        metrics, failures = run(noise)
        results[name] = {"metrics": metrics, "failures": failures}
        print(f"\n{name}")
        for key in ["recall", "precision", "pr_auc", "worst_tier_recall"]:
            print(f"  {key:<20}{metrics[key]:.3f}")
        print("  RESULT:", "REJECTED, not registered" if failures else "PASSED, would be registered")
        for f in failures:
            print("   -", f)
    with open(f"{ROOT}/gate_test_report.json", "w") as fh:
        json.dump(results, fh, indent=2)
    good, bad = results.values()
    sys.exit(0 if not good["failures"] and bad["failures"] else 1)
