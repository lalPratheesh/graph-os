from typing import TypedDict, Annotated
import uuid
import re
import sqlite3
import os
import json
from langgraph.types import interrupt, Command
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langchain_core.messages import ToolMessage

from llm import generate_response_or_tool, TOOLS
from logger import get_logger

logger = get_logger(__name__)

def sanitize_input(text: str | None) -> str:
    """Basic sanitization to mitigate simple prompt injection."""
    if not text:
        return ""
    # 1. Limit input length to prevent context overflow and complex adversarial attacks
    text = text[:2000]
    
    # 2. Escape XML/HTML tags to prevent structural prompt injection.
    # Since the system prompt relies on XML tags (e.g., <untrusted_data_protocol>),
    # escaping angle brackets prevents the user from breaking out of their data context.
    text = re.sub(r'[<>]', '', text)
        
    # 3. Strip leading/trailing whitespace
    return text.strip()

# 1. Define the State
# This defines the data structure that is passed between nodes during execution.
# The `add_messages` reducer ensures new messages are appended to the list,
# rather than overwriting the entire conversation history.
class GraphState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    plan: list[str]

def limit_tool_retries(request, execute):
    """Intercepts tool calls to enforce per-tool retry limits within a single turn."""
    tool_name = request.tool_call["name"]
    messages = request.state.get("messages", [])
    
    # Define maximum allowed executions per tool per turn (since the last user message)
    TOOL_LIMITS = {
        "execute_shell_command": 5,  # Stop infinite loops on blocked shell commands
        "internet_search": 4
    }
    
    if tool_name in TOOL_LIMITS:
        # 1. Count past execution results in the current turn
        past_execution_count = 0
        for msg in reversed(messages):
            if msg.type == "human":
                break
            if msg.type == "tool" and getattr(msg, "name", None) == tool_name:
                past_execution_count += 1
                
        # 2. Find the index of the current tool call within the current triggering AIMessage
        current_index = 0
        triggering_ai_msg = messages[-1] if messages else None
        if triggering_ai_msg and triggering_ai_msg.type == "ai" and getattr(triggering_ai_msg, "tool_calls", None):
            tool_calls_to_this_tool = [call for call in triggering_ai_msg.tool_calls if call.get("name") == tool_name]
            for idx, call in enumerate(tool_calls_to_this_tool):
                if call.get("id") == request.tool_call["id"]:
                    current_index = idx
                    break
                    
        usage_count = past_execution_count + current_index
        
        if usage_count >= TOOL_LIMITS[tool_name]:
            prompt_msg = (
                f"The tool '{tool_name}' reached its usage limit ({TOOL_LIMITS[tool_name]} times).\n"
                f"Arguments: {request.tool_call.get('args')}\n"
                "Do you want to allow this execution? (y/N): "
            )
            # Safely pause the graph and surface the question out of the backend
            user_approval = interrupt(prompt_msg)
            
            if not isinstance(user_approval, str) or user_approval.strip().lower() not in ["y", "yes"]:
                user_feedback = user_approval if isinstance(user_approval, str) else "User denied approval"
                return ToolMessage(
                    content=f"System Block: User explicitly denied execution of the tool '{tool_name}' with feedback/alternative instruction: '{user_feedback}'. Please suggest an alternative approach.",
                    name=tool_name,
                    tool_call_id=request.tool_call["id"],
                    status="error"
                )
            
    return execute(request)

def update_plan_state(state: GraphState):
    """Parses tool outputs from create_task_plan / update_task_plan to update the stateful checklist."""
    messages = state.get("messages", [])
    if not messages:
        return {}
    
    # Check tool messages from the most recent turn
    for msg in reversed(messages):
        if getattr(msg, "type", None) == "human":
            break
        if getattr(msg, "type", None) == "tool" and "PLAN_UPDATE:" in str(getattr(msg, "content", "")):
            content = str(msg.content)
            try:
                json_part = content.split("PLAN_UPDATE:", 1)[1].split("\n", 1)[0]
                data = json.loads(json_part)
                if "steps" in data and isinstance(data["steps"], list):
                    return {"plan": data["steps"]}
            except Exception as e:
                logger.error(f"Failed to parse plan update: {e}")
    return {}

# 2. Initialize the Graph
# We pass the state schema to the StateGraph constructor.
graph = StateGraph(GraphState)

# 3. Add Nodes to the Graph
# A node is a python function (or Runnable) that takes the state and returns a state update.
# The "judge" node represents our LLM deciding what to do next based on the chat history.
graph.add_node("judge", generate_response_or_tool)

# The "tools" node is a prebuilt LangGraph node that automatically executes requested tools.
graph.add_node("tools", ToolNode(TOOLS, wrap_tool_call=limit_tool_retries))
graph.add_node("update_plan_state", update_plan_state)

