"""
Incident Response Triage Environment Client.

Provides the client for connecting to an Incident Triage Environment server.
"""

from openenv.core.env_client import EnvClient
from models import IncidentAction, IncidentObservation


class IncidentTriageEnv(EnvClient):
    """
    Client for the Incident Response Triage Environment.

    Example:
        >>> with IncidentTriageEnv(base_url="http://localhost:8000").sync() as env:
        ...     result = env.reset(task_id="easy_bad_deploy")
        ...     print(result.observation.goal)
        ...     result = env.step(IncidentAction(
        ...         action_type="diagnose",
        ...         target="payment-api",
        ...     ))
        ...     print(result.observation.logs)
    """

    def __init__(self, base_url: str = "http://localhost:8000", **kwargs):
        super().__init__(
            base_url=base_url,
            action_type=IncidentAction,
            observation_type=IncidentObservation,
            **kwargs,
        )
