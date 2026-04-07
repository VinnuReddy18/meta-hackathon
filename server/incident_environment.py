"""
Incident Response Triage Environment — Core Implementation.

Implements the OpenEnv Environment interface with step(), reset(), and state()
for the incident response triage simulation.
"""

from __future__ import annotations

import copy
import json
from typing import Any, Optional
from uuid import uuid4

from openenv.core.env_server import Environment
from openenv.core.env_server.types import Action, Observation, State

import sys
import os

# Add parent dir to path for sibling imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import (
    IncidentAction,
    IncidentObservation,
    IncidentState,
    Alert,
    ServiceMetrics,
    LogEntry,
    TimelineEvent,
    ActionType,
)
from scenarios import SCENARIOS, ScenarioConfig
from reward import compute_step_reward
from tasks import grade_episode, TASKS, TASK_IDS


class IncidentTriageEnvironment(Environment):
    """
    An OpenEnv environment simulating on-call incident response triage.

    The agent receives alerts, investigates services, takes remediation
    actions, communicates status, and resolves incidents. Performance
    is scored across multiple dimensions including diagnosis accuracy,
    remediation correctness, communication quality, and time efficiency.
    """

    def __init__(self):
        """Initialize the environment."""
        self._state = IncidentState(episode_id=str(uuid4()), step_count=0)
        self._scenario: Optional[ScenarioConfig] = None
        self._trajectory: list[dict] = []
        self._env_data: dict[str, Any] = {}
        self._done = False
        self._total_reward = 0.0

    def reset(
        self,
        seed: Optional[int] = None,
        episode_id: Optional[str] = None,
        task_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Observation:
        """
        Reset the environment with a specific task/scenario.

        Args:
            seed: Optional random seed (unused — scenarios are deterministic)
            episode_id: Optional episode identifier
            task_id: Which task to load (easy_bad_deploy, medium_db_pool, hard_cascade)
            **kwargs: Additional reset options

        Returns:
            Initial observation with alerts, metrics, and goal
        """
        # Default to easy task if not specified
        if task_id is None:
            task_id = kwargs.get("task_id", TASK_IDS[0])

        if task_id not in SCENARIOS:
            # Return error observation
            return IncidentObservation(
                done=True,
                reward=0.0,
                metadata={"error": f"Unknown task_id: {task_id}. Valid: {TASK_IDS}"},
                goal=f"ERROR: Unknown task_id: {task_id}",
            )

        self._scenario = SCENARIOS[task_id]
        self._state = IncidentState(
            episode_id=episode_id or str(uuid4()),
            step_count=0,
            task_id=task_id,
            elapsed_time_minutes=0,
            incident_severity=self._scenario.initial_alerts[0]["severity"] if self._scenario.initial_alerts else "medium",
            is_resolved=False,
            root_cause_identified=False,
            total_reward=0.0,
        )
        self._trajectory = []
        self._done = False
        self._total_reward = 0.0

        # Deep copy scenario data so we can mutate it
        self._env_data = {
            "alerts": copy.deepcopy(self._scenario.initial_alerts),
            "metrics": copy.deepcopy(self._scenario.initial_metrics),
            "revealed_logs": [],
            "timeline": [
                {
                    "timestamp": self._scenario.initial_alerts[0]["timestamp"] if self._scenario.initial_alerts else "",
                    "event_type": "incident_start",
                    "description": f"Incident opened: {self._scenario.title}",
                    "actor": "system",
                }
            ],
            "communications": [],
            "diagnosed_services": set(),
            "acknowledged_alerts": set(),
            "remediations_done": [],
            "escalations": [],
            "is_resolved": False,
            "cascade_triggered": set(),
        }

        return self._build_observation()

    def step(
        self,
        action: Action,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> Observation:
        """
        Execute a step in the environment.

        Args:
            action: The IncidentAction to execute
            timeout_s: Optional timeout (unused)
            **kwargs: Additional arguments

        Returns:
            Observation after executing the action
        """
        if self._done:
            return IncidentObservation(
                done=True,
                reward=0.0,
                metadata={"info": "Episode already done. Call reset() to start a new episode."},
                goal=self._scenario.goal if self._scenario else "",
            )

        if self._scenario is None:
            return IncidentObservation(
                done=True,
                reward=0.0,
                metadata={"error": "No scenario loaded. Call reset() first."},
                goal="",
            )

        self._state.step_count += 1
        self._state.elapsed_time_minutes += 5  # Each step = 5 minutes of incident time

        # Parse the action
        action_type, target, parameters, error = self._parse_action(action)

        if error:
            obs = self._build_observation()
            obs.last_action_error = error
            obs.reward = -0.05
            self._total_reward += obs.reward
            self._state.total_reward = self._total_reward
            return obs

        # Compute reward
        reward, reason = compute_step_reward(
            action_type=action_type,
            target=target,
            parameters=parameters,
            scenario_config=self._scenario,
            env_state={
                "step_count": self._state.step_count,
                "diagnosed_services": self._env_data["diagnosed_services"],
                "acknowledged_alerts": self._env_data["acknowledged_alerts"],
                "remediations_done": self._env_data["remediations_done"],
                "is_resolved": self._env_data["is_resolved"],
            },
        )

        # Apply the action effects
        self._apply_action(action_type, target, parameters)

        # Record in trajectory
        self._trajectory.append({
            "step": self._state.step_count,
            "action_type": action_type,
            "target": target,
            "parameters": parameters,
            "reward": reward,
            "reason": reason,
        })

        # Add to timeline
        self._env_data["timeline"].append({
            "timestamp": f"T+{self._state.elapsed_time_minutes}min",
            "event_type": action_type,
            "description": f"{action_type} {target}: {reason}",
            "actor": "agent",
        })

        # Check for cascade triggers
        self._check_cascades()

        # Check if episode is done
        if action_type == "resolve":
            self._done = True
            self._env_data["is_resolved"] = True
            self._state.is_resolved = True

        if self._state.step_count >= self._scenario.max_steps:
            self._done = True

        self._total_reward += reward
        self._state.total_reward = self._total_reward

        # Build observation
        obs = self._build_observation()
        obs.reward = reward
        obs.done = self._done

        # If done, add grade info to metadata
        if self._done:
            grade = grade_episode(
                self._state.task_id,
                self._trajectory,
                {
                    "is_resolved": self._env_data["is_resolved"],
                    "root_cause_identified": self._state.root_cause_identified,
                },
            )
            obs.metadata = {
                "grade": {
                    "total_score": grade.total_score,
                    "breakdown": grade.breakdown,
                    "details": grade.details,
                },
                "total_reward": self._total_reward,
                "steps_used": self._state.step_count,
                "reason": reason,
            }
        else:
            obs.metadata = {"reason": reason}

        return obs

    async def step_async(
        self,
        action: Action,
        timeout_s: Optional[float] = None,
        **kwargs: Any,
    ) -> Observation:
        """Async step for WebSocket handler."""
        return self.step(action, timeout_s=timeout_s, **kwargs)

    @property
    def state(self) -> State:
        """Get current environment state."""
        return self._state

    # ──────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────

    def _parse_action(self, action: Action) -> tuple[str, str, dict, str]:
        """Parse action into components. Returns (type, target, params, error)."""
        error = ""

        if isinstance(action, IncidentAction):
            action_type = action.action_type
            target = action.target
            parameters = action.parameters if action.parameters else {}
        elif hasattr(action, "action_type"):
            action_type = getattr(action, "action_type", "")
            target = getattr(action, "target", "")
            parameters = getattr(action, "parameters", {})
        elif hasattr(action, "metadata") and isinstance(action.metadata, dict):
            action_type = action.metadata.get("action_type", "")
            target = action.metadata.get("target", "")
            parameters = action.metadata.get("parameters", {})
        else:
            action_type = ""
            target = ""
            parameters = {}
            error = f"Could not parse action: {type(action).__name__}. Use IncidentAction."

        # Validate action type
        valid_types = [e.value for e in ActionType]
        if action_type not in valid_types and not error:
            error = f"Invalid action_type '{action_type}'. Valid types: {valid_types}"

        return action_type, target, parameters, error

    def _apply_action(self, action_type: str, target: str, parameters: dict):
        """Apply side effects of an action."""
        if action_type == "diagnose":
            self._env_data["diagnosed_services"].add(target)
            # Reveal logs for the service
            if self._scenario and target in self._scenario.service_logs:
                for log in self._scenario.service_logs[target]:
                    log_entry = {
                        "timestamp": log["timestamp"],
                        "service": target,
                        "level": log["level"],
                        "message": log["message"],
                    }
                    if log_entry not in self._env_data["revealed_logs"]:
                        self._env_data["revealed_logs"].append(log_entry)
            # Check if root cause was found
            if target == self._scenario.root_cause_service:
                self._state.root_cause_identified = True

        elif action_type == "acknowledge":
            self._env_data["acknowledged_alerts"].add(target)
            # Update alert status
            for alert in self._env_data["alerts"]:
                if alert["alert_id"] == target:
                    alert["acknowledged"] = True

        elif action_type == "remediate":
            self._env_data["remediations_done"].append({
                "target": target,
                "action": parameters.get("action", parameters.get("type", "unknown")),
                "step": self._state.step_count,
            })
            # If correct remediation on root cause, improve metrics
            if target == self._scenario.root_cause_service:
                correct_actions = [r["action"] for r in self._scenario.correct_remediations if r["target"] == target]
                action_taken = parameters.get("action", parameters.get("type", ""))
                if action_taken in correct_actions:
                    self._improve_metrics()

        elif action_type == "escalate":
            self._env_data["escalations"].append({
                "team": target,
                "step": self._state.step_count,
            })

        elif action_type == "communicate":
            message = parameters.get("message", target)
            self._env_data["communications"].append({
                "message": message,
                "step": self._state.step_count,
            })

    def _check_cascades(self):
        """Check and trigger cascade effects."""
        if not self._scenario:
            return

        # Check if root cause has been fixed
        root_fixed = any(
            r["target"] == self._scenario.root_cause_service
            for r in self._env_data["remediations_done"]
        )

        if root_fixed:
            return  # No cascades if root cause is fixed

        for cascade in self._scenario.cascade_triggers:
            trigger_step = cascade["trigger_step"]
            alert_id = cascade["alert"]["alert_id"]

            if self._state.step_count >= trigger_step and alert_id not in self._env_data["cascade_triggered"]:
                self._env_data["cascade_triggered"].add(alert_id)

                # Add new alert
                self._env_data["alerts"].append(copy.deepcopy(cascade["alert"]))

                # Update metrics
                for service, changes in cascade.get("metric_changes", {}).items():
                    if service in self._env_data["metrics"]:
                        for key, value in changes.items():
                            self._env_data["metrics"][service][key] = value

                # Add to timeline
                self._env_data["timeline"].append({
                    "timestamp": f"T+{self._state.elapsed_time_minutes}min",
                    "event_type": "cascade",
                    "description": f"CASCADE: {cascade['alert']['message']}",
                    "actor": "system",
                })

    def _improve_metrics(self):
        """Improve all metrics after root cause is fixed."""
        for service, metrics in self._env_data["metrics"].items():
            if metrics.get("status") in ("degraded", "down"):
                metrics["status"] = "recovering"
                metrics["error_rate_percent"] = max(0.5, metrics.get("error_rate_percent", 0) * 0.3)
                metrics["latency_ms"] = max(50, metrics.get("latency_ms", 0) * 0.3)
                metrics["cpu_percent"] = max(20, metrics.get("cpu_percent", 0) * 0.5)

    def _build_observation(self) -> IncidentObservation:
        """Build the current observation from env_data."""
        if not self._scenario:
            return IncidentObservation(done=True, reward=0.0)

        # Convert alerts to list of dicts
        alerts_data = []
        for a in self._env_data["alerts"]:
            alerts_data.append({
                "alert_id": a["alert_id"],
                "service": a["service"],
                "severity": a["severity"],
                "message": a["message"],
                "timestamp": a["timestamp"],
                "acknowledged": a["acknowledged"],
            })

        # Convert metrics to list of dicts
        metrics_data = []
        for service, m in self._env_data["metrics"].items():
            metrics_data.append({
                "service": service,
                "cpu_percent": m["cpu_percent"],
                "memory_percent": m["memory_percent"],
                "latency_ms": m["latency_ms"],
                "error_rate_percent": m["error_rate_percent"],
                "requests_per_second": m["requests_per_second"],
                "status": m["status"],
            })

        return IncidentObservation(
            done=self._done,
            reward=0.0,
            metadata={},
            goal=self._scenario.goal,
            alerts=alerts_data,
            metrics=metrics_data,
            logs=self._env_data["revealed_logs"],
            timeline=self._env_data["timeline"],
            communication_channel=self._env_data["communications"],
            available_actions=["diagnose", "remediate", "escalate", "communicate", "acknowledge", "resolve"],
            available_services=[s["name"] for s in self._scenario.services],
            available_teams=self._scenario.teams,
            last_action_error="",
            step_number=self._state.step_count,
            max_steps=self._scenario.max_steps,
        )
