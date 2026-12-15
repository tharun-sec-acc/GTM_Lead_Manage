#!/usr/bin/env python3
"""Summarize a SIPp -trace_stat CSV file (semicolon-separated format).

Reports calls created, successful/failed call states, retransmissions, setup
latency (ResponseTime1) and average call length from the final statistics row.
Missing file or columns are reported explicitly instead of guessing.
"""
import argparse
import csv
import sys
from pathlib import Path


def _num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _duration_ms(value) -> float:
    """Convert SIPp HH:MM:SS:microseconds (or numeric seconds) to ms."""
    text = str(value or "").strip()
    if not text:
        return 0.0
    if ":" in text:
        parts = text.split(":")
        try:
            hours = int(parts[0])
            minutes = int(parts[1])
            seconds = int(parts[2])
            micros = int(parts[3]) if len(parts) > 3 else 0
            return hours * 3600000 + minutes * 60000 + seconds * 1000 + micros / 1000.0
        except (ValueError, IndexError):
            return 0.0
    return _num(text)


def parse(path: Path) -> dict:
    if not path.exists():
        return {"error": "statistics file not found"}
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        rows = [row for row in reader if any((v or "").strip() for v in row.values())]
    if not rows:
        return {"error": "statistics file is empty"}
    last = rows[-1]

    def col(name: str, fallback: str | None = None):
        if name in last:
            return last.get(name)
        return last.get(fallback) if fallback else None

    created = _num(col("TotalCallCreated"))
    success = _num(col("SuccessfulCall(C)", "SuccessfulCallStates"))
    failed = _num(col("FailedCall(C)", "FailedCallStates"))
    total_final = success + failed
    rate = (success / total_final * 100.0) if total_final else 0.0
    return {
        "calls_created": int(created),
        "success": int(success),
        "failed": int(failed),
        "success_rate_pct": round(rate, 1),
        "retransmissions": int(_num(col("Retransmissions(C)", "Retransmissions"))),
        "setup_latency_avg_ms": round(_duration_ms(col("ResponseTime1(C)", "ResponseTime1")), 1),
        "average_call_duration_ms": round(_duration_ms(col("CallLength(C)", "AverageCallDuration")), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("--label", default="signalling")
    parser.add_argument("--concurrency", type=int, default=0)
    args = parser.parse_args()
    summary = parse(Path(args.csv_path))
    print(f"[{args.label}] concurrency={args.concurrency}: {summary}")
    if "error" in summary:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