# 4. Define the Flow (Edges)
# Start the graph by routing to the "judge" node.
graph.add_edge(START, "judge")

# Add conditional edges from the "judge" node.
# `tools_condition` checks the LLM's response message:
# - If tool calls are present, it routes to the "tools" node.
# - If no tool calls are present, it routes to the END node (terminating this iteration).
graph.add_conditional_edges("judge", tools_condition)

# After tools are executed, route to update_plan_state, then return to the "judge" node.
graph.add_edge("tools", "update_plan_state")
graph.add_edge("update_plan_state", "judge")

# 5. Compile the Graph
# SqliteSaver persists state/chat history across restarts using an SQLite database.
db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state_db.sqlite")
db_conn = sqlite3.connect(db_path, check_same_thread=False)
memory = SqliteSaver(db_conn)
memory.setup()

app = graph.compile(checkpointer=memory)

# 6. Run the Graph Application
if __name__ == "__main__":
    print("Graph Visualization:")
    app.get_graph().print_ascii()

    session_id = str(uuid.uuid4())
    print("\nStarting chat... (Type 'quit' or 'exit' to stop)\n")

    # The thread_id configuration separates different conversations in the memory checkpointer
    config = {
        "configurable": {"thread_id": session_id},
        "timeout": 30, # Optional: Hard timeout (in seconds) for the entire graph execution turn
        "recursion_limit": 15, # Hard limit on the number of nodes the graph can execute in a single turn
    }

    while True:
        user_input = input("You: ")
        if user_input.lower() in ["quit", "exit", "q"]:
            print("Ending chat.")
            break
            
        sanitized_input = sanitize_input(user_input)
        if not sanitized_input:
            continue
            
        try:
            # Check if the thread is currently paused on an interrupt
            current_state = app.get_state(config)
            if current_state and current_state.tasks and any(task.interrupts for task in current_state.tasks):
                input_payload = Command(resume=sanitized_input)
            else:
                input_payload = {"messages": [("user", sanitized_input)]}

            # Stream events as each node completes execution
            final_ai_message = None
            for event in app.stream(input_payload, config=config, stream_mode="updates"):
                for node_name, update in event.items():
                    if not isinstance(update, dict):
                        continue
                    if node_name == "update_plan_state":
                        new_plan = update.get("plan")
                        if new_plan:
                            print("\n  [📋 Active Task Plan Checklist:]")
                            for step in new_plan:
                                print(f"     {step}")
                            print()
                        continue

                    messages = update.get("messages", [])
                    if not messages:
                        continue
                    last_msg = messages[-1]
                    
                    if node_name == "judge":
                        tool_calls = getattr(last_msg, "tool_calls", None)
                        if tool_calls:
                            tool_names = [call.get("name") for call in tool_calls]
                            print(f"  [🤔 Judge routing to tool(s): {', '.join(tool_names)}]")
                        else:
                            final_ai_message = last_msg
                    elif node_name == "tools":
                        for t_msg in messages:
                            t_name = getattr(t_msg, "name", "tool")
                            t_content = str(getattr(t_msg, "content", ""))
                            summary = t_content[:120].replace("\n", " ") + ("..." if len(t_content) > 120 else "")
                            print(f"  [🛠️ Tool '{t_name}' completed -> {summary}]")

            # Check if graph paused on an interrupt after streaming
            new_state = app.get_state(config)
            if new_state and new_state.tasks and any(task.interrupts for task in new_state.tasks):
                interrupt_value = next(task.interrupts[0].value for task in new_state.tasks if task.interrupts)
                print(f"\n⚠️ Human-in-the-loop Action Required:\n{interrupt_value}\n")
                continue

            if not final_ai_message:
                state_values = app.get_state(config).values
                if state_values and "messages" in state_values and state_values["messages"]:
                    final_ai_message = state_values["messages"][-1]

            if final_ai_message:
                content = final_ai_message.content
                if isinstance(content, list):
                    text_blocks = [block.get("text") for block in content if isinstance(block, dict) and block.get("type") == "text"]
                    response_text = "".join(filter(None, text_blocks))
                else:
                    response_text = str(content)
                print(f"\nAI: {response_text}\n")
            
        except TimeoutError:
            print("AI: I'm sorry, but that request took too long to process and timed out. Please try asking again.\n")
        except GraphRecursionError:
            print("AI: I reached the maximum number of allowed steps (recursion limit) and had to stop. Please simplify your request or check for forbidden commands.\n")
        except Exception as e:
            print(f"AI: An unexpected error occurred: {e}\n")
    
    print("Goodbye!")