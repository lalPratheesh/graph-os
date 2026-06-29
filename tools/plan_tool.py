import json
from typing import List
from langchain_core.tools import tool

@tool
def create_task_plan(steps: List[str]) -> str:
    """
    Creates an initial TODO checklist plan for complex, multi-step technical tasks.
    Call this tool FIRST before executing multi-step requests.
    
    Args:
        steps (list[str]): List of sequential, actionable steps to accomplish the objective.
        
    Returns:
        str: Confirmation and state update payload.
    """
    if not steps:
        return "Error: Plan steps list cannot be empty."
    
    # Format steps to ensure they start as uncompleted
    formatted_steps = []
    for step in steps:
        clean_step = step.strip()
        if clean_step.startswith("[ ] ") or clean_step.startswith("[x] ") or clean_step.startswith("[/] "):
            clean_step = clean_step[4:].strip()
        formatted_steps.append(f"[ ] {clean_step}")
        
    payload = {
        "action": "create",
        "steps": formatted_steps
    }
    
    summary = "\n".join(formatted_steps)
    return f"PLAN_UPDATE:{json.dumps(payload)}\nTask checklist initialized:\n{summary}"


@tool
def update_task_plan(completed_steps: List[str], next_steps: List[str]) -> str:
    """
    Updates the active task execution checklist. Mark finished steps as completed and update remaining steps.
    Call this tool after completing milestone actions.
    
    Args:
        completed_steps (list[str]): List of step descriptions that have been successfully finished.
        next_steps (list[str]): List of remaining or newly discovered steps still needing execution.
        
    Returns:
        str: Confirmation and updated checklist payload.
    """
    formatted_plan = []
    for step in completed_steps:
        clean = step.strip()
        if clean.startswith("[ ] ") or clean.startswith("[x] ") or clean.startswith("[/] "):
            clean = clean[4:].strip()
        formatted_plan.append(f"[x] {clean}")
        
    for step in next_steps:
        clean = step.strip()
        if clean.startswith("[ ] ") or clean.startswith("[x] ") or clean.startswith("[/] "):
            clean = clean[4:].strip()
        formatted_plan.append(f"[ ] {clean}")
        
    payload = {
        "action": "update",
        "steps": formatted_plan
    }
    
    summary = "\n".join(formatted_plan)
    return f"PLAN_UPDATE:{json.dumps(payload)}\nTask checklist updated:\n{summary}"
