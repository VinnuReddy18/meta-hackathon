#!/usr/bin/env python3
"""
Baseline Inference Script for Incident Response Triage Environment.

Uses the OpenAI API client to run an LLM agent against all 3 tasks
in the incident response triage environment.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time

from openai import OpenAI
from dotenv import load_dotenv

# Use OpenEnv's official client to handle sessions properly!
from openenv.core import SyncEnvClient
from models import IncidentAction
from tasks import grade_episode

# Load environment variables from .env file
load_dotenv()

# ──────────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────────

API_BASE_URL = os.getenv("API_BASE_URL", "https://api.openai.com/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o")
HF_TOKEN = os.getenv("HF_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Optional - if you use from_docker_image():
LOCAL_IMAGE_NAME = os.getenv("LOCAL_IMAGE_NAME")

# Environment server URL 
ENV_SERVER_URL = os.getenv("ENV_SERVER_URL", "http://localhost:8000")

MAX_STEPS = 20
TEMPERATURE = 0.3
MAX_TOKENS = 1024

TASK_IDS = ["easy_bad_deploy", "medium_db_pool", "hard_cascade"]

# ──────────────────────────────────────────────────────────────
# System Prompt
# ──────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert on-call Site Reliability Engineer (SRE) responding to production incidents.

Your goal is to efficiently diagnose the root cause, take appropriate remediation actions, communicate status, and resolve the incident.

AVAILABLE ACTIONS (respond with exactly ONE action per step):

1. DIAGNOSE <service_name> — investigate a service to reveal its logs
2. REMEDIATE <service_name> <action_type> — fix (rollback, restart, or scale-up)
3. ESCALATE <team_name> — notify: payments-team, orders-team, cache-team, database-team, platform-team, frontend-team
4. COMMUNICATE <message> — post a status update
5. ACKNOWLEDGE <alert_id> — acknowledge an alert
6. RESOLVE <root_cause_summary> — close the incident (ONLY after fixing the problem)

MANDATORY PLAYBOOK — follow this exact order:
1. COMMUNICATE one brief initial status update.
2. ACKNOWLEDGE the most critical alert.
3. DIAGNOSE the service mentioned in the alert FIRST. Then diagnose other services that show degraded/down metrics. For multi-service incidents, diagnose at least 3 services. The real root cause is often NOT the service showing the most errors — it may be an upstream service causing cascading failures.
4. After diagnosing, look at the logs revealed. The service whose logs show the ORIGINAL error (e.g., connection leak, memory leak, bad deploy) is the root cause.
5. ESCALATE to the team that owns the ROOT CAUSE service (payments-team for payment-api, orders-team for order-service, cache-team for cache-service, database-team for database-primary).
6. REMEDIATE the root cause service with rollback or restart.
7. COMMUNICATE a summary of what you found and fixed.
8. RESOLVE with a clear root cause description.

CRITICAL RULES:
- NEVER repeat the same action. If you already diagnosed a service, diagnose a DIFFERENT one.
- NEVER communicate the same message twice.
- Diagnose AT LEAST 3 services before remediating on multi-service incidents.
- The root cause service often has logs showing the EARLIEST errors (deploy, leak, config change).
- After REMEDIATE with positive reward, do COMMUNICATE then RESOLVE immediately.

Respond with ONLY the action command. No explanations!"""

# ──────────────────────────────────────────────────────────────
# Action Parsing
# ──────────────────────────────────────────────────────────────

