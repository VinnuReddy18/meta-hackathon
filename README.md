---
title: Incident Triage Env
emoji: 🚨
colorFrom: blue
colorTo: red
sdk: docker
app_port: 7860
---
# 🚨 Incident Response Triage Environment

An **OpenEnv-compliant** AI training environment that simulates real-world on-call incident response and triage. Built for the Meta AI Hackathon.

## Why Incident Response?

Every tech company has on-call rotations. Engineers get paged at 3 AM, face cascading failures, and must diagnose root causes under pressure. This environment trains AI agents to handle production incidents — a task with **immediate, practical value** for the RL/agent community.

## Quick Start

### Install & Run Locally

```bash
# Install dependencies
pip install -e .

# Start the environment server
uvicorn server.app:app --host 0.0.0.0 --port 8000

# In another terminal, run inference
export OPENAI_API_KEY="your-key"
export API_BASE_URL="https://api.openai.com/v1"
export MODEL_NAME="gpt-4o"
python inference.py
```

### Docker

```bash
docker build -t incident-triage .
docker run -p 7860:7860 incident-triage

# Run inference against the container
ENV_SERVER_URL=http://localhost:7860 python inference.py
```

### Hugging Face Space

The environment is deployed at: [https://huggingface.co/spaces/vinayreddy29/incident-triage-env](https://huggingface.co/spaces/vinayreddy29/incident-triage-env)

---

## Environment Description

The agent plays the role of an **on-call SRE** responding to production incidents. At each step, the agent sees:

1. **Active Alerts** — PagerDuty-style alerts with severity, service, and message
2. **Service Metrics** — Real-time CPU, memory, latency, error rates per service
3. **Logs** — Revealed when the agent investigates a service
4. **Incident Timeline** — Chronological record of events and actions

The agent must diagnose the root cause, take remediation actions, communicate status, and resolve the incident.

---

## Action Space

| Action | Format | Description |
|--------|--------|-------------|
| **Diagnose** | `diagnose <service>` | Investigate a service (reveals its logs) |
| **Remediate** | `remediate <service> {action: rollback\|restart\|scale-up}` | Take a fix action |
| **Escalate** | `escalate <team>` | Escalate to a specific team |
| **Communicate** | `communicate {message: "..."}` | Post a status update |
| **Acknowledge** | `acknowledge <alert_id>` | Acknowledge an alert |
| **Resolve** | `resolve {root_cause: "..."}` | Close the incident with root cause |

### Action Model (Pydantic)

```python
class IncidentAction(Action):
    action_type: str = "diagnose"   # diagnose|remediate|escalate|communicate|acknowledge|resolve
    target: str = ""                # service name, team name, or alert ID
    parameters: dict = {}           # {action: "rollback"}, {message: "..."}, etc.
```

---

## Observation Space

```python
class IncidentObservation(Observation):
    goal: str                       # Task objective
    alerts: list[dict]              # Active alerts
    metrics: list[dict]             # Service metrics (cpu, mem, latency, errors, rps, status)
    logs: list[dict]                # Revealed log entries  
    timeline: list[dict]            # Incident timeline
    communication_channel: list     # Status updates posted
    available_actions: list[str]    # Valid action types
    available_services: list[str]   # Services in the system
    available_teams: list[str]      # Teams for escalation
    last_action_error: str          # Error from previous action
    step_number: int                # Current step
    max_steps: int                  # Maximum allowed steps
```

---

## Tasks

### Task 1: Simple Alert Resolution (Easy)
- **Scenario:** Bad deploy on `payment-api` causing 25x latency spike
- **Services:** 4 (payment-api, user-service, frontend, database-primary)
- **Max Steps:** 15
- **Key Challenge:** Identify the deploy as the cause, rollback, communicate
- **Expected Score:** 0.6–0.9 for capable models

### Task 2: Multi-Service Outage (Medium)
- **Scenario:** Database connection pool exhaustion from `order-service` leak, affecting 3 services
- **Services:** 6 with complex dependencies
- **Max Steps:** 20
- **Key Challenge:** Find root cause (order-service) vs treating symptoms (payment-api, inventory-service)
- **Expected Score:** 0.4–0.7 for capable models

### Task 3: Cascading Failure with Red Herrings (Hard)
- **Scenario:** Memory leak in `cache-service` → thundering herd → DB overload. CDN maintenance alerts add noise.
- **Services:** 8 with cascading dependencies
- **Max Steps:** 25
- **Key Challenge:** Filter CDN noise, find cache-service root cause, multi-step remediation (restart cache + scale DB), coordinate teams
- **Expected Score:** 0.2–0.5 for capable models

---

## Reward Function

The environment provides **per-step rewards** (not just end-of-episode):

| Signal | Reward | Rationale |
|--------|--------|-----------|
| Diagnose root cause service | +0.20 | Finding the actual problem |
| Diagnose affected service | +0.05 | Investigating symptoms (partial credit) |
| Diagnose unrelated service | -0.05 | Wasting time on noise |
| Correct remediation on root cause | +0.25 to +0.40 | Fixing the problem (bonus for diagnosing first) |
| Wrong remediation target | -0.10 to -0.15 | Making things worse |
| Correct escalation | +0.15 | Proper team coordination |
| Wrong escalation | -0.08 | Wasting others' time |
| Status communication | +0.05 to +0.12 | Keeping stakeholders informed |
| Correct resolution | +0.30 | Proper incident closure |
| Time pressure penalty | -0.02/step (after 60%) | Prevents infinite loops |

---

## Scoring Breakdown

Each task has a deterministic grader that produces a score from **0.0 to 1.0**:

### Easy Task Grading Weights
- Correct diagnosis: 30%
- Correct remediation: 30%
- Timely resolution: 20%
- Communication: 20%

### Medium Task Grading Weights
- Root cause identification: 35%
- Correct remediation order: 25%
- Appropriate escalation: 15%
- Communication: 15%
- Time efficiency: 10%

### Hard Task Grading Weights
- Noise filtering: 20%
- Root cause identification: 25%
- Multi-step remediation: 20%
- Correct escalation: 15%
- Communication: 10%
- Time efficiency: 10%

---

## Baseline Scores

| Task | Difficulty | Baseline Score | Steps Used |
|------|-----------|---------------|------------|
| easy_bad_deploy | Easy | 0.920 | 9 |
| medium_db_pool | Medium | 0.895 | 9 |
| hard_cascade | Hard | 0.890 | 9 |

*Baseline: gpt-4o, temperature=0.3*

---

## Architecture

```
┌────────────────────────────────────┐
│         Inference Script           │
│  (OpenAI Client + Action Parser)   │
└──────────────┬─────────────────────┘
               │ HTTP (reset/step/state)
┌──────────────▼─────────────────────┐
│        FastAPI Server              │
│  ┌──────────────────────────┐      │
│  │ IncidentTriageEnvironment│      │
│  │  • Scenario Engine       │      │
│  │  • Metric Simulation     │      │
│  │  • Cascade System        │      │
│  │  • Reward Calculator     │      │
│  │  • Episode Grader        │      │
│  └──────────────────────────┘      │
│  ┌──────────────────────────┐      │
│  │ 3 Scenarios (Easy→Hard)  │      │
│  │  • Realistic alerts      │      │
│  │  • Service dependencies  │      │
│  │  • Log databases         │      │
│  │  • Cascading effects     │      │
│  └──────────────────────────┘      │
└────────────────────────────────────┘
```

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/reset` | POST | Reset with `{task_id: "easy_bad_deploy"}` |
| `/step` | POST | Execute action `{action_type, target, parameters}` |
| `/state` | GET | Get current episode state |

---

## File Structure

```
incident-triage-env/
├── openenv.yaml          # OpenEnv manifest
├── pyproject.toml         # Dependencies
├── Dockerfile             # Container config
├── inference.py           # Baseline inference script
├── models.py              # Action/Observation/State models
├── scenarios.py           # 3 incident scenarios
├── reward.py              # Per-step reward function
├── uv.lock                # Dependency lockfile
├── tasks.py               # Task definitions + graders
├── client.py              # EnvClient implementation
├── __init__.py            # Package exports
├── README.md              # This file
└── server/
    ├── app.py                    # FastAPI application
    ├── incident_environment.py   # Core environment logic
    └── requirements.txt          # Docker dependencies
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | Yes | API key for LLM service |
| `API_BASE_URL` | Yes | API endpoint URL |
| `MODEL_NAME` | Yes | Model identifier |
| `HF_TOKEN` | For HF | Hugging Face token |
| `ENV_SERVER_URL` | No | Environment server URL (default: http://localhost:8000) |

---

## License

MIT
