import os
import uuid
import threading
import re
from contextlib import contextmanager
from logger import get_logger

logger = get_logger(__name__)

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

# Import your compiled LangGraph agent from your existing project
from main import app as graph, sanitize_input

# Dictionary to hold locks and reference counts per session_id to prevent concurrent execution
session_locks = {}
session_locks_lock = threading.Lock()

def format_for_slack(text: str) -> str:
    """Convert Markdown formatting to Slack mrkdwn compatible format."""
    if not text:
        return text
    
    result = text
    
    # Convert Markdown tables to Slack table format
    result = convert_markdown_tables(result)
    
    # Convert bold (**text** to *text*) - do this first
    result = re.sub(r'\*\*([^*]+?)\*\*', r'*\1*', result)
    
    # Convert __text__ to *text* for bold
    result = re.sub(r'__([^_]+?)__', r'*\1*', result)
    
    # Convert italic (_, _text_ stays the same or *text* to _text_ for single)
    # Be careful: single * around text for italic (not already bold)
    result = re.sub(r'(?<!\*)\*([^*]+?)\*(?!\*)', r'_\1_', result)
    
    # Convert strikethrough (~~text~~ to ~text~)
    result = re.sub(r'~~([^~]+?)~~', r'~\1~', result)
    
    # Escape special characters that could break Slack formatting
    # Lines starting with > in Slack are blockquotes, remove leading > not part of email
    # We keep them as regular text to avoid issues
    
    return result

def convert_markdown_tables(text: str) -> str:
    """Convert GitHub-style Markdown tables to Slack-compatible format with | delimiters."""
    lines = text.split('\n')
    result_lines = []
    in_table = False
    table_lines = []
    
    for line in lines:
        stripped = line.strip()
        
        # Detect table header (contains |)
        if '|' in stripped and stripped.count('|') >= 2:
            if not in_table:
                in_table = True
                table_lines = [stripped]
            else:
                table_lines.append(stripped)
        elif in_table:
            # Check if it's a table separator line (|---|)
            if re.match(r'^[\|\-:\s]+$', stripped):
                table_lines.append(stripped)
            else:
                # End of table - output accumulated table lines
                result_lines.extend(format_slack_table(table_lines))
                result_lines.append(line)
                in_table = False
                table_lines = []
        else:
            result_lines.append(line)
    
    # Handle table at end of message
    if in_table and table_lines:
        result_lines.extend(format_slack_table(table_lines))
    
    return '\n'.join(result_lines)

def format_slack_table(lines: list) -> list:
    """Format table lines for Slack (keep as-is with | but remove separator line)."""
    if len(lines) < 2:
        return lines
    
    formatted = []
    separator_idx = -1
    
    # Find and remove separator line
    for i, line in enumerate(lines):
        if re.match(r'^[\|\-:\s]+$', line.strip()):
            separator_idx = i
            break
    
    if separator_idx >= 0:
        for i, line in enumerate(lines):
            if i != separator_idx:
                formatted.append(line)
    else:
        formatted = lines
    
    return formatted if formatted else lines

@contextmanager
def manage_session_lock(session_id):
    with session_locks_lock:
        if session_id not in session_locks:
            session_locks[session_id] = {'lock': threading.Lock(), 'count': 0}
        lock_info = session_locks[session_id]
        lock_info['count'] += 1
        lock = lock_info['lock']
        
    try:
        with lock:
            yield
    finally:
        with session_locks_lock:
            lock_info['count'] -= 1
            if lock_info['count'] <= 0:
                del session_locks[session_id]

logger.info("Graph Visualization Initialized")
logger.info("\n" + graph.get_graph().draw_ascii())

# Initialize the Slack app with your Bot Token
app = App(token=os.environ.get("SLACK_BOT_USER_OAUTH_TOKEN"))

# Listen for any message events (or specifically "@app.event('app_mention')")
@app.message(".*")
def handle_slack_message(message, say):
    user_input = message.get("text")
    if user_input is None or not user_input.strip():
        # Ignore empty, metadata-only, or deleted messages silently
        return

    try:
        # Invoke your LangGraph agent
        # Assuming your graph's state schema uses a 'messages' key
        
        # Fix memory persistence by tying session_id to the Slack thread or user
        channel_id = message.get("channel", "unknown")
        thread_ts = message.get("thread_ts")
        session_id = f"thread-{channel_id}-{thread_ts}" if thread_ts else f"user-{channel_id}-{message.get('user', 'unknown')}"

        # Use the managed lock to queue messages for the same session sequentially and auto-cleanup
        with manage_session_lock(session_id):
            # The thread_id configuration separates different conversations in the memory checkpointer
            config = {
                "configurable": {"thread_id": session_id},
                "timeout": 30, # Optional: Hard timeout (in seconds) for the entire graph execution turn
                "recursion_limit": 15, # Hard limit on the number of nodes the graph can execute in a single turn
            }
            sanitized_input = sanitize_input(user_input)
            if not sanitized_input:
                return
            
            # Check if the thread is currently paused on an interrupt
            current_state = graph.get_state(config)
            if current_state and current_state.tasks and any(task.interrupts for task in current_state.tasks):
                # Resume the graph by passing the user's response to the interrupt via Command.
                # Feedback/redirection is embedded directly into the ToolMessage by limit_tool_retries
                # to prevent message sequence validation errors.
                response = graph.invoke(
                    Command(resume=sanitized_input),
                    config=config
                )
            else:
                response = graph.invoke({"messages": [HumanMessage(content=sanitized_input)]}, config=config)
                
            # Check if graph paused again after invocation
            new_state = graph.get_state(config)
            if new_state and new_state.tasks and any(task.interrupts for task in new_state.tasks):
                # It paused! Ask the user the question in Slack and exit early
                interrupt_value = next(task.interrupts[0].value for task in new_state.tasks if task.interrupts)
                say(f"⚠️ *Human-in-the-loop Action Required:*\n{interrupt_value}")
                return
            
            # Extract the final agent response
            agent_message = response["messages"][-1].content
            if isinstance(agent_message, list):
                # Handle cases where the LLM returns multimodal/complex blocks
                text_blocks = [block.get("text") for block in agent_message if isinstance(block, dict) and block.get("type") == "text"]
                final_message = "".join(filter(None, text_blocks))
            else:
                # Standard text string response
                final_message = str(agent_message)
            
            # Convert Markdown formatting to Slack mrkdwn
            final_message = format_for_slack(final_message)
            
            # Send the result back to the Slack channel/thread
            say(final_message)
    
    except TimeoutError:
        logger.warning(f"TimeoutError: Request timed out for session {session_id}")
        say("I'm sorry, but that request took too long to process and timed out. Please try asking again.\n")
    except GraphRecursionError:
        logger.warning(f"GraphRecursionError: Hit recursion limit for session {session_id}")
        say("I reached the maximum number of allowed steps (recursion limit) and had to stop. Please simplify your request or check for forbidden commands.\n")
    except Exception as e:
        logger.error(f"Unexpected error processing message: {str(e)}", exc_info=True)
        say(f"An unexpected error occurred: {str(e)}")

if __name__ == "__main__":
    # Start the Socket Mode handler using your App-Level Token
    logger.info("⚡️ Slack Bolt app is running!")
    SocketModeHandler(app, os.environ.get("SLACK_APP_TOKEN")).start()