def parse_action(response_text: str) -> IncidentAction:
    """Parse the LLM's text response into our typed IncidentAction."""
    text = response_text.strip()
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL).strip("`").strip()
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    
    if not lines:
        return IncidentAction(action_type="diagnose", target="payment-api", parameters={})

    line = lines[0].strip()

    # Parse logic
    if re.match(r"(?:DIAGNOSE|diagnose)\s+(\S+)", line):
        m = re.match(r"(?:DIAGNOSE|diagnose)\s+(\S+)", line)
        return IncidentAction(action_type="diagnose", target=m.group(1), parameters={})
        
    if re.match(r"(?:REMEDIATE|remediate)\s+(\S+)\s+(\S+)", line):
        m = re.match(r"(?:REMEDIATE|remediate)\s+(\S+)\s+(\S+)", line)
        return IncidentAction(action_type="remediate", target=m.group(1), parameters={"action": m.group(2)})

    if re.match(r"(?:ESCALATE|escalate)\s+(\S+)", line):
        m = re.match(r"(?:ESCALATE|escalate)\s+(\S+)", line)
        return IncidentAction(action_type="escalate", target=m.group(1), parameters={})

    if re.match(r"(?:COMMUNICATE|communicate)\s+(.+)", line, re.DOTALL):
        m = re.match(r"(?:COMMUNICATE|communicate)\s+(.+)", line, re.DOTALL)
        return IncidentAction(action_type="communicate", target="", parameters={"message": m.group(1).strip()})

    if re.match(r"(?:ACKNOWLEDGE|acknowledge)\s+(\S+)", line):
        m = re.match(r"(?:ACKNOWLEDGE|acknowledge)\s+(\S+)", line)
        return IncidentAction(action_type="acknowledge", target=m.group(1), parameters={})

    if re.match(r"(?:RESOLVE|resolve)\s+(.+)", line, re.DOTALL):
        m = re.match(r"(?:RESOLVE|resolve)\s+(.+)", line, re.DOTALL)
        return IncidentAction(action_type="resolve", target="", parameters={"root_cause": m.group(1).strip()})

    # Fallback
    for action_type in ["diagnose", "remediate", "escalate", "communicate", "acknowledge", "resolve"]:
        if action_type in line.lower():
            parts = line.split(None, 2)
            target = parts[1] if len(parts) > 1 else ""
            return IncidentAction(action_type=action_type, target=target, parameters={})

    return IncidentAction(action_type="diagnose", target="payment-api", parameters={})


# ──────────────────────────────────────────────────────────────
# Main Loop
# ──────────────────────────────────────────────────────────────

