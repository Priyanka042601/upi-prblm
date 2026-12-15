"""Time-aware node and edge feature engineering for UPI payment graphs."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

NODE_FEATURE_COLUMNS: List[str] = [
    "incoming_tx_count",
    "outgoing_tx_count",
    "total_incoming_amount",
    "total_outgoing_amount",
    "avg_tx_amount",
    "tx_frequency_per_day",
    "unique_counterparties",
    "in_degree",
    "out_degree",
    "in_out_amount_ratio",
    "passthrough_ratio",
    "avg_forwarding_delay_sec",
    "rapid_forward_fraction",
    "night_tx_fraction",
    "tx_hour_std",
    "account_age_days",
]

EDGE_FEATURE_COLUMNS: List[str] = [
    "log_amount",
    "timestamp_norm",
    "time_diff_prev_inflow_sec",
    "pair_tx_frequency",
]


def _ensure_utc_series(series: pd.Series) -> pd.Series:
    dt = pd.to_datetime(series, utc=True)
    return dt


def compute_node_and_edge_features(
    accounts_df: pd.DataFrame,
    transactions_df: pd.DataFrame,
    cutoff_time: Optional[datetime] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Compute time-aware account node features and transaction edge features.

    All transactions after `cutoff_time` are excluded to prevent future leakage.
    """
    acc_df = accounts_df.copy()
    acc_df["created_at_utc"] = _ensure_utc_series(acc_df["created_at"])

    tx_df = transactions_df.copy()
    if len(tx_df) > 0:
        tx_df["ts_utc"] = _ensure_utc_series(tx_df["timestamp"])
        if cutoff_time is not None:
            cutoff_ts = pd.Timestamp(cutoff_time)
            if cutoff_ts.tzinfo is None:
                cutoff_ts = cutoff_ts.tz_localize("UTC")
            tx_df = tx_df[tx_df["ts_utc"] <= cutoff_ts].copy()
        tx_df = tx_df.sort_values("ts_utc").reset_index(drop=True)
    else:
        tx_df["ts_utc"] = pd.Series(dtype="datetime64[ns, UTC]")

    if len(tx_df) > 0:
        ref_end = tx_df["ts_utc"].max()
        ref_start = tx_df["ts_utc"].min()
        span_days = max(1.0, (ref_end - ref_start).total_seconds() / 86400.0)
    else:
        ref_end = pd.Timestamp.now(tz="UTC")
        ref_start = ref_end
        span_days = 1.0

    # Pre-index incoming and outgoing transactions per account
    incoming_groups: Dict[str, pd.DataFrame] = (
        {k: g for k, g in tx_df.groupby("receiver_account_id")} if len(tx_df) > 0 else {}
    )
    outgoing_groups: Dict[str, pd.DataFrame] = (
        {k: g for k, g in tx_df.groupby("sender_account_id")} if len(tx_df) > 0 else {}
    )

    node_rows: List[Dict] = []
    for row in acc_df.itertuples(index=False):
        acc_id = row.account_id
        in_g = incoming_groups.get(acc_id)
        out_g = outgoing_groups.get(acc_id)

        in_count = int(len(in_g)) if in_g is not None else 0
        out_count = int(len(out_g)) if out_g is not None else 0

        total_in = float(in_g["amount"].sum()) if in_g is not None and in_count > 0 else 0.0
        total_out = float(out_g["amount"].sum()) if out_g is not None and out_count > 0 else 0.0
        total_tx = in_count + out_count
        avg_amt = (total_in + total_out) / total_tx if total_tx > 0 else 0.0

        in_senders = set(in_g["sender_account_id"].tolist()) if in_g is not None else set()
        out_receivers = set(out_g["receiver_account_id"].tolist()) if out_g is not None else set()
        in_degree = len(in_senders)
        out_degree = len(out_receivers)
        unique_counterparties = len(in_senders | out_receivers)

        in_out_ratio = total_in / (total_out + 100.0)
        max_flow = max(total_in, total_out)
        min_flow = min(total_in, total_out)
        passthrough_ratio = min_flow / (max_flow + 100.0) if max_flow > 0 else 0.0

        # Compute forwarding delays using sorted timestamps (two-pointer matching)
        delays_sec: List[float] = []
        if in_g is not None and out_g is not None and in_count > 0 and out_count > 0:
            in_times = in_g["ts_utc"].astype("int64").to_numpy() / 1e9
            out_times = out_g["ts_utc"].astype("int64").to_numpy() / 1e9
            j = 0
            for t_in in in_times:
                while j < len(out_times) and out_times[j] < t_in:
                    j += 1
                if j < len(out_times):
                    delta = float(out_times[j] - t_in)
                    if 0.0 <= delta <= 86400.0 * 3:
                        delays_sec.append(delta)

        if delays_sec:
            avg_delay = float(np.mean(delays_sec))
            rapid_frac = float(np.mean([1.0 if d <= 1200.0 else 0.0 for d in delays_sec]))
        else:
            avg_delay = 86400.0 * 3.0
            rapid_frac = 0.0

        # Timing characteristics
        all_hours: List[int] = []
        if in_g is not None and in_count > 0:
            all_hours.extend(in_g["ts_utc"].dt.hour.tolist())
        if out_g is not None and out_count > 0:
            all_hours.extend(out_g["ts_utc"].dt.hour.tolist())

        if all_hours:
            hours_arr = np.asarray(all_hours, dtype=float)
            night_frac = float(np.mean((hours_arr < 6) | (hours_arr >= 22)))
            hour_std = float(np.std(hours_arr))
        else:
            night_frac = 0.0
            hour_std = 0.0

        age_days = max(1.0, (ref_end - row.created_at_utc).total_seconds() / 86400.0)
        tx_freq = total_tx / span_days

        node_rows.append(
            {
                "account_id": acc_id,
                "incoming_tx_count": float(in_count),
                "outgoing_tx_count": float(out_count),
                "total_incoming_amount": float(total_in),
                "total_outgoing_amount": float(total_out),
                "avg_tx_amount": float(avg_amt),
                "tx_frequency_per_day": float(tx_freq),
                "unique_counterparties": float(unique_counterparties),
                "in_degree": float(in_degree),
                "out_degree": float(out_degree),
                "in_out_amount_ratio": float(np.clip(in_out_ratio, 0.0, 50.0)),
                "passthrough_ratio": float(passthrough_ratio),
                "avg_forwarding_delay_sec": float(avg_delay),
                "rapid_forward_fraction": float(rapid_frac),
                "night_tx_fraction": float(night_frac),
                "tx_hour_std": float(hour_std),
                "account_age_days": float(age_days),
            }
        )

    node_features_df = pd.DataFrame(node_rows)

    # Edge features
    if len(tx_df) > 0:
        pair_counts = tx_df.groupby(["sender_account_id", "receiver_account_id"])["transaction_id"].transform("count")
        ts_sec = tx_df["ts_utc"].astype("int64") / 1e9
        min_sec = float(ts_sec.min())
        max_sec = float(ts_sec.max())
        denom = max(1.0, max_sec - min_sec)

        # Compute time since sender's most recent inflow
        last_inflow: Dict[str, float] = {}
        prev_inflow_deltas: List[float] = []
        for tx_row in tx_df.itertuples(index=False):
            t_val = float(tx_row.ts_utc.timestamp())
            prev_t = last_inflow.get(tx_row.sender_account_id)
            delta = (t_val - prev_t) if prev_t is not None else 86400.0
            prev_inflow_deltas.append(float(np.clip(delta, 0.0, 86400.0 * 3)))
            last_inflow[tx_row.receiver_account_id] = t_val

        edge_features_df = pd.DataFrame(
            {
                "transaction_id": tx_df["transaction_id"],
                "sender_account_id": tx_df["sender_account_id"],
                "receiver_account_id": tx_df["receiver_account_id"],
                "log_amount": np.log1p(tx_df["amount"].to_numpy(dtype=float)),
                "timestamp_norm": (ts_sec.to_numpy(dtype=float) - min_sec) / denom,
                "time_diff_prev_inflow_sec": np.log1p(np.asarray(prev_inflow_deltas, dtype=float)),
                "pair_tx_frequency": pair_counts.to_numpy(dtype=float),
            }
        )
    else:
        edge_features_df = pd.DataFrame(
            columns=["transaction_id", "sender_account_id", "receiver_account_id"] + EDGE_FEATURE_COLUMNS
        )

    return node_features_df, edge_features_df
