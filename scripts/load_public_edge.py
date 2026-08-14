#!/usr/bin/env python3
"""Load artifact against the public free-path host — health + 401 only.

Does not authenticate, does not hit proxy prefixes, does not burn sibling quotas.
Publishes n, p50, p95, and an explicit single-isolate honesty label.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://pax-ai-gateway.vercel.app"
DEFAULT_N = 120


def timed_get(url: str, timeout: float = 15.0) -> tuple[int, float]:
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status = int(response.status)
            response.read()
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        with contextlib.suppress(Exception):
            exc.read()
    latency_ms = (time.perf_counter() - started) * 1000.0
    return status, latency_ms


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--n", type=int, default=DEFAULT_N, help="requests per target")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("docs/assets/load.json"),
        help="artifact path relative to cwd",
    )
    args = parser.parse_args()
    base = args.base.rstrip("/")
    targets = [
        {"name": "health", "url": f"{base}/health", "expect_status": 200},
        {
            "name": "status_unauthorized",
            "url": f"{base}/v1/platform/status",
            "expect_status": 401,
        },
    ]

    samples: list[dict[str, object]] = []
    for target in targets:
        for i in range(args.n):
            status, latency_ms = timed_get(str(target["url"]))
            samples.append(
                {
                    "target": target["name"],
                    "i": i,
                    "status": status,
                    "latency_ms": round(latency_ms, 3),
                    "ok": status == target["expect_status"],
                }
            )

    by_target: dict[str, list[float]] = {}
    for sample in samples:
        by_target.setdefault(str(sample["target"]), []).append(float(sample["latency_ms"]))

    summary_targets = []
    for target in targets:
        name = str(target["name"])
        latencies = sorted(by_target.get(name, []))
        target_samples = [s for s in samples if s["target"] == name]
        ok_count = sum(1 for s in target_samples if s["ok"])
        summary_targets.append(
            {
                "name": name,
                "url": target["url"],
                "expect_status": target["expect_status"],
                "n": len(latencies),
                "ok": ok_count,
                "error_rate": round(1.0 - (ok_count / len(latencies) if latencies else 0.0), 4),
                "p50_ms": round(percentile(latencies, 50), 3),
                "p95_ms": round(percentile(latencies, 95), 3),
                "mean_ms": round(statistics.fmean(latencies), 3) if latencies else 0.0,
                "max_ms": round(max(latencies), 3) if latencies else 0.0,
            }
        )

    all_latencies = sorted(float(s["latency_ms"]) for s in samples)
    artifact = {
        "schema_version": 1,
        "host": base,
        "region_note": (
            "Caller network + Vercel serverless region for pax-ai-gateway; "
            "not multi-region capacity planning."
        ),
        "honesty_label": "single isolate",
        "disclaimer": (
            "Load against public free-path health and unauthenticated status only. "
            "Numbers describe one serverless edge under this run, not production capacity, "
            "not a global rate-limit proof, and not sibling upstream throughput."
        ),
        "n_per_target": args.n,
        "total_requests": len(samples),
        "p50_ms": round(percentile(all_latencies, 50), 3),
        "p95_ms": round(percentile(all_latencies, 95), 3),
        "targets": summary_targets,
        "samples_truncated": False,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    summary_keys = ("host", "total_requests", "p50_ms", "p95_ms", "honesty_label", "targets")
    print(json.dumps({k: artifact[k] for k in summary_keys}, indent=2))
    print(f"wrote {args.out}")
    failed = any(t["ok"] != t["n"] for t in summary_targets)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
