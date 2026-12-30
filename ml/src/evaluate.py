"""Score a model on unseen test data and check it against the quality gate."""
from sklearn.metrics import average_precision_score, precision_score, recall_score


def evaluate(bundle, test):
    prob = bundle["model"].predict_proba(test[bundle["features"]])[:, 1]
    pred = (prob >= bundle["threshold"]).astype(int)
    y = test["actionable"]
    by_tier = {f"tier_{t}": float(recall_score(y[test.service_tier == t], pred[test.service_tier == t]))
               for t in sorted(test.service_tier.unique())}
    return {
        "recall": float(recall_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "pr_auc": float(average_precision_score(y, prob)),
        "worst_tier_recall": min(by_tier.values()),
        "recall_by_tier": by_tier,
        "test_rows": int(len(test)),
    }


def check_gate(metrics, gate):
    """Return a list of reasons for failure. An empty list means the model passes."""
    return [f"{name[4:]} = {metrics[name[4:]]:.3f}, needs at least {limit}"
            for name, limit in gate.items() if metrics[name[4:]] < limit]