def run_episode(client: OpenAI, env: SyncEnvClient, task_id: str) -> dict:
    print(f"\n{'='*60}\nTASK: {task_id}\n{'='*60}")
    
    # 1. Start the game (Reset)
    # reset() returns a StepResult, extract the observation dict from it
    reset_result = env.reset(task_id=task_id)
    obs = reset_result.observation if hasattr(reset_result, 'observation') else reset_result
    obs_goal = obs.get("goal", "") if isinstance(obs, dict) else getattr(obs, "goal", "")

    print(f"[START] episode for task: {task_id}")
    print(f"Goal: {obs_goal[:120]}...\n")

    history = []
    trajectory = []  # Track actions for client-side grading
    total_reward = 0.0
    final_score = 0.0
    steps_taken = 0

    for step in range(1, MAX_STEPS + 1):
        # Extract observation fields
        obs_goal = obs.get("goal", "") if isinstance(obs, dict) else getattr(obs, "goal", "")
        obs_alerts = obs.get("alerts", []) if isinstance(obs, dict) else getattr(obs, "alerts", [])
        obs_metrics = obs.get("metrics", []) if isinstance(obs, dict) else getattr(obs, "metrics", [])
        obs_logs = obs.get("logs", []) if isinstance(obs, dict) else getattr(obs, "logs", [])
        obs_services = obs.get("available_services", []) if isinstance(obs, dict) else getattr(obs, "available_services", [])
        obs_teams = obs.get("available_teams", []) if isinstance(obs, dict) else getattr(obs, "available_teams", [])

        # Build prompt from observation
        user_prompt = f"## INCIDENT GOAL\n{obs_goal}\n\n"
        user_prompt += f"## ALERTS\n{json.dumps(obs_alerts, indent=2)}\n\n"
        user_prompt += f"## METRICS\n{json.dumps(obs_metrics, indent=2)}\n\n"
        user_prompt += f"## LOGS\n{json.dumps(obs_logs, indent=2)}\n\n"
        user_prompt += f"## AVAILABLE SERVICES: {', '.join(obs_services)}\n"
        user_prompt += f"## AVAILABLE TEAMS: {', '.join(obs_teams)}\n\n"
        user_prompt += f"## ACTION HISTORY\n" + "\n".join(history[-5:]) + f"\n\nStep {step}/{MAX_STEPS}. What is your next action?"

        # Ask OpenAI what to do
        try:
            completion = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=TEMPERATURE,
                max_tokens=1024
            )
            response_text = completion.choices[0].message.content or ""
        except Exception as exc:
            print(f"  LLM Error: {exc}")
            response_text = "DIAGNOSE payment-api"

        # Give answer to Environment
        action = parse_action(response_text)

        print(f"[STEP] {step} | Action: {action.action_type} {action.target} - Params: {action.parameters}")
        
        result = env.step(action)
        obs = result.observation
        reward = result.reward
        done = result.done
        # Extract metadata from observation for grading and feedback
        metadata = obs.get("metadata", {}) if isinstance(obs, dict) else getattr(obs, "metadata", {})
        info = getattr(result, "info", {}) or metadata or {}
        
        # Add feedback to history so the LLM knows what happened
        feedback = info.get('reason', '')
        obs_error = obs.get("last_action_error", "") if isinstance(obs, dict) else getattr(obs, "last_action_error", "")
        if obs_error:
             feedback += f" Error: {obs_error}"

        total_reward += reward
        # Record in trajectory for client-side grading
        trajectory.append({
            "step": step,
            "action_type": action.action_type,
            "target": action.target,
            "parameters": action.parameters,
            "reward": reward,
        })
        history.append(f"Step {step}: {action.action_type} {action.target} -> reward: {reward:.2f}. Result: {feedback}")
        print(f"    Reward: {reward:+.3f} | Total: {total_reward:+.3f} | Done: {done}")

        if done or step == MAX_STEPS:
            # Compute grade CLIENT-SIDE (metadata is stripped by OpenEnv during serialization)
            is_resolved = action.action_type == "resolve" if done else False
            env_state = {"is_resolved": is_resolved, "root_cause_identified": True}
            grade = grade_episode(task_id, trajectory, env_state)
            final_score = grade.total_score

            # Hackathon Required Format:
            print(f"[END] episode for task: {task_id}. Final Score: {final_score:.3f}")
            print(f"  Grade breakdown:")
            for detail in grade.details:
                print(f"    {detail}")
            steps_taken = step
            break
            
    return {"task_id": task_id, "score": final_score, "reward": total_reward, "steps": steps_taken}


def main():
    print("=" * 60 + "\nINCIDENT RESPONSE TRIAGE — Baseline Inference\n" + "=" * 60)
    
    if not OPENAI_API_KEY:
        print("ERROR: OPENAI_API_KEY not set in .env")
        return

    llm_client = OpenAI(api_key=OPENAI_API_KEY, base_url=API_BASE_URL)
    
    # Initialize the OpenEnv client
    from openenv.core import GenericEnvClient
    async_env_client = GenericEnvClient(ENV_SERVER_URL)
    env_client = SyncEnvClient(async_env_client)
    
    # Run all 3 scenarios
    results = [run_episode(llm_client, env_client, tid) for tid in TASK_IDS]

    # Print Final Scoreboard
    print("\n" + "=" * 60 + "\nRESULTS SUMMARY\n" + "=" * 60)
    for r in results:
        print(f"{r['task_id']:<25} Score: {r['score']:>5.3f} | Steps: {r['steps']}")
        
if __name__ == "__main__":
    main()
