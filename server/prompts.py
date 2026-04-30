"""
Centralized storage and management of system prompts for the Incident Response Triage Environment.

This module provides a structured way to manage and retrieve prompts used by the agent
to ensure compliance and consistency across the system.
"""

from typing import Dict, List

class PromptManager:
    """
    Manages the retrieval and storage of system prompts for various actions and observations.
    
    Attributes:
        prompts: A dictionary storing prompts categorized by action types.
    """

    def __init__(self):
        self.prompts: Dict[str, List[str]] = {
            "diagnose": [
                "Identify the root cause of the issue with {service}.",
                "Analyze the logs and metrics for {service} to find anomalies."
            ],
            "remediate": [
                "Apply the necessary fix to resolve the issue with {service}.",
                "Execute standard operating procedures to restore {service}."
            ],
            "escalate": [
                "Escalate the issue to the {team} team for further investigation.",
                "Notify the {team} team about the critical status of {service}."
            ],
            "communicate": [
                "Inform stakeholders about the current status of {service}.",
                "Update the incident timeline with the latest actions taken."
            ],
            "acknowledge": [
                "Acknowledge the alert for {service} and begin investigation.",
                "Confirm receipt of the alert and start diagnostic procedures."
            ],
            "resolve": [
                "Mark the incident as resolved after verifying service stability.",
                "Ensure all systems are back to normal and close the incident."
            ]
        }

    def get_prompt(self, action_type: str, service: str = "", team: str = "") -> str:
        """
        Retrieves a prompt for a given action type, formatted with the provided service or team.
        
        Args:
            action_type: The type of action for which a prompt is needed.
            service: The service involved in the action, if applicable.
            team: The team involved in the action, if applicable.
        
        Returns:
            A formatted prompt string.
        
        Raises:
            ValueError: If the action_type is not recognized.
        """
        if action_type not in self.prompts:
            raise ValueError(f"Unrecognized action type: {action_type}")

        # Select a prompt from the list for the given action type
        prompt_template = self.prompts[action_type][0]  # For simplicity, always use the first prompt
        return prompt_template.format(service=service, team=team)

# Example usage:
# prompt_manager = PromptManager()
# prompt = prompt_manager.get_prompt("diagnose", service="payment-api")
# print(prompt)

__all__ = ["PromptManager"]