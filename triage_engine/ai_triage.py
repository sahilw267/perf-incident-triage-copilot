import json
import os
from datetime import datetime, timezone
from pathlib import Path
import requests

SUMMARY_FILE = Path("triage_engine/latest_run_summary.json")
REPORT_FILE = Path("triage_engine/incident_triage_report.md")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

def build_prompt(summary: dict) -> str:
    return f"""You are a senior Site Reliability Engineer (SRE) triaging an automated performance regression detected in CI/CD.

Analyze the telemetry JSON below and produce a concise Markdown incident triage brief with these exact sections:
1. **Executive Summary** (2-3 sentences: pass/fail status, severity, and primary symptom)
2. **Baseline vs. Current Comparison** (a short Markdown table comparing avg, p95, p99, error rate, and throughput)
3. **Top Likely Root Causes** (ranked 1-3, grounded ONLY in the telemetry, API health flags, Prometheus stats, and logs—do not invent metrics)
4. **Immediate Verification & Next Steps** (3 concrete engineering actions to confirm and fix the issue)

Telemetry JSON:
{json.dumps(summary, indent=2)}
"""


def call_gemini(prompt: str, api_key: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 2048,
        },
    }
    resp = requests.post(url, params={"key": api_key}, json=payload, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "\n".join(p["text"] for p in parts if "text" in p)


def fallback_triage(summary: dict) -> str:
    base = summary["baseline_metrics"]
    curr = summary["current_metrics"]
    prom = summary.get("prometheus_metrics", {})
    health = summary.get("api_health", {})
    status = summary["slo_status"]
    breaches = summary.get("breaches", [])

    slow_mode = health.get("slow_mode", False)
    causes = []
    if slow_mode:
        causes.append("1. **Application/Query Slowdown (`slow_mode=true`):** API health telemetry confirms `slow_mode` is enabled, matching the sharp p95 latency jump with 0% HTTP errors and flat container memory.")
    if curr["p95_ms"] > base["p95_ms"] * 2:
        causes.append("2. **Database/Request Contention:** High tail latency with low error rate and stable memory points to blocking I/O, unindexed SQL queries, or artificial wait time rather than an OOM crash.")
    if not causes:
        causes.append("1. **No critical anomaly detected:** Metrics remain within expected baseline bounds.")

    breach_lines = "\n".join(f"- {b}" for b in breaches) if breaches else "- None"
    cause_lines = "\n".join(causes)

    return f"""# Automated Incident Triage Brief (Fallback Mode)

## 1. Executive Summary
- **SLO Gate Status:** `{status}`
- **Primary Findings:**
{breach_lines}

## 2. Baseline vs. Current Comparison
| Metric | Baseline | Current Run |
| :--- | :--- | :--- |
| Avg Latency (ms) | {base['avg_ms']} | {curr['avg_ms']} |
| p95 Latency (ms) | {base['p95_ms']} | {curr['p95_ms']} |
| p99 Latency (ms) | {base['p99_ms']} | {curr['p99_ms']} |
| Error Rate (%) | {base['error_rate_pct']}% | {curr['error_rate_pct']}% |
| Throughput (req/s) | {base['throughput_rps']} | {curr['throughput_rps']} |
| API Memory (MB) | N/A | {prom.get('api_memory_mb', 'N/A')} |

## 3. Top Likely Root Causes
{cause_lines}

## 4. Immediate Verification & Next Steps
1. Inspect `infra/docker-compose.yml` and runtime environment variables (`SLOW_MODE`).
2. Run `EXPLAIN ANALYZE` in PostgreSQL on the `/orders` query to check for sequential scans.
3. Re-run `load_test.jmx` after reverting the change and verify p95 returns below 150 ms.
"""


def main():
    if not SUMMARY_FILE.exists():
        print(f"ERROR: {SUMMARY_FILE} not found. Run collect_and_gate.py first.")
        return

    summary = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if api_key:
        print(f"Calling Gemini API ({GEMINI_MODEL}) for AI incident triage...")
        try:
            body = call_gemini(build_prompt(summary), api_key)
            mode = f"AI-Generated ({GEMINI_MODEL})"
        except Exception as exc:
            print(f"Gemini API call failed ({exc}). Falling back to rule-based triage.")
            body = fallback_triage(summary)
            mode = "Deterministic Fallback"
    else:
        print("GEMINI_API_KEY not set. Running deterministic fallback triage...")
        body = fallback_triage(summary)
        mode = "Deterministic Fallback"

    header = f"<!-- Generated: {timestamp} | Mode: {mode} -->\n\n"
    REPORT_FILE.write_text(header + body, encoding="utf-8")

    print("=" * 55)
    print(f"Triage Mode : {mode}")
    print(f"Report Saved: {REPORT_FILE}")
    print("=" * 55)


if __name__ == "__main__":
    main()