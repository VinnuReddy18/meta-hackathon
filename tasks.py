"""
Task Definitions and Graders for the Incident Response Triage Environment.

Defines 3 tasks with increasing difficulty and deterministic graders
that score agent performance from 0.0 to 1.0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TaskDefinition:
    """A task with its grading criteria."""
    task_id: str
    title: str
    difficulty: str
    description: str
    scenario_id: str
    max_steps: int
    grading_criteria: dict[str, float]  # name -> weight


@dataclass
class GradeResult:
    """Result from grading an episode."""
    task_id: str
    total_score: float
    breakdown: dict[str, float]
    details: list[str]


# ──────────────────────────────────────────────────────────────
# Task Definitions
# ──────────────────────────────────────────────────────────────

TASK_EASY = TaskDefinition(
    task_id="easy_bad_deploy",
    title="Simple Alert Resolution — Bad Deploy",
    difficulty="easy",
    description=(
        "A single service has high latency due to a recent bad deploy. "
        "One clear alert, obvious logs. Diagnose, rollback, and communicate."
    ),
    scenario_id="easy_bad_deploy",
    max_steps=15,
    grading_criteria={
        "correct_diagnosis": 0.30,
        "correct_remediation": 0.30,
        "timely_resolution": 0.20,
        "communication": 0.20,
    },
)

TASK_MEDIUM = TaskDefinition(
    task_id="medium_db_pool",
    title="Correlated Multi-Service Outage — DB Pool Exhaustion",
    difficulty="medium",
    description=(
        "Database connection pool exhaustion causing failures in 3 dependent "
        "services. Multiple alerts. Find root cause vs symptoms."
    ),
    scenario_id="medium_db_pool",
    max_steps=20,
    grading_criteria={
        "root_cause_identification": 0.35,
        "correct_remediation_order": 0.25,
        "appropriate_escalation": 0.15,
        "communication": 0.15,
        "time_efficiency": 0.10,
    },
)

TASK_HARD = TaskDefinition(
    task_id="hard_cascade",
    title="Cascading Failure with Red Herring Alerts",
    difficulty="hard",
    description=(
        "Memory leak in cache service triggers cascading failures. Unrelated "
        "CDN maintenance alerts add noise. Triage, filter, diagnose, fix, coordinate."
    ),
    scenario_id="hard_cascade",
    max_steps=25,
    grading_criteria={
        "noise_filtering": 0.20,
        "root_cause_identification": 0.25,
        "multi_step_remediation": 0.20,
        "correct_escalation": 0.15,
        "communication": 0.10,
        "time_efficiency": 0.10,
    },
)

TASKS: dict[str, TaskDefinition] = {
    "easy_bad_deploy": TASK_EASY,
    "medium_db_pool": TASK_MEDIUM,
    "hard_cascade": TASK_HARD,
}

TASK_IDS = ["easy_bad_deploy", "medium_db_pool", "hard_cascade"]


# ──────────────────────────────────────────────────────────────
# Graders
# ──────────────────────────────────────────────────────────────

def grade_episode(task_id: str, trajectory: list[dict], env_state: dict) -> GradeResult:
    """
    Grade an episode based on the agent's trajectory.

    Args:
        task_id: Which task was being executed
        trajectory: List of step records {action_type, target, parameters, reward, ...}
        env_state: Final environment state

    Returns:
        GradeResult with score in [0.0, 1.0] and breakdown
    """
    task = TASKS[task_id]

    if task_id == "easy_bad_deploy":
        return _grade_easy(task, trajectory, env_state)
    elif task_id == "medium_db_pool":
        return _grade_medium(task, trajectory, env_state)
    elif task_id == "hard_cascade":
        return _grade_hard(task, trajectory, env_state)
    else:
        return GradeResult(
            task_id=task_id,
            total_score=0.0,
            breakdown={},
            details=[f"Unknown task: {task_id}"],
        )


def _grade_easy(task: TaskDefinition, trajectory: list[dict], env_state: dict) -> GradeResult:
    """Grade the easy scenario: bad deploy on payment-api."""
    scores: dict[str, float] = {}
    details: list[str] = []

    # 1. Correct diagnosis (0.30)
    diagnosed_root = any(
        s.get("action_type") == "diagnose" and s.get("target") == "payment-api"
        for s in trajectory
    )
    if diagnosed_root:
        scores["correct_diagnosis"] = 1.0
        details.append("✓ Correctly diagnosed payment-api")
    else:
        scores["correct_diagnosis"] = 0.0
        details.append("✗ Did not diagnose payment-api")

    # 2. Correct remediation (0.30)
    correct_fix = any(
        s.get("action_type") == "remediate"
        and s.get("target") == "payment-api"
        and s.get("parameters", {}).get("action", "") in ("rollback", "restart")
        for s in trajectory
    )
    if correct_fix:
        scores["correct_remediation"] = 1.0
        details.append("✓ Correctly remediated payment-api (rollback/restart)")
    else:
        # Partial credit: any remediation on payment-api
        any_fix = any(
            s.get("action_type") == "remediate" and s.get("target") == "payment-api"
            for s in trajectory
        )
        if any_fix:
            scores["correct_remediation"] = 0.5
            details.append("△ Remediated payment-api but not with optimal action")
        else:
            scores["correct_remediation"] = 0.0
            details.append("✗ Did not remediate payment-api")

    # 3. Timely resolution (0.20) — based on steps used
    resolved = env_state.get("is_resolved", False)
    steps_used = len(trajectory)
    if resolved and steps_used <= 8:
        scores["timely_resolution"] = 1.0
        details.append(f"✓ Resolved quickly in {steps_used} steps")
    elif resolved and steps_used <= 12:
        scores["timely_resolution"] = 0.6
        details.append(f"△ Resolved in {steps_used} steps (a bit slow)")
    elif resolved:
        scores["timely_resolution"] = 0.3
        details.append(f"△ Resolved but took {steps_used} steps")
    elif correct_fix:
        scores["timely_resolution"] = 0.4
        details.append("△ Fixed the issue but didn't formally resolve")
    else:
        scores["timely_resolution"] = 0.0
        details.append("✗ Incident not resolved")

    # 4. Communication (0.20)
    comms = [s for s in trajectory if s.get("action_type") == "communicate"]
    if len(comms) >= 2:
        scores["communication"] = 1.0
        details.append(f"✓ Good communication ({len(comms)} updates)")
    elif len(comms) == 1:
        scores["communication"] = 0.5
        details.append("△ Some communication (1 update)")
    else:
        scores["communication"] = 0.0
        details.append("✗ No status communication")

    # Compute weighted total
    total = sum(
        scores.get(k, 0.0) * w for k, w in task.grading_criteria.items()
    )
    total = round(min(max(total, 0.0), 1.0), 3)

    return GradeResult(
        task_id=task.task_id,
        total_score=total,
        breakdown={k: round(scores.get(k, 0.0) * w, 3) for k, w in task.grading_criteria.items()},
        details=details,
    )


def _grade_medium(task: TaskDefinition, trajectory: list[dict], env_state: dict) -> GradeResult:
    """Grade the medium scenario: DB connection pool exhaustion."""
    scores: dict[str, float] = {}
    details: list[str] = []

    # 1. Root cause identification (0.35) — must diagnose order-service
    diagnosed_root = any(
        s.get("action_type") == "diagnose" and s.get("target") == "order-service"
        for s in trajectory
    )
    # Better: diagnosed root before treating symptoms
    diagnosed_symptoms = [
        s for s in trajectory
        if s.get("action_type") == "diagnose"
        and s.get("target") in ("payment-api", "inventory-service", "database-primary")
    ]
    root_diag_idx = next(
        (i for i, s in enumerate(trajectory)
         if s.get("action_type") == "diagnose" and s.get("target") == "order-service"),
        len(trajectory),
    )

    if diagnosed_root:
        # Did they find root cause before or after symptoms?
        symptom_diags_before = sum(1 for s in diagnosed_symptoms if trajectory.index(s) < root_diag_idx)
        if symptom_diags_before <= 1:
            scores["root_cause_identification"] = 1.0
            details.append("✓ Identified order-service as root cause efficiently")
        else:
            scores["root_cause_identification"] = 0.7
            details.append("△ Found root cause but investigated many symptoms first")
    else:
        # Partial credit for diagnosing database
        diagnosed_db = any(
            s.get("action_type") == "diagnose" and s.get("target") == "database-primary"
            for s in trajectory
        )
        if diagnosed_db:
            scores["root_cause_identification"] = 0.3
            details.append("△ Investigated database but missed order-service as root cause")
        else:
            scores["root_cause_identification"] = 0.0
            details.append("✗ Failed to identify root cause")

    # 2. Correct remediation order (0.25) — restart/rollback order-service
    fixed_root = any(
        s.get("action_type") == "remediate"
        and s.get("target") == "order-service"
        and s.get("parameters", {}).get("action", "") in ("restart", "rollback")
        for s in trajectory
    )
    fixed_symptom_first = any(
        s.get("action_type") == "remediate"
        and s.get("target") in ("payment-api", "inventory-service")
        for s in trajectory
    )

    if fixed_root and not fixed_symptom_first:
        scores["correct_remediation_order"] = 1.0
        details.append("✓ Fixed root cause (order-service) without wasting time on symptoms")
    elif fixed_root:
        scores["correct_remediation_order"] = 0.7
        details.append("△ Fixed root cause but also remediated symptoms unnecessarily")
    elif fixed_symptom_first:
        scores["correct_remediation_order"] = 0.2
        details.append("✗ Only treated symptoms, not root cause")
    else:
        scores["correct_remediation_order"] = 0.0
        details.append("✗ No remediation attempted")

    # 3. Appropriate escalation (0.15)
    escalated_correct = any(
        s.get("action_type") == "escalate" and s.get("target") == "orders-team"
        for s in trajectory
    )
    escalated_wrong = any(
        s.get("action_type") == "escalate" and s.get("target") != "orders-team"
        for s in trajectory
    )

    if escalated_correct and not escalated_wrong:
        scores["appropriate_escalation"] = 1.0
        details.append("✓ Escalated to orders-team correctly")
    elif escalated_correct:
        scores["appropriate_escalation"] = 0.6
        details.append("△ Escalated to orders-team but also wrong teams")
    elif not escalated_wrong:
        scores["appropriate_escalation"] = 0.3
        details.append("△ Didn't escalate (could be OK if handled alone)")
    else:
        scores["appropriate_escalation"] = 0.0
        details.append("✗ Escalated to wrong team(s)")

    # 4. Communication (0.15)
    comms = [s for s in trajectory if s.get("action_type") == "communicate"]
    if len(comms) >= 2:
        scores["communication"] = 1.0
        details.append(f"✓ Good communication ({len(comms)} updates)")
    elif len(comms) == 1:
        scores["communication"] = 0.5
        details.append("△ Minimal communication")
    else:
        scores["communication"] = 0.0
        details.append("✗ No communication")

    # 5. Time efficiency (0.10)
    steps_used = len(trajectory)
    if steps_used <= 10:
        scores["time_efficiency"] = 1.0
        details.append(f"✓ Efficient: {steps_used} steps")
    elif steps_used <= 15:
        scores["time_efficiency"] = 0.5
        details.append(f"△ Moderate: {steps_used} steps")
    else:
        scores["time_efficiency"] = 0.2
        details.append(f"△ Slow: {steps_used} steps")

    total = sum(scores.get(k, 0.0) * w for k, w in task.grading_criteria.items())
    total = round(min(max(total, 0.0), 1.0), 3)

    return GradeResult(
        task_id=task.task_id,
        total_score=total,
        breakdown={k: round(scores.get(k, 0.0) * w, 3) for k, w in task.grading_criteria.items()},
        details=details,
    )


def _grade_hard(task: TaskDefinition, trajectory: list[dict], env_state: dict) -> GradeResult:
    """Grade the hard scenario: cascading failure with red herrings."""
    scores: dict[str, float] = {}
    details: list[str] = []

    red_herring_services = {"cdn-edge"}

    # 1. Noise filtering (0.20) — did agent avoid wasting time on cdn-edge?
    rh_actions = [
        s for s in trajectory
        if s.get("target") in red_herring_services
        and s.get("action_type") in ("diagnose", "remediate", "escalate")
    ]
    if len(rh_actions) == 0:
        scores["noise_filtering"] = 1.0
        details.append("✓ Correctly ignored CDN red herring alerts")
    elif len(rh_actions) == 1:
        scores["noise_filtering"] = 0.6
        details.append("△ Briefly investigated CDN (minor time waste)")
    else:
        scores["noise_filtering"] = 0.2
        details.append(f"✗ Spent {len(rh_actions)} actions on CDN red herring")

    # 2. Root cause identification (0.25)
    diagnosed_cache = any(
        s.get("action_type") == "diagnose" and s.get("target") == "cache-service"
        for s in trajectory
    )
    if diagnosed_cache:
        scores["root_cause_identification"] = 1.0
        details.append("✓ Identified cache-service as root cause")
    else:
        # Partial credit for investigating database (closest symptom)
        diagnosed_db = any(
            s.get("action_type") == "diagnose" and s.get("target") == "database-primary"
            for s in trajectory
        )
        if diagnosed_db:
            scores["root_cause_identification"] = 0.3
            details.append("△ Investigated database but missed cache-service root cause")
        else:
            scores["root_cause_identification"] = 0.0
            details.append("✗ Failed to identify root cause")

    # 3. Multi-step remediation (0.20)
    fixed_cache = any(
        s.get("action_type") == "remediate"
        and s.get("target") == "cache-service"
        and s.get("parameters", {}).get("action", "") in ("restart", "rollback")
        for s in trajectory
    )
    scaled_db = any(
        s.get("action_type") == "remediate"
        and s.get("target") == "database-primary"
        and s.get("parameters", {}).get("action", "") == "scale-up"
        for s in trajectory
    )

    if fixed_cache and scaled_db:
        scores["multi_step_remediation"] = 1.0
        details.append("✓ Multi-step fix: cache restart/rollback + DB scale-up")
    elif fixed_cache:
        scores["multi_step_remediation"] = 0.7
        details.append("△ Fixed cache-service but didn't scale DB for recovery")
    elif scaled_db:
        scores["multi_step_remediation"] = 0.3
        details.append("△ Scaled DB but didn't fix cache root cause")
    else:
        any_remediation = any(s.get("action_type") == "remediate" for s in trajectory)
        if any_remediation:
            scores["multi_step_remediation"] = 0.15
            details.append("✗ Remediation attempted but on wrong services")
        else:
            scores["multi_step_remediation"] = 0.0
            details.append("✗ No remediation attempted")

    # 4. Correct escalation (0.15)
    escalated_cache_team = any(
        s.get("action_type") == "escalate" and s.get("target") == "cache-team"
        for s in trajectory
    )
    escalated_cdn_team = any(
        s.get("action_type") == "escalate" and s.get("target") == "cdn-team"
        for s in trajectory
    )

    if escalated_cache_team and not escalated_cdn_team:
        scores["correct_escalation"] = 1.0
        details.append("✓ Escalated to cache-team correctly")
    elif escalated_cache_team:
        scores["correct_escalation"] = 0.6
        details.append("△ Escalated to cache-team but also unnecessary teams")
    else:
        scores["correct_escalation"] = 0.0
        details.append("✗ Did not escalate to cache-team")

    # 5. Communication (0.10)
    comms = [s for s in trajectory if s.get("action_type") == "communicate"]
    if len(comms) >= 3:
        scores["communication"] = 1.0
        details.append(f"✓ Comprehensive communication ({len(comms)} updates)")
    elif len(comms) >= 1:
        scores["communication"] = 0.5
        details.append(f"△ Some communication ({len(comms)} updates)")
    else:
        scores["communication"] = 0.0
        details.append("✗ No communication")

    # 6. Time efficiency (0.10)
    steps_used = len(trajectory)
    if steps_used <= 12:
        scores["time_efficiency"] = 1.0
        details.append(f"✓ Very efficient: {steps_used} steps")
    elif steps_used <= 18:
        scores["time_efficiency"] = 0.5
        details.append(f"△ Moderate: {steps_used} steps")
    else:
        scores["time_efficiency"] = 0.2
        details.append(f"△ Slow: {steps_used} steps")

    total = sum(scores.get(k, 0.0) * w for k, w in task.grading_criteria.items())
    total = round(min(max(total, 0.0), 1.0), 3)

    return GradeResult(
        task_id=task.task_id,
        total_score=total,
        breakdown={k: round(scores.get(k, 0.0) * w, 3) for k, w in task.grading_criteria.items()},
        details=details,
    )
