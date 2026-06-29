import os
import uuid
import threading
import time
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

# LRU deduplication cache for incoming Slack events
processed_messages = {}
processed_messages_lock = threading.Lock()

def is_duplicate_message(event: dict) -> bool:
    msg_id = event.get("client_msg_id") or f"{event.get('channel')}-{event.get('ts')}"
    now = time.time()
    with processed_messages_lock:
        expired = [k for k, t in processed_messages.items() if now - t > 60]
        for k in expired:
            del processed_messages[k]
        if msg_id in processed_messages:
            return True
        processed_messages[msg_id] = now
        return False

def _process_message_background(event, say):
    user_input = event.get("text")
    if not user_input:
        return

    try:
        channel_id = event.get("channel", "unknown")
        thread_ts = event.get("thread_ts")
        session_id = f"thread-{channel_id}-{thread_ts}" if thread_ts else f"user-{channel_id}-{event.get('user', 'unknown')}"

        with manage_session_lock(session_id):
            config = {
                "configurable": {"thread_id": session_id},
                "timeout": 30, # Optional: Hard timeout (in seconds) for the entire graph execution turn
                "recursion_limit": 15, # Hard limit on the number of nodes the graph can execute in a single turn
            }
            # Clean bot mentions like <@U12345>
            clean_text = re.sub(r'<@[A-Z0-9]+>', '', user_input).strip()
            if not clean_text:
                clean_text = "Hello"
            sanitized_input = sanitize_input(clean_text)
            if not sanitized_input:
                return

            # Check if the thread is currently paused on an interrupt
            current_state = graph.get_state(config)
            if current_state and current_state.tasks and any(task.interrupts for task in current_state.tasks):
                input_payload = Command(resume=sanitized_input)
            else:
                input_payload = {"messages": [HumanMessage(content=sanitized_input)]}

            status_msg = say("_🤔 Processing request..._")
            status_ts = None
            status_channel = channel_id
            if isinstance(status_msg, dict):
                status_ts = status_msg.get("ts")
                status_channel = status_msg.get("channel", channel_id)
            elif hasattr(status_msg, "get"):
                status_ts = status_msg.get("ts")
                status_channel = status_msg.get("channel", channel_id)
            elif hasattr(status_msg, "data") and isinstance(status_msg.data, dict):
                status_ts = status_msg.data.get("ts")
                status_channel = status_msg.data.get("channel", channel_id)

            status_lines = ["_🤔 Processing request..._"]
            for stream_event in graph.stream(input_payload, config=config, stream_mode="updates"):
                for node_name, update in stream_event.items():
                    if not isinstance(update, dict):
                        continue
                    if node_name == "update_plan_state":
                        new_plan = update.get("plan")
                        if new_plan:
                            slack_plan = []
                            for step in new_plan:
                                s = step.replace("[ ]", "⬜").replace("[x]", "✅").replace("[/]", "⏳")
                                slack_plan.append(f"  {s}")
                            plan_text = "\n".join(slack_plan)
                            status_lines.append(f"\n📋 *Active Task Plan:*\n{plan_text}\n")
                            if status_ts:
                                try:
                                    app.client.chat_update(channel=status_channel, ts=status_ts, text="\n".join(status_lines))
                                except Exception as e:
                                    logger.debug(f"Failed to update status message: {e}")
                        continue

                    messages = update.get("messages", [])
                    if not messages:
                        continue
                    last_msg = messages[-1]
                    if node_name == "judge":
                        tool_calls = getattr(last_msg, "tool_calls", None)
                        if tool_calls:
                            tool_names = [call.get("name") for call in tool_calls]
                            status_lines.append(f"• Routing to tool(s): `{', '.join(tool_names)}`")
                            if status_ts:
                                try:
                                    app.client.chat_update(channel=status_channel, ts=status_ts, text="\n".join(status_lines))
                                except Exception as e:
                                    logger.debug(f"Failed to update status message: {e}")
                    elif node_name == "tools":
                        for t_msg in messages:
                            t_name = getattr(t_msg, "name", "tool")
                            status_lines.append(f"• Completed tool: `{t_name}`")
                            if status_ts:
                                try:
                                    app.client.chat_update(channel=status_channel, ts=status_ts, text="\n".join(status_lines))
                                except Exception as e:
                                    logger.debug(f"Failed to update status message: {e}")

            # Always remove the placeholder status message once processing completes or pauses
            if status_ts:
                try:
                    app.client.chat_delete(channel=status_channel, ts=status_ts)
                except Exception as e:
                    logger.warning(f"Failed to delete status message {status_ts}: {e}")

            # Check if graph paused again after invocation
            new_state = graph.get_state(config)
            if new_state and new_state.tasks and any(task.interrupts for task in new_state.tasks):
                interrupt_value = next(task.interrupts[0].value for task in new_state.tasks if task.interrupts)
                say(f"⚠️ *Human-in-the-loop Action Required:*\n{interrupt_value}")
                return

            response = new_state.values
            # Extract the final agent response
            agent_message = response["messages"][-1].content
            if isinstance(agent_message, list):
                text_blocks = [block.get("text") for block in agent_message if isinstance(block, dict) and block.get("type") == "text"]
                final_message = "".join(filter(None, text_blocks))
            else:
                final_message = str(agent_message)

            # Convert Markdown formatting to Slack mrkdwn
            final_message = format_for_slack(final_message)

            # Check for file uploads in the current turn's tool messages
            last_human_idx = -1
            for i, msg in enumerate(response["messages"]):
                if getattr(msg, "type", None) == "human":
                    last_human_idx = i

            files_to_upload = []
            for msg in response["messages"][last_human_idx+1:]:
                if getattr(msg, "type", None) == "tool":
                    matches = re.findall(r'\[UPLOAD_FILE:(.*?)\]', str(msg.content))
                    for match in matches:
                        path = match.strip()
                        if path not in files_to_upload and os.path.exists(path):
                            files_to_upload.append(path)

            # Clean up any leaked [UPLOAD_FILE:...] tags from the text
            final_message = re.sub(r'\[UPLOAD_FILE:.*?\]', '', final_message).strip()

            if files_to_upload:
                # Upload files via Slack API
                for i, file_path in enumerate(files_to_upload):
                    try:
                        comment = final_message if final_message and i == len(files_to_upload) - 1 else None
                        app.client.files_upload_v2(
                            channel=channel_id,
                            thread_ts=thread_ts,
                            file=file_path,
                            initial_comment=comment
                        )
                    except Exception as e:
                        logger.error(f"Failed to upload file to Slack: {e}", exc_info=True)
                        say(f"_Error: Failed to upload file. {str(e)}_")
                    finally:
                        try:
                            if os.path.exists(file_path) and "screenshots" in file_path:
                                os.remove(file_path)
                                logger.info(f"Deleted temporary screenshot file: {file_path}")
                        except Exception as del_e:
                            logger.error(f"Failed to delete temporary file {file_path}: {del_e}")
            else:
                if final_message:
                    say(final_message)

    except TimeoutError:
        logger.warning(f"TimeoutError: Request timed out for session {event.get('channel')}")
        say("I'm sorry, but that request took too long to process and timed out. Please try asking again.\n")
    except GraphRecursionError:
        logger.warning("GraphRecursionError: Hit recursion limit")
        say("I reached the maximum number of allowed steps (recursion limit) and had to stop. Please simplify your request or check for forbidden commands.\n")
    except Exception as e:
        logger.error(f"Unexpected error processing message: {str(e)}", exc_info=True)
        say(f"An unexpected error occurred: {str(e)}")

@app.event("app_mention")
@app.message(".*")
def handle_slack_message(body, say):
    event = body.get("event", {})
    if event.get("bot_id") or event.get("subtype") in ["bot_message", "message_changed", "channel_join", "channel_leave"]:
        return

    user_input = event.get("text")
    if not user_input or not user_input.strip():
        return

    if is_duplicate_message(event):
        return

    threading.Thread(
        target=_process_message_background,
        args=(event, say),
        daemon=True
    ).start()

if __name__ == "__main__":
    # Start the Socket Mode handler using your App-Level Token
    logger.info("⚡️ Slack Bolt app is running!")
    SocketModeHandler(app, os.environ.get("SLACK_APP_TOKEN")).start()