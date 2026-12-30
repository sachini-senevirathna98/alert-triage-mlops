"""Check the data and split it by time (train = oldest 60%, test = newest 20%)."""
REQUIRED = [
    "timestamp", "service_tier", "batch_window", "change_window", "error_rate",
    "p95_latency_ms", "cpu_pct", "gc_pause_ms", "thread_pool_pct", "queue_depth",
    "log_anomaly_score", "txn_volume_ratio", "actionable",
]


def split(df):
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    if df[REQUIRED].isna().any().any():
        raise ValueError("Data contains empty values")
    df = df.sort_values("timestamp").reset_index(drop=True)
    a, b = int(len(df) * 0.6), int(len(df) * 0.8)
    return df[:a], df[a:b], df[b:]

