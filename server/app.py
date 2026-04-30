```python
"""
FastAPI application for the Incident Response Triage Environment.

Exposes the IncidentTriageEnvironment over HTTP and WebSocket endpoints.

Usage:
    uvicorn server.app:app --host 0.0.0.0 --port 8000
"""

import sys
import os

# Add parent dir to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openenv.core.env_server import create_app

from server.models import IncidentAction, IncidentObservation  # Corrected import path
from server.prompts import PromptManager  # Corrected import path
from server.incident_environment import IncidentTriageEnvironment  # Corrected import path

# Create the FastAPI app
app = create_app(
    IncidentTriageEnvironment,
    IncidentAction,
    IncidentObservation,
    env_name="incident_triage_env",
)

# Initialize the PromptManager
prompt_manager = PromptManager()

@app.get("/")
def root():
    return {
        "status": "online", 
        "project": "Incident Response Triage", 
        "message": "Environment is running perfectly! Connect your OpenEnv agent via WebSocket."
    }

@app.get("/prompt/{action_type}")
def get_prompt(action_type: str, service: str = "", team: str = ""):
    """
    Endpoint to retrieve a formatted prompt for a given action type.
    
    Args:
        action_type: The type of action for which a prompt is needed.
        service: The service involved in the action, if applicable.
        team: The team involved in the action, if applicable.
    
    Returns:
        A JSON response containing the formatted prompt.
    """
    try:
        prompt = prompt_manager.get_prompt(action_type, service, team)
        return {"prompt": prompt}
    except ValueError as e:
        return {"error": str(e)}

def main():
    """Entry point for direct execution."""
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
```