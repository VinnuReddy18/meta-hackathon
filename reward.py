"""
Reward Function for the Incident Response Triage Environment.

Provides per-step reward signals based on the quality of the agent's
incident response actions. Rewards partial progress and penalizes
undesirable behavior.
"""

from __future__ import annotations

from typing import Any


def compute_step_reward(
    action_type: str,
    target: str,
    parameters: dict,
    scenario_config: Any,
    env_state: dict,
) -> tuple[float, str]:
    """
    Compute the reward for a single step.

    Args:
        action_type: Type of action taken
        target: Target service/team
        parameters: Action parameters
        scenario_config: The current scenario configuration
        env_state: Current environment internal state dict

    Returns:
        Tuple of (reward_value, reward_reason)
    """
    reward = 0.0
    reason = ""

    step = env_state.get("step_count", 0)
    max_steps = scenario_config.max_steps
    root_service = scenario_config.root_cause_service
    all_services = [s["name"] for s in scenario_config.services]
    diagnosed_services = env_state.get("diagnosed_services", set())
    remediations_done = env_state.get("remediations_done", [])
    correct_remediations = scenario_config.correct_remediations

    if action_type == "acknowledge":
        # Acknowledging alerts is good practice
        alert_id = target
        acknowledged_alerts = env_state.get("acknowledged_alerts", set())
        if alert_id not in acknowledged_alerts:
            reward = 0.05
            reason = f"Good: Acknowledged alert {alert_id}"
        else:
            reward = -0.02
            reason = f"Redundant: Alert {alert_id} already acknowledged"

    elif action_type == "diagnose":
        if target not in all_services:
            reward = -0.05
            reason = f"Invalid: Service '{target}' does not exist"
        elif target in diagnosed_services:
            reward = -0.03
            reason = f"Redundant: Already diagnosed {target}"
        elif target == root_service:
            reward = 0.20
            reason = f"Excellent: Diagnosed root cause service ({target})"
        elif _is_affected_service(target, scenario_config):
            reward = 0.05
            reason = f"Partial: Diagnosed affected service {target} (symptom, not root cause)"
        elif _is_red_herring(target, scenario_config):
            reward = -0.05
            reason = f"Noise: Investigated unrelated service {target}"
        else:
            reward = 0.02
            reason = f"OK: Diagnosed {target} (not directly relevant)"

    elif action_type == "remediate":
        remediation_type = parameters.get("action", parameters.get("type", ""))
        if target == root_service:
            # Check if it's the correct remediation
            correct_actions = [r["action"] for r in correct_remediations if r["target"] == target]
            if remediation_type in correct_actions:
                # Has the agent diagnosed first?
                if target in diagnosed_services:
                    reward = 0.40
                    reason = f"Excellent: Correct remediation ({remediation_type}) on root cause ({target}) after diagnosis"
                else:
                    reward = 0.25
                    reason = f"Good: Correct remediation ({remediation_type}) on root cause ({target}), but diagnosed first would be better"
            else:
                reward = 0.10
                reason = f"Partial: Acted on root cause service but '{remediation_type}' is not the ideal fix"
        elif _is_affected_service(target, scenario_config):
            reward = -0.10
            reason = f"Suboptimal: Remediating symptom ({target}) instead of root cause"
        else:
            reward = -0.15
            reason = f"Wrong: Remediating unrelated service ({target})"

    elif action_type == "escalate":
        correct_team = scenario_config.correct_escalation_team
        if target == correct_team:
            reward = 0.15
            reason = f"Good: Escalated to correct team ({target})"
        elif target in scenario_config.teams:
            reward = -0.08
            reason = f"Wrong team: Escalated to {target} (should be {correct_team})"
        else:
            reward = -0.05
            reason = f"Invalid: Team '{target}' does not exist"

    elif action_type == "communicate":
        message = parameters.get("message", target)
        if len(message) > 20:
            # Basic check: communication should mention key details
            mentions_service = root_service.lower() in message.lower()
            mentions_impact = any(w in message.lower() for w in ["impact", "customer", "degraded", "outage", "down", "investigating"])
            if mentions_service and mentions_impact:
                reward = 0.12
                reason = "Great communication: mentions affected service and impact"
            elif mentions_impact:
                reward = 0.08
                reason = "Good communication: mentions impact but not specific service"
            else:
                reward = 0.05
                reason = "OK communication: status update posted"
        else:
            reward = 0.02
            reason = "Sparse communication: message too brief"

    elif action_type == "resolve":
        summary = parameters.get("root_cause", parameters.get("summary", target))
        root_desc = scenario_config.root_cause_description.lower()
        summary_lower = summary.lower()

        # Check if key terms from root cause are mentioned
        key_terms = _extract_key_terms(root_desc)
        matched_terms = sum(1 for t in key_terms if t in summary_lower)
        match_ratio = matched_terms / max(len(key_terms), 1)

        has_fixed = len(remediations_done) > 0
        fixed_root = any(
            r["target"] == root_service for r in remediations_done
        )

        if match_ratio > 0.4 and fixed_root:
            reward = 0.30
            reason = "Excellent resolution: correct root cause identified and fixed"
        elif match_ratio > 0.2 and has_fixed:
            reward = 0.15
            reason = "Partial resolution: root cause partially correct"
        elif has_fixed:
            reward = 0.05
            reason = "Weak resolution: remediation done but root cause description is inaccurate"
        else:
            reward = -0.10
            reason = "Bad resolution: trying to resolve without fixing the issue"

    else:
        reward = -0.05
        reason = f"Unknown action type: {action_type}"

    # Time pressure penalty: after 60% of max steps, penalize each step
    step_threshold = int(max_steps * 0.6)
    if step > step_threshold:
        time_penalty = -0.02 * (step - step_threshold)
        reward += time_penalty
        if time_penalty < -0.01:
            reason += f" (time penalty: {time_penalty:.2f})"

    return round(reward, 3), reason


def _is_affected_service(target: str, scenario_config: Any) -> bool:
    """Check if a service is affected (but not the root cause)."""
    for s in scenario_config.services:
        if s["name"] == target and s["status"] != "healthy":
            return target != scenario_config.root_cause_service
    return False


def _is_red_herring(target: str, scenario_config: Any) -> bool:
    """Check if a service is only mentioned in red herring alerts."""
    rh_services = {a["service"] for a in scenario_config.red_herring_alerts}
    return target in rh_services


def _extract_key_terms(description: str) -> list[str]:
    """Extract key terms from a root cause description for matching."""
    # Remove common stop words and extract meaningful terms
    stop_words = {
        "the", "a", "an", "in", "on", "to", "for", "of", "is", "was",
        "and", "or", "not", "with", "from", "by", "at", "this", "that",
        "it", "its", "after", "causing", "caused", "due",
    }
    words = description.lower().split()
    terms = [w.strip(".,;:!?()") for w in words if len(w) > 3 and w not in stop_words]
    # Return unique terms
    return list(dict.fromkeys(terms))
