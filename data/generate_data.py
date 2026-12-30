"""Create a fully synthetic set of alert windows. No bank or customer data is used.

Each row is a 5-minute window from one application server that raised an alert.
Label: actionable = 1 (needs an engineer now) or 0 (noise, e.g. a nightly batch job).
"""
import argparse

import numpy as np
import pandas as pd


def make_data(n=6000, seed=42):
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2026-01-01", periods=n, freq="30min")
    hour = ts.hour.to_numpy()
    batch = (((hour >= 22) | (hour < 3)) & (rng.random(n) < 0.7)).astype(int)
    change = (rng.random(n) < 0.06).astype(int)
    tier = rng.choice([1, 2, 3], n, p=[0.3, 0.4, 0.3])

    # Hidden cause: is something really going wrong?
    fault = rng.random(n) < (0.25 + 0.10 * change)
    f = fault.astype(float) * rng.uniform(0.35, 1.0, n)

    df = pd.DataFrame({
        "timestamp": ts,
        "service_tier": tier,
        "batch_window": batch,
        "change_window": change,
        # Batch jobs push up CPU, GC and queues without a real fault.
        "error_rate": np.clip(rng.gamma(1.5, 0.006, n) + 0.16 * f * rng.random(n), 0, 1),
        "p95_latency_ms": rng.lognormal(5.6, 0.35, n) * (1 + 3.5 * f + 0.6 * batch),
        "cpu_pct": np.clip(rng.normal(42, 12, n) + 28 * batch + 18 * f, 1, 100),
        "gc_pause_ms": rng.gamma(2, 35, n) * (1 + 2.0 * batch + 4.0 * f),
        "thread_pool_pct": np.clip(rng.normal(38, 12, n) + 45 * f + 8 * batch, 1, 100),
        "queue_depth": rng.poisson(20 + 60 * batch + 140 * f),
        "log_anomaly_score": np.clip(rng.beta(2, 7, n) + 0.55 * f, 0, 1),
        "txn_volume_ratio": np.clip(rng.normal(1.0, 0.15, n) - 0.45 * f + 0.3 * batch, 0.05, 3),
    })
    # 2% wrong labels, because on-call engineers do not always record the outcome correctly.
    flip = rng.random(n) < 0.02
    df["actionable"] = (fault ^ flip).astype(int)
    return df.round(4)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="data/alerts.csv")
    a = p.parse_args()
    df = make_data()
    df.to_csv(a.out, index=False)
    print(f"Wrote {len(df)} rows to {a.out}. Actionable share: {df.actionable.mean():.1%}")
