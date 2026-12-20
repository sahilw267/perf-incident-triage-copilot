import csv
import json
import subprocess
import sys
from pathlib import Path
import requests

PROMETHEUS_URL = "http://localhost:9090"
BASELINE_FILE = Path("triage_engine/baseline_metrics.json")
OUTPUT_SUMMARY = Path("triage_engine/latest_run_summary.json")


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    return float(sorted_vals[idx])


def parse_jtl(jtl_path):
    latencies = []
    timestamps = []
    errors = 0
    error_messages = {}

    with open(jtl_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            elapsed = float(row["elapsed"])
            ts = int(row["timeStamp"])
            success = row["success"].strip().lower() == "true"

            latencies.append(elapsed)
            timestamps.append(ts)
            if not success:
                errors += 1
                msg = f"{row.get('responseCode', '')} {row.get('responseMessage', '')}".strip()
                error_messages[msg] = error_messages.get(msg, 0) + 1

    latencies.sort()
    total = len(latencies)
    duration_sec = max((max(timestamps) - min(timestamps)) / 1000.0, 1.0) if timestamps else 1.0

    return {
        "total_samples": total,
        "error_count": errors,
        "error_rate_pct": round((errors / total) * 100, 2) if total else 0.0,
        "avg_ms": round(sum(latencies) / total, 2) if total else 0.0,
        "p90_ms": round(percentile(latencies, 90), 2),
        "p95_ms": round(percentile(latencies, 95), 2),
        "p99_ms": round(percentile(latencies, 99), 2),
        "max_ms": round(max(latencies), 2) if latencies else 0.0,
        "throughput_rps": round(total / duration_sec, 2),
        "top_errors": error_messages,
    }


def query_prometheus(promql):
    try:
        resp = requests.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": promql}, timeout=5)
        data = resp.json()
        results = data.get("data", {}).get("result", [])
        if results:
            return round(float(results[0]["value"][1]), 3)
    except Exception:
        pass
    return None


def get_recent_logs():
    try:
        out = subprocess.check_output(
            ["docker", "logs", "--tail", "15", "perf-api"],
            stderr=subprocess.STDOUT,
            text=True,
        )
        return out.strip().splitlines()[-10:]
    except Exception:
        return ["Unable to fetch docker logs"]


def get_api_config():
    try:
        return requests.get("http://localhost:8000/health", timeout=3).json()
    except Exception:
        return {"status": "unreachable"}


def main():
    jtl_file = sys.argv[1] if len(sys.argv) > 1 else "results_baseline.jtl"
    if not Path(jtl_file).exists():
        print(f"ERROR: File not found -> {jtl_file}")
        sys.exit(2)

    config = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    slo = config["slo_thresholds"]

    jtl_metrics = parse_jtl(jtl_file)
    prom_metrics = {
        "api_memory_mb": round((query_prometheus('process_resident_memory_bytes{job="orders-api"}') or 0) / (1024 * 1024), 2),
        "api_cpu_seconds_total": query_prometheus('process_cpu_seconds_total{job="orders-api"}'),
        "http_requests_total": query_prometheus('sum(http_requests_total{job="orders-api"})'),
    }

    breaches = []
    if jtl_metrics["p95_ms"] > slo["max_p95_ms"]:
        breaches.append(f"p95 latency {jtl_metrics['p95_ms']} ms exceeded SLO limit {slo['max_p95_ms']} ms")
    if jtl_metrics["error_rate_pct"] > slo["max_error_rate_pct"]:
        breaches.append(f"Error rate {jtl_metrics['error_rate_pct']}% exceeded SLO limit {slo['max_error_rate_pct']}%")
    if jtl_metrics["throughput_rps"] < slo["min_throughput_rps"]:
        breaches.append(f"Throughput {jtl_metrics['throughput_rps']} req/s dropped below SLO limit {slo['min_throughput_rps']} req/s")

    status = "FAILED" if breaches else "PASSED"

    summary = {
        "jtl_file": jtl_file,
        "slo_status": status,
        "breaches": breaches,
        "baseline_metrics": config["baseline"],
        "current_metrics": jtl_metrics,
        "prometheus_metrics": prom_metrics,
        "api_health": get_api_config(),
        "recent_api_logs": get_recent_logs(),
    }

    OUTPUT_SUMMARY.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=" * 55)
    print(f"SLO GATE RESULT: {status}")
    print(f"p95 Latency : {jtl_metrics['p95_ms']} ms (Limit: <= {slo['max_p95_ms']} ms)")
    print(f"Error Rate  : {jtl_metrics['error_rate_pct']}% (Limit: <= {slo['max_error_rate_pct']}%)")
    print(f"Throughput  : {jtl_metrics['throughput_rps']} req/s (Limit: >= {slo['min_throughput_rps']} req/s)")
    print(f"API Memory  : {prom_metrics['api_memory_mb']} MB")
    if breaches:
        print("\nSLO Breaches Detected:")
        for b in breaches:
            print(f"  - {b}")
    print(f"\nSaved full telemetry snapshot to: {OUTPUT_SUMMARY}")
    print("=" * 55)

    sys.exit(1 if breaches else 0)


if __name__ == "__main__":
    main()