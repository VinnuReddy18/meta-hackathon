"""
Incident Scenarios - Predefined incident scenarios for the triage environment.

Defines 3 scenarios of increasing difficulty:
1. Easy   - Simple bad deploy causing high latency on one service
2. Medium - Database connection pool exhaustion affecting multiple services
3. Hard   - Memory leak with cascading failures and red herring alerts
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScenarioConfig:
    """Configuration for a single incident scenario."""
    scenario_id: str = ""
    title: str = ""
    description: str = ""
    difficulty: str = "easy"
    max_steps: int = 20

    # Environment topology
    services: list[dict] = field(default_factory=list)
    teams: list[str] = field(default_factory=list)

    # Initial alerts that fire
    initial_alerts: list[dict] = field(default_factory=list)

    # Initial metrics for all services
    initial_metrics: dict[str, dict] = field(default_factory=dict)

    # Logs revealed when a service is diagnosed
    service_logs: dict[str, list[dict]] = field(default_factory=dict)

    # The correct root cause
    root_cause_service: str = ""
    root_cause_description: str = ""

    # Correct remediation actions (ordered)
    correct_remediations: list[dict] = field(default_factory=list)

    # Which team to escalate to (if needed)
    correct_escalation_team: str = ""

    # Cascading effects if root cause not fixed in time
    cascade_triggers: list[dict] = field(default_factory=list)

    # Red herring alerts (for hard scenario)
    red_herring_alerts: list[dict] = field(default_factory=list)

    # Goal text shown to agent
    goal: str = ""


# ══════════════════════════════════════════════════════════════
#  SCENARIO 1 — EASY: Bad Deploy on Payment Service
# ══════════════════════════════════════════════════════════════

SCENARIO_EASY = ScenarioConfig(
    scenario_id="easy_bad_deploy",
    title="Bad Deploy — Payment Service Latency Spike",
    description=(
        "A recent deployment to the payment-api service introduced a "
        "regression causing response times to spike to 5x normal levels. "
        "A single PagerDuty alert has fired. The agent must diagnose the "
        "issue, rollback the deploy, and communicate status."
    ),
    difficulty="easy",
    max_steps=15,
    services=[
        {"name": "payment-api", "status": "degraded"},
        {"name": "user-service", "status": "healthy"},
        {"name": "frontend", "status": "healthy"},
        {"name": "database-primary", "status": "healthy"},
    ],
    teams=["platform-team", "payments-team", "database-team", "frontend-team"],
    initial_alerts=[
        {
            "alert_id": "ALT-001",
            "service": "payment-api",
            "severity": "high",
            "message": "P95 latency exceeded 2000ms threshold (current: 4850ms). Started 8 minutes ago after deploy v2.14.3.",
            "timestamp": "2025-03-15T14:22:00Z",
            "acknowledged": False,
        }
    ],
    initial_metrics={
        "payment-api": {
            "cpu_percent": 78.5,
            "memory_percent": 62.0,
            "latency_ms": 4850.0,
            "error_rate_percent": 12.3,
            "requests_per_second": 450.0,
            "status": "degraded",
        },
        "user-service": {
            "cpu_percent": 22.0,
            "memory_percent": 45.0,
            "latency_ms": 85.0,
            "error_rate_percent": 0.1,
            "requests_per_second": 1200.0,
            "status": "healthy",
        },
        "frontend": {
            "cpu_percent": 15.0,
            "memory_percent": 35.0,
            "latency_ms": 120.0,
            "error_rate_percent": 0.5,
            "requests_per_second": 3000.0,
            "status": "healthy",
        },
        "database-primary": {
            "cpu_percent": 30.0,
            "memory_percent": 55.0,
            "latency_ms": 12.0,
            "error_rate_percent": 0.0,
            "requests_per_second": 5000.0,
            "status": "healthy",
        },
    },
    service_logs={
        "payment-api": [
            {"timestamp": "2025-03-15T14:15:00Z", "level": "info", "message": "Deploy v2.14.3 started by CI/CD pipeline"},
            {"timestamp": "2025-03-15T14:16:30Z", "level": "info", "message": "Deploy v2.14.3 completed. 4 pods rolled."},
            {"timestamp": "2025-03-15T14:18:00Z", "level": "warn", "message": "Slow query detected in new PaymentProcessor.validate() — avg 1200ms"},
            {"timestamp": "2025-03-15T14:19:00Z", "level": "error", "message": "Request timeout: POST /api/v1/payments — 5002ms"},
            {"timestamp": "2025-03-15T14:20:00Z", "level": "error", "message": "Connection pool exhaustion in PaymentProcessor — new N+1 query pattern detected in v2.14.3"},
            {"timestamp": "2025-03-15T14:22:00Z", "level": "critical", "message": "P95 latency at 4850ms. Previous deploy v2.14.2 had P95 of 180ms."},
        ],
        "user-service": [
            {"timestamp": "2025-03-15T14:20:00Z", "level": "info", "message": "All health checks passing. No anomalies."},
        ],
        "frontend": [
            {"timestamp": "2025-03-15T14:21:00Z", "level": "warn", "message": "Increased timeout errors from payment-api upstream"},
        ],
        "database-primary": [
            {"timestamp": "2025-03-15T14:19:00Z", "level": "info", "message": "Query volume normal. No slow queries from DB perspective."},
        ],
    },
    root_cause_service="payment-api",
    root_cause_description="Bad deploy v2.14.3 introduced N+1 query pattern in PaymentProcessor.validate() causing latency spike",
    correct_remediations=[
        {"target": "payment-api", "action": "rollback", "description": "Rollback to v2.14.2"},
    ],
    correct_escalation_team="payments-team",
    cascade_triggers=[
        {
            "trigger_step": 10,
            "alert": {
                "alert_id": "ALT-002",
                "service": "frontend",
                "severity": "medium",
                "message": "Increased error rate on checkout page due to payment-api timeouts",
                "timestamp": "2025-03-15T14:30:00Z",
                "acknowledged": False,
            },
            "metric_changes": {
                "frontend": {"error_rate_percent": 8.5, "status": "degraded"},
            },
        }
    ],
    red_herring_alerts=[],
    goal=(
        "INCIDENT ALERT: Payment API service is experiencing high latency (P95: 4850ms). "
        "A deploy occurred 8 minutes ago. Diagnose the root cause, take appropriate "
        "remediation action, and communicate status to stakeholders. "
        "Available actions: diagnose <service>, remediate <service> (with parameters like "
        "'rollback', 'restart', 'scale-up'), acknowledge <alert_id>, escalate <team>, "
        "communicate <message>, resolve <root_cause_summary>."
    ),
)


# ══════════════════════════════════════════════════════════════
#  SCENARIO 2 — MEDIUM: Database Connection Pool Exhaustion
# ══════════════════════════════════════════════════════════════

SCENARIO_MEDIUM = ScenarioConfig(
    scenario_id="medium_db_pool",
    title="Database Connection Pool Exhaustion — Multi-Service Impact",
    description=(
        "The database connection pool is exhausted due to a leaked connection "
        "bug in the order-service. This causes failures in 3 dependent services "
        "(payment-api, inventory-service, order-service). Multiple alerts fire. "
        "The agent must identify the root cause (order-service leak) vs symptoms."
    ),
    difficulty="medium",
    max_steps=20,
    services=[
        {"name": "order-service", "status": "degraded"},
        {"name": "payment-api", "status": "degraded"},
        {"name": "inventory-service", "status": "degraded"},
        {"name": "database-primary", "status": "degraded"},
        {"name": "user-service", "status": "healthy"},
        {"name": "cache-service", "status": "healthy"},
    ],
    teams=["platform-team", "payments-team", "orders-team", "database-team", "infrastructure-team"],
    initial_alerts=[
        {
            "alert_id": "ALT-101",
            "service": "payment-api",
            "severity": "high",
            "message": "Database connection errors — 45% of queries failing with 'too many connections'",
            "timestamp": "2025-03-15T09:00:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-102",
            "service": "inventory-service",
            "severity": "high",
            "message": "Unable to acquire database connection. Connection pool exhausted.",
            "timestamp": "2025-03-15T09:01:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-103",
            "service": "database-primary",
            "severity": "critical",
            "message": "Connection count at 495/500 (99%). Approaching hard limit.",
            "timestamp": "2025-03-15T09:02:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-104",
            "service": "order-service",
            "severity": "medium",
            "message": "Increased error rate on order creation endpoint (38% failure rate)",
            "timestamp": "2025-03-15T09:01:30Z",
            "acknowledged": False,
        },
    ],
    initial_metrics={
        "order-service": {
            "cpu_percent": 45.0,
            "memory_percent": 72.0,
            "latency_ms": 3200.0,
            "error_rate_percent": 38.0,
            "requests_per_second": 200.0,
            "status": "degraded",
        },
        "payment-api": {
            "cpu_percent": 35.0,
            "memory_percent": 58.0,
            "latency_ms": 2800.0,
            "error_rate_percent": 45.0,
            "requests_per_second": 150.0,
            "status": "degraded",
        },
        "inventory-service": {
            "cpu_percent": 28.0,
            "memory_percent": 50.0,
            "latency_ms": 1500.0,
            "error_rate_percent": 52.0,
            "requests_per_second": 300.0,
            "status": "degraded",
        },
        "database-primary": {
            "cpu_percent": 88.0,
            "memory_percent": 75.0,
            "latency_ms": 450.0,
            "error_rate_percent": 5.0,
            "requests_per_second": 8000.0,
            "status": "degraded",
        },
        "user-service": {
            "cpu_percent": 20.0,
            "memory_percent": 40.0,
            "latency_ms": 95.0,
            "error_rate_percent": 0.2,
            "requests_per_second": 1000.0,
            "status": "healthy",
        },
        "cache-service": {
            "cpu_percent": 15.0,
            "memory_percent": 60.0,
            "latency_ms": 5.0,
            "error_rate_percent": 0.0,
            "requests_per_second": 15000.0,
            "status": "healthy",
        },
    },
    service_logs={
        "order-service": [
            {"timestamp": "2025-03-15T08:30:00Z", "level": "info", "message": "Deploy v3.8.1 completed (new bulk-order feature)"},
            {"timestamp": "2025-03-15T08:45:00Z", "level": "warn", "message": "DB connection pool usage at 80% — higher than usual"},
            {"timestamp": "2025-03-15T08:50:00Z", "level": "warn", "message": "BulkOrderProcessor: creating new DB connection per item (not returning to pool)"},
            {"timestamp": "2025-03-15T08:55:00Z", "level": "error", "message": "WARNING: Connection leak detected — 120 connections held by order-service (normal: 20)"},
            {"timestamp": "2025-03-15T09:00:00Z", "level": "critical", "message": "Connection pool near limit. order-service holding 380 of 495 active connections."},
        ],
        "payment-api": [
            {"timestamp": "2025-03-15T09:00:00Z", "level": "error", "message": "Cannot acquire DB connection — pool exhausted. Failing payment processing."},
            {"timestamp": "2025-03-15T09:01:00Z", "level": "error", "message": "45% of transactions failing. No internal code changes recently."},
        ],
        "inventory-service": [
            {"timestamp": "2025-03-15T09:00:30Z", "level": "error", "message": "Connection timeout after 30s. Pool reports 0 available connections."},
            {"timestamp": "2025-03-15T09:01:00Z", "level": "error", "message": "Stock check failures cascading. No code changes in inventory-service."},
        ],
        "database-primary": [
            {"timestamp": "2025-03-15T08:50:00Z", "level": "warn", "message": "Active connections climbing: 350 → 420 → 480 in last 20 min"},
            {"timestamp": "2025-03-15T09:00:00Z", "level": "critical", "message": "Connection count: 495/500. Top consumer: order-service (380 connections)"},
            {"timestamp": "2025-03-15T09:02:00Z", "level": "critical", "message": "ALERT: Will hit hard limit at current rate. Recommend identifying leak source."},
        ],
        "user-service": [
            {"timestamp": "2025-03-15T09:00:00Z", "level": "info", "message": "Service healthy. Using cached auth tokens, minimal DB usage."},
        ],
        "cache-service": [
            {"timestamp": "2025-03-15T09:00:00Z", "level": "info", "message": "Cache hit rate 94%. All operations normal."},
        ],
    },
    root_cause_service="order-service",
    root_cause_description="Connection leak in BulkOrderProcessor (deploy v3.8.1) — not returning connections to pool, exhausting database connection limit",
    correct_remediations=[
        {"target": "order-service", "action": "restart", "description": "Restart order-service to release leaked connections"},
        {"target": "order-service", "action": "rollback", "description": "Rollback to v3.8.0 to fix the leak permanently"},
    ],
    correct_escalation_team="orders-team",
    cascade_triggers=[
        {
            "trigger_step": 12,
            "alert": {
                "alert_id": "ALT-105",
                "service": "database-primary",
                "severity": "critical",
                "message": "Connection limit reached (500/500). All new connections rejected.",
                "timestamp": "2025-03-15T09:15:00Z",
                "acknowledged": False,
            },
            "metric_changes": {
                "database-primary": {"error_rate_percent": 25.0, "status": "down"},
                "payment-api": {"error_rate_percent": 95.0, "status": "down"},
                "inventory-service": {"error_rate_percent": 95.0, "status": "down"},
            },
        }
    ],
    red_herring_alerts=[],
    goal=(
        "MULTI-SERVICE INCIDENT: Multiple services reporting database connection failures. "
        "Payment-api, inventory-service, and order-service are all degraded. Database is at "
        "99% connection capacity. Identify which service is the ROOT CAUSE (not just a symptom), "
        "take remediation actions in the correct order, escalate to the appropriate team, "
        "and communicate status. Warning: fixing symptoms without addressing root cause will "
        "not resolve the incident."
    ),
)


# ══════════════════════════════════════════════════════════════
#  SCENARIO 3 — HARD: Cascading Failure + Red Herrings
# ══════════════════════════════════════════════════════════════

SCENARIO_HARD = ScenarioConfig(
    scenario_id="hard_cascade",
    title="Memory Leak Cascade with Red Herring Alerts",
    description=(
        "A memory leak in the cache-service is causing cascading failures. "
        "The cache starts evicting keys aggressively, causing a thundering herd "
        "to the database. Meanwhile, unrelated alerts from a scheduled CDN certificate "
        "rotation add noise. The agent must filter noise, find the true root cause, "
        "coordinate multiple teams, and execute a multi-step remediation."
    ),
    difficulty="hard",
    max_steps=25,
    services=[
        {"name": "cache-service", "status": "degraded"},
        {"name": "api-gateway", "status": "degraded"},
        {"name": "product-service", "status": "degraded"},
        {"name": "search-service", "status": "degraded"},
        {"name": "database-primary", "status": "degraded"},
        {"name": "database-replica", "status": "healthy"},
        {"name": "cdn-edge", "status": "degraded"},
        {"name": "auth-service", "status": "healthy"},
    ],
    teams=[
        "platform-team", "infrastructure-team", "database-team",
        "cache-team", "search-team", "security-team", "cdn-team",
    ],
    initial_alerts=[
        {
            "alert_id": "ALT-201",
            "service": "api-gateway",
            "severity": "critical",
            "message": "Error rate at 35%. Upstream services timing out. Customer impact confirmed.",
            "timestamp": "2025-03-15T03:00:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-202",
            "service": "database-primary",
            "severity": "critical",
            "message": "CPU at 95%. QPS 3x normal. Thundering herd pattern detected.",
            "timestamp": "2025-03-15T03:01:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-203",
            "service": "product-service",
            "severity": "high",
            "message": "Cache miss rate 92% (normal: 15%). All requests hitting DB.",
            "timestamp": "2025-03-15T03:00:30Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-204",
            "service": "cdn-edge",
            "severity": "medium",
            "message": "TLS certificate rotation in progress. Intermittent 503s on edge nodes.",
            "timestamp": "2025-03-15T02:55:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-205",
            "service": "search-service",
            "severity": "high",
            "message": "Search index queries timing out. Cache layer not responding.",
            "timestamp": "2025-03-15T03:02:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-206",
            "service": "cdn-edge",
            "severity": "low",
            "message": "Scheduled maintenance: CDN certificate rotation window 02:45-03:15 UTC.",
            "timestamp": "2025-03-15T02:45:00Z",
            "acknowledged": False,
        },
    ],
    initial_metrics={
        "cache-service": {
            "cpu_percent": 45.0,
            "memory_percent": 97.5,
            "latency_ms": 850.0,
            "error_rate_percent": 8.0,
            "requests_per_second": 25000.0,
            "status": "degraded",
        },
        "api-gateway": {
            "cpu_percent": 72.0,
            "memory_percent": 55.0,
            "latency_ms": 3500.0,
            "error_rate_percent": 35.0,
            "requests_per_second": 5000.0,
            "status": "degraded",
        },
        "product-service": {
            "cpu_percent": 60.0,
            "memory_percent": 48.0,
            "latency_ms": 4200.0,
            "error_rate_percent": 28.0,
            "requests_per_second": 800.0,
            "status": "degraded",
        },
        "search-service": {
            "cpu_percent": 55.0,
            "memory_percent": 52.0,
            "latency_ms": 5000.0,
            "error_rate_percent": 40.0,
            "requests_per_second": 400.0,
            "status": "degraded",
        },
        "database-primary": {
            "cpu_percent": 95.0,
            "memory_percent": 82.0,
            "latency_ms": 1200.0,
            "error_rate_percent": 15.0,
            "requests_per_second": 20000.0,
            "status": "degraded",
        },
        "database-replica": {
            "cpu_percent": 40.0,
            "memory_percent": 60.0,
            "latency_ms": 50.0,
            "error_rate_percent": 0.0,
            "requests_per_second": 2000.0,
            "status": "healthy",
        },
        "cdn-edge": {
            "cpu_percent": 25.0,
            "memory_percent": 30.0,
            "latency_ms": 180.0,
            "error_rate_percent": 3.0,
            "requests_per_second": 50000.0,
            "status": "degraded",
        },
        "auth-service": {
            "cpu_percent": 18.0,
            "memory_percent": 35.0,
            "latency_ms": 45.0,
            "error_rate_percent": 0.1,
            "requests_per_second": 3000.0,
            "status": "healthy",
        },
    },
    service_logs={
        "cache-service": [
            {"timestamp": "2025-03-15T02:00:00Z", "level": "info", "message": "Memory usage 78%. Normal operation."},
            {"timestamp": "2025-03-15T02:30:00Z", "level": "warn", "message": "Memory usage 88%. Eviction rate increasing."},
            {"timestamp": "2025-03-15T02:45:00Z", "level": "warn", "message": "Memory leak suspected: RSS growing 2GB/hour. No TTL expirations freeing memory."},
            {"timestamp": "2025-03-15T02:50:00Z", "level": "error", "message": "Memory at 95%. Aggressive LRU eviction started. Cache hit rate dropping."},
            {"timestamp": "2025-03-15T02:55:00Z", "level": "critical", "message": "Memory at 97%. Evicting hot keys. Cache hit rate: 8%. All traffic falling through to DB."},
            {"timestamp": "2025-03-15T03:00:00Z", "level": "critical", "message": "MEMORY LEAK CONFIRMED: session_store module leaking — allocated objects not freed after TTL expiry. Introduced in cache-service v5.2.0 (deployed 6 hours ago)."},
        ],
        "api-gateway": [
            {"timestamp": "2025-03-15T03:00:00Z", "level": "error", "message": "Upstream timeout rate 35%. product-service and search-service not responding within SLA."},
            {"timestamp": "2025-03-15T03:01:00Z", "level": "warn", "message": "Circuit breaker OPEN for product-service. Returning cached 504s."},
        ],
        "product-service": [
            {"timestamp": "2025-03-15T03:00:00Z", "level": "error", "message": "Cache miss rate 92%. Every request hitting database."},
            {"timestamp": "2025-03-15T03:00:30Z", "level": "error", "message": "DB queries taking 1200ms (normal: 15ms). Thundering herd from cache misses."},
        ],
        "search-service": [
            {"timestamp": "2025-03-15T03:01:00Z", "level": "error", "message": "Search cache empty. Falling back to DB full-text search. Queries timing out."},
            {"timestamp": "2025-03-15T03:02:00Z", "level": "error", "message": "Search results unavailable. Depends on cache-service for index."},
        ],
        "database-primary": [
            {"timestamp": "2025-03-15T02:55:00Z", "level": "warn", "message": "QPS spiking: 5000 → 12000 → 20000 in 10 minutes. Not caused by user traffic growth."},
            {"timestamp": "2025-03-15T03:00:00Z", "level": "critical", "message": "CPU at 95%. Query queue depth: 500. Cause: cache layer not absorbing read traffic."},
            {"timestamp": "2025-03-15T03:01:00Z", "level": "error", "message": "Slow query log flooded. All queries are simple reads that should be cached."},
        ],
        "database-replica": [
            {"timestamp": "2025-03-15T03:00:00Z", "level": "info", "message": "Replica healthy. Replication lag: 2ms. Not receiving direct application traffic."},
        ],
        "cdn-edge": [
            {"timestamp": "2025-03-15T02:45:00Z", "level": "info", "message": "SCHEDULED: TLS certificate rotation started. Expected 503s for ~30 min."},
            {"timestamp": "2025-03-15T02:50:00Z", "level": "info", "message": "Certificate rotation 60% complete. 12 of 20 edge nodes updated."},
            {"timestamp": "2025-03-15T03:00:00Z", "level": "info", "message": "Certificate rotation 85% complete. Remaining 503s are expected."},
        ],
        "auth-service": [
            {"timestamp": "2025-03-15T03:00:00Z", "level": "info", "message": "All auth checks passing. Service healthy."},
        ],
    },
    root_cause_service="cache-service",
    root_cause_description="Memory leak in session_store module (cache-service v5.2.0) causing memory exhaustion, aggressive eviction, cache miss thundering herd to database",
    correct_remediations=[
        {"target": "cache-service", "action": "restart", "description": "Restart cache-service to free leaked memory immediately"},
        {"target": "cache-service", "action": "rollback", "description": "Rollback to cache-service v5.1.x to fix the memory leak"},
        {"target": "database-primary", "action": "scale-up", "description": "Temporarily scale up DB to handle load during cache warm-up"},
    ],
    correct_escalation_team="cache-team",
    cascade_triggers=[
        {
            "trigger_step": 8,
            "alert": {
                "alert_id": "ALT-207",
                "service": "database-primary",
                "severity": "critical",
                "message": "Database CPU at 99%. Risk of complete database failure.",
                "timestamp": "2025-03-15T03:10:00Z",
                "acknowledged": False,
            },
            "metric_changes": {
                "database-primary": {"cpu_percent": 99.0, "error_rate_percent": 35.0},
            },
        },
        {
            "trigger_step": 15,
            "alert": {
                "alert_id": "ALT-208",
                "service": "api-gateway",
                "severity": "critical",
                "message": "TOTAL OUTAGE: api-gateway returning 503 for all requests.",
                "timestamp": "2025-03-15T03:20:00Z",
                "acknowledged": False,
            },
            "metric_changes": {
                "api-gateway": {"error_rate_percent": 100.0, "status": "down"},
                "product-service": {"error_rate_percent": 100.0, "status": "down"},
                "search-service": {"error_rate_percent": 100.0, "status": "down"},
            },
        },
    ],
    red_herring_alerts=[
        {
            "alert_id": "ALT-204",
            "service": "cdn-edge",
            "severity": "medium",
            "message": "TLS certificate rotation in progress. Intermittent 503s on edge nodes.",
            "timestamp": "2025-03-15T02:55:00Z",
            "acknowledged": False,
        },
        {
            "alert_id": "ALT-206",
            "service": "cdn-edge",
            "severity": "low",
            "message": "Scheduled maintenance: CDN certificate rotation window 02:45-03:15 UTC.",
            "timestamp": "2025-03-15T02:45:00Z",
            "acknowledged": False,
        },
    ],
    goal=(
        "CRITICAL INCIDENT: Multiple services are down or degraded. API gateway error rate "
        "is at 35% and climbing. Database CPU is at 95% with 3x normal query volume. "
        "Product and search services have 90%+ cache miss rates. There are also CDN alerts "
        "that may or may not be related. Your job: triage ALL alerts, identify the TRUE root "
        "cause (not symptoms), filter out unrelated noise, execute a multi-step remediation "
        "plan, escalate to the correct team(s), and communicate comprehensive status updates. "
        "WARNING: This is a cascading failure — time pressure is real. Treating symptoms "
        "without fixing root cause will make things worse."
    ),
)


# ──────────────────────────────────────────────────────────────
# Scenario Registry
# ──────────────────────────────────────────────────────────────

SCENARIOS: dict[str, ScenarioConfig] = {
    "easy_bad_deploy": SCENARIO_EASY,
    "medium_db_pool": SCENARIO_MEDIUM,
    "hard_cascade": SCENARIO_HARD,
}

TASK_IDS = ["easy_bad_deploy", "medium_db_pool", "hard_cascade"]
