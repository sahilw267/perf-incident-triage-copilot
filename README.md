# Automated Performance Regression & Incident Triage Copilot
[![Performance CI](https://github.com/sahilw267/perf-incident-triage-copilot/actions/workflows/perf-ci.yml/badge.svg)](https://github.com/sahilw267/perf-incident-triage-copilot/actions/workflows/perf-ci.yml)
[![Author](https://img.shields.io/badge/Author-sahilw267-blue?style=for-the-badge&logo=github)](https://github.com/sahilw267)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![Apache JMeter](https://img.shields.io/badge/Apache%20JMeter-5.6.3-D22128?style=for-the-badge&logo=apachejmeter&logoColor=white)](https://jmeter.apache.org/)
[![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white)](https://prometheus.io/)
[![Grafana](https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white)](https://grafana.com/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI%2FCD-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/features/actions)

An end-to-end **Site Reliability Engineering (SRE) & DevOps** automation pipeline that shifts performance testing left into CI/CD. Instead of simply failing a build with raw load-test CSV logs, this copilot executes headless Apache JMeter tests against a containerized microservice, correlates live Prometheus metrics, container logs, and health flags, enforces deterministic **Service Level Objective (SLO)** release gates, and generates an **AI-assisted Root-Cause Analysis (RCA)** triage brief.

---

## Why This Project Exists

In traditional CI/CD pipelines, performance regressions either slip into production undetected or fail builds with noisy `.jtl` files that require 30+ minutes of manual log digging to diagnose.

This project solves both problems by combining **deterministic reliability engineering** with **grounded AI incident triage**:
- **Reproducible Bottleneck Lab:** A containerized FastAPI + PostgreSQL service pre-seeded with 50,000 synthetic order records and a runtime `SLOW_MODE` toggle to safely simulate real latency regressions.
- **Automated Telemetry Correlation:** A Python engine that parses JMeter percentiles (`avg`, `p90`, `p95`, `p99`), queries Prometheus PromQL metrics (CPU, resident memory, request volume), captures recent Docker logs, and snapshots API health state into a single JSON payload.
- **Strict SLO Release Gates:** Automatically passes or fails local runs and GitHub Actions workflows based on configurable latency, throughput, and error-rate budgets.
- **Resilient AI Triage Copilot:** Sends structured telemetry to **Gemini 2.5 Flash** to produce a concise SRE incident brief—backed by a **deterministic rule-based fallback** so the pipeline never breaks if an API key is absent or rate-limited.

---

## System Architecture

```text
+-------------------------------------------------------------------------+
|                    GitHub Actions CI/CD  /  Local CLI                   |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                     Docker Compose Runtime Stack                        |
|                                                                         |
|   +------------------+    SQL     +-------------------+                 |
|   |   FastAPI App    +----------->+   PostgreSQL 16   |                 |
|   |  (perf-api:8000) |            | (50,000 Orders)   |                 |
|   +--------+---------+            +-------------------+                 |
|            | /metrics (5s scrape)                                       |
|            v                                                            |
|   +------------------+  PromQL    +-------------------+                 |
|   |    Prometheus    +----------->+      Grafana      |                 |
|   |    (port 9090)   |            |    (port 3000)    |                 |
|   +--------+---------+            +-------------------+                 |
+------------|------------------------------------------------------------+
             |                               ^
             | Live CPU, Memory, RPS         | Headless HTTP Load
             v                               | (GET /orders?customer_id=...)
+--------------------------------------------+----------------------------+
|                  Triage & Reliability Engine (Python)                   |
|                                                                         |
|   [Apache JMeter 5.6.3 CLI] ---> results_*.jtl                          |
|                |                                                        |
|                v                                                        |
|   [collect_and_gate.py] ------> latest_run_summary.json                 |
|     - Parses JTL latency/errors   - Queries Prometheus + Docker Logs    |
|     - Evaluates SLO Thresholds    - Exits 0 (PASS) or 1 (FAIL)          |
|                |                                                        |
|                v                                                        |
|   [ai_triage.py] -------------> incident_triage_report.md               |
|     - Gemini 2.5 Flash RCA        - Deterministic Fallback if Offline   |
+-------------------------------------------------------------------------+
```

---

## Tech Stack

| Layer | Technology | Role in Pipeline |
| :--- | :--- | :--- |
| **Target Microservice** | Python 3.12, FastAPI, Uvicorn | Exposes `/health`, `/orders`, and `/metrics` with toggleable `SLOW_MODE` |
| **Database** | PostgreSQL 16 (Alpine) | Stores 50,000 auto-seeded synthetic order rows with Docker health checks |
| **Containerization** | Docker & Docker Compose | Orchestrates API, DB, Prometheus, and Grafana on an isolated bridge network |
| **Observability** | Prometheus, `prometheus-fastapi-instrumentator`, Grafana | Scrapes real-time HTTP/process telemetry every 5s and visualizes trends |
| **Load Generation** | Apache JMeter 5.6.3 (CLI) | Runs parameterized non-GUI load tests (`threads`, `rampup`, `loops`) |
| **SLO & Telemetry Gate** | Python (`csv`, `json`, `subprocess`, `requests`) | Aggregates JTL + PromQL + container logs and enforces release thresholds |
| **AI Incident Triage** | Gemini API (`gemini-2.5-flash`) + Fallback Engine | Generates structured Markdown RCA briefs grounded strictly in telemetry |
| **CI/CD Automation** | GitHub Actions | Runs end-to-end Docker + JMeter + SLO gate + artifact upload on push/PR |

---

## Repository Structure

```text
perf-incident-triage-copilot/
├── .github/
│   └── workflows/
│       └── perf-ci.yml                  # Automated CI/CD performance gate & artifact upload
├── app/
│   ├── Dockerfile                       # Slim Python 3.12 container image for Orders API
│   ├── main.py                          # FastAPI service, PostgreSQL seeding & Prometheus instrumentation
│   └── requirements.txt                 # API & observability dependencies
├── infra/
│   ├── docker-compose.yml               # Multi-container stack (Postgres, API, Prometheus, Grafana)
│   └── prometheus.yml                   # Prometheus scrape configuration for orders-api
├── jmeter/
│   └── load_test.jmx                    # Parameterized JMeter test plan (default: 10 users x 25 loops)
├── triage_engine/
│   ├── baseline_metrics.json            # Stored healthy baseline & SLO threshold definitions
│   ├── collect_and_gate.py              # JTL parser, Prometheus/log collector, and SLO gate script
│   ├── ai_triage.py                     # Gemini 2.5 Flash triage engine with deterministic fallback
│   └── incident_triage_report.md        # Sample AI-generated incident triage brief
├── .gitignore                           # Excludes raw .jtl files, HTML reports, and local secrets
└── README.md
```

---

## Verified Experiment: Healthy Baseline vs. Simulated Regression

Using `jmeter/load_test.jmx` (10 concurrent threads, 5s ramp-up, 25 loops = 250 randomized `GET /orders` requests), the pipeline was validated against both a healthy build (`SLOW_MODE=false`) and a degraded build (`SLOW_MODE=true`).

| Metric | Healthy Baseline | Degraded Build (`SLOW_MODE=true`) | Delta | SLO Threshold | Gate Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Total Samples** | 250 | 250 | — | — | — |
| **Average Latency** | 13.61 ms | 382.79 ms | +369.18 ms | — | — |
| **p95 Latency** | 21.45 ms | 404.00 ms | +382.55 ms | `<= 150.0 ms` | **BREACHED** |
| **p99 Latency** | 33.49 ms | 412.00 ms | +378.51 ms | — | — |
| **Throughput** | 54.07 req/s | 18.36 req/s | -66.0% | `>= 25.0 req/s` | **BREACHED** |
| **Error Rate** | 0.00% | 0.00% | 0.0% | `<= 1.0%` | PASSED |
| **API Resident Memory** | ~61 MB | 61.57 MB | Stable | — | Healthy |

### Key Diagnostic Insight
Because HTTP errors stayed at **0.0%** and container memory remained flat at **61.57 MB**, the AI Triage Copilot ruled out OOM crashes or upstream 5xx failures and immediately pinpointed **synchronous blocking / `slow_mode=true`** as the primary bottleneck.

> See the full live AI-generated output in [`triage_engine/incident_triage_report.md`](triage_engine/incident_triage_report.md).

---

## Quick Start (Local Execution)

### Prerequisites
- **Docker Desktop** (running)
- **Python 3.11+** (`pip install requests`)
- **Java 17+** & **Apache JMeter 5.6.3** (available in `PATH`)
- *(Optional)* A **Gemini API Key** from [Google AI Studio](https://aistudio.google.com/apikey) for live LLM triage

### 1. Clone & Start the Observability Stack
```bash
git clone [https://github.com/sahilw267/perf-incident-triage-copilot.git](https://github.com/sahilw267/perf-incident-triage-copilot.git)
cd perf-incident-triage-copilot

docker compose -f infra/docker-compose.yml up -d --build
```

Verify the live endpoints:
- **Orders API Health:** `http://localhost:8000/health`
- **Orders API Metrics:** `http://localhost:8000/metrics`
- **Prometheus Targets:** `http://localhost:9090/targets` (`orders-api` -> **UP**)
- **Grafana UI:** `http://localhost:3000` (default login: `admin` / `admin`; Prometheus URL: `http://prometheus:9090`)

### 2. Run the Baseline Load Test & SLO Gate
```bash
# Execute headless JMeter test & generate HTML dashboard
jmeter -n -t jmeter/load_test.jmx -l results_baseline.jtl -e -o report_baseline -f

# Collect Prometheus + log telemetry and enforce SLO gate
python triage_engine/collect_and_gate.py results_baseline.jtl
```

### 3. Simulate a Performance Regression
1. Set `SLOW_MODE: "true"` in `infra/docker-compose.yml` and restart the API:
   ```bash
   docker compose -f infra/docker-compose.yml up -d
   ```
2. Re-run JMeter and trigger the SLO gate failure:
   ```bash
   jmeter -n -t jmeter/load_test.jmx -l results_degraded.jtl -e -o report_degraded -f
   python triage_engine/collect_and_gate.py results_degraded.jtl
   ```

### 4. Generate the AI Incident Triage Brief
```bash
# Windows (Command Prompt)
set GEMINI_API_KEY=your_api_key_here
python triage_engine/ai_triage.py

# Linux / macOS
export GEMINI_API_KEY="your_api_key_here"
python3 triage_engine/ai_triage.py
```
*(If `GEMINI_API_KEY` is not set, `ai_triage.py` automatically runs in **Deterministic Fallback Mode**.)*

---

## CI/CD Pipeline (GitHub Actions)

The workflow in [`.github/workflows/perf-ci.yml`](.github/workflows/perf-ci.yml) triggers automatically on every `push` or `pull_request` to `main` (and supports manual `workflow_dispatch`):

1. Builds and boots `postgres`, `api`, and `prometheus` via Docker Compose.
2. Polls `/health` until the API and 50,000-row PostgreSQL seed are ready.
3. Downloads Apache JMeter 5.6.3 and runs the headless load test.
4. Executes `collect_and_gate.py` to evaluate SLO compliance.
5. Runs `ai_triage.py` (using `secrets.GEMINI_API_KEY` if configured) to generate `incident_triage_report.md`.
6. Uploads `latest_run_summary.json` and `incident_triage_report.md` as downloadable **GitHub Actions Artifacts** (`perf-triage-artifacts`).
7. Fails the pipeline if any SLO threshold was breached.

**To enable live AI reports in GitHub Actions:**
Navigate to **Settings -> Secrets and variables -> Actions -> New repository secret**, add `GEMINI_API_KEY`, and paste your Google AI Studio key.

---

## Future Roadmap

- [ ] **Container Resource Telemetry:** Add `cAdvisor` and PostgreSQL `pg_stat_statements` exporters for deeper DB query-plan correlation.
- [ ] **Git Commit Diff Correlation:** Pass recent `git log` / diff context into `ai_triage.py` to pinpoint exact offending PR commits.
- [ ] **Alerting & ChatOps:** Post formatted AI triage summaries directly to Slack / Microsoft Teams webhooks on CI failure.
- [ ] **Kubernetes Deployment:** Package the stack with Helm charts and run load gates against ephemeral cluster namespaces.

---

## Author

**Sahil Wankhade** (`@sahilw267`)  
