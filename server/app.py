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

from models import IncidentAction, IncidentObservation
from server.incident_environment import IncidentTriageEnvironment

# Create the FastAPI app
app = create_app(
    IncidentTriageEnvironment,
    IncidentAction,
    IncidentObservation,
    env_name="incident_triage_env",
)

@app.get("/")
def root():
    return {
        "status": "online", 
        "project": "Incident Response Triage", 
        "message": "Environment is running perfectly! Connect your OpenEnv agent via WebSocket."
    }



def main():
    """Entry point for direct execution."""
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
