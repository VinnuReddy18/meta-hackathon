```python
"""
Incident Response Triage Environment - Data Models.

Defines the typed Action, Observation, and State models for the
incident response triage environment. These models use Pydantic
for type safety and validation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from pydantic import Field

from openenv.core.env_server.types import Action, Observation, State
from .prompts import PromptManager  # Corrected import path


# ──────────────────────────────────────────────────────────────
# Enums
# ──────────────────────────────────────────────────────────────

class ActionType(str, Enum):
    """Types of actions an agent can take during incident response."""
    DIAGNOSE = "diagnose"
    REMEDIATE = "remediate"
    ESCALATE = "escalate"
    COMMUNICATE = "communicate"
    ACKNOWLEDGE = "acknowledge"
    RESOLVE = "resolve"


class Severity(str, Enum):
    """Incident severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ServiceStatus(str, Enum):
    """Current status of a service."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    RECOVERING = "recovering"


# ──────────────────────────────────────────────────────────────
# Sub-models (plain dataclasses for embedding in Observation)
# ──────────────────────────────────────────────────────────────

@dataclass
class Alert:
    """A single alert from the monitoring system."""
    alert_id: str = ""
    service: str = ""
    severity: str = "medium"
    message: str = ""
    timestamp: str = ""
    acknowledged: bool = False


@dataclass
class ServiceMetrics:
    """Current metrics for a service."""
    service: str = ""
    cpu_percent: float = 0.0
    memory_percent: float = 0.0
    latency_ms: float = 0.0
    error_rate_percent: float = 0.0
    requests_per_second: float = 0.0
    status: str = "healthy"


@dataclass
class LogEntry:
    """A log entry from a service."""
    timestamp: str = ""
    service: str = ""
    level: str = "info"
    message: str = ""


@dataclass
class TimelineEvent:
    """An event in the incident timeline."""
    timestamp: str = ""
    event_type: str = ""
    description: str = ""
    actor: str = "system"


# ──────────────────────────────────────────────────────────────
# Core Models
# ──────────────────────────────────────────────────────────────

class IncidentAction(Action):
    """
    An action the agent takes during incident response.

    Attributes:
        action_type: The type of action (diagnose, remediate, etc.)
        target: Target service or team for the action
        parameters: Additional parameters (e.g., remediation type, message text)
    """
    action_type: str = "diagnose"
    target: str = ""
    parameters: dict = Field(default_factory=dict)

    def generate_prompt(self) -> str:
        """
        Generates a prompt for the action using the PromptManager.

        Returns:
            A formatted prompt string for the action.
        """
        prompt_manager = PromptManager()
        return prompt_manager.get_prompt(self.action_type, service=self.target)


class IncidentObservation(Observation):
    """
    What the agent observes about the current incident state.

    Attributes:
        goal: The agent's objective for this task
        alerts: Currently active alerts
        metrics: Current service metrics
        logs: Recently revealed log entries
        timeline: Full incident timeline
        communication_channel: Messages in the comms channel
        available_actions: List of valid action types
        available_services: List of services in the system
        available_teams: List of teams that can be escalated to
        last_action_error: Error from the previous action if any
        step_number: Current step number
        max_steps: Maximum allowed steps
    """
    goal: str = ""
    alerts: list = Field(default_factory=list)
    metrics: list = Field(default_factory=list)
    logs: list = Field(default_factory=list)
    timeline: list = Field(default_factory=list)
    communication_channel: list = Field(default_factory=list)
    available_actions: list = Field(default_factory=list)
    available_services: list = Field(default_factory=list)
    available_teams: list = Field(default_factory=list)
    last_action_error: str = ""
    step_number: int = 0
    max_steps: int = 20


class IncidentState(State):
    """
    Internal state tracking for the incident environment.

    Extends the base State with incident-specific metadata.
    """
    task_id: str = ""
    elapsed_time_minutes: int = 0
    incident_severity: str = "medium"
    is_resolved: bool = False
    root_cause_identified: bool = False
    total_reward: float = 0.0
```