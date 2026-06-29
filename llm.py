import os

from dotenv import load_dotenv
from logger import get_logger
from openrouter_llm import create_openrouter_chat_completion

load_dotenv()

logger = get_logger(__name__)

from prompt.prompt_manager import get_system_prompt
from tools.schema import TOOLS

def _selected_provider() -> str:
    provider = os.environ.get("LLM_PROVIDER", "openrouter").strip().lower()
    aliases = {
        "or": "openrouter",
        "open-router": "openrouter",
        "open_router": "openrouter",
        "google": "gemini",
        "google-gemini": "gemini",
    }
    provider = aliases.get(provider, provider)

    if provider not in {"openrouter", "gemini"}:
        raise ValueError("LLM_PROVIDER must be 'openrouter' or 'gemini'.")

    return provider


def trim_messages(messages: list, max_messages: int = 20) -> list:
    """
    Trim messages to keep the LLM payload bounded, while ensuring we never 
    orphan a ToolMessage by always slicing starting at a HumanMessage or SystemMessage boundary.
    """
    if len(messages) <= max_messages:
        return messages

    # Start looking for a boundary around the target limit
    slice_idx = len(messages) - max_messages

    # Walk backwards until we find a human or system message boundary
    while slice_idx > 0:
        msg = messages[slice_idx]
        msg_type = getattr(msg, "type", None) or (msg.get("type") if isinstance(msg, dict) else None)
        if msg_type in ("human", "system"):
            break
        slice_idx -= 1

    return messages[slice_idx:]


def generate_response_or_tool(state: dict):
    system_prompt = get_system_prompt(state)
    messages = state["messages"]
    
    # Trim history to manage context window and token usage without clearing graph memory saver
    trimmed_messages = trim_messages(messages)
    
    provider = _selected_provider()

    if provider == "openrouter":
        response = create_openrouter_chat_completion(
            system_prompt_text=system_prompt,
            messages=trimmed_messages,
            tools=TOOLS,
        )
    else:
        from gemini_llm import create_gemini_chat_completion

        response = create_gemini_chat_completion(
            system_prompt_text=system_prompt,
            messages=trimmed_messages,
            tools=TOOLS,
        )

    logger.info(f"LLM provider: {provider}")
    
    if response.tool_calls:
        logger.info(f"LLM decided to call tools: {[call['name'] for call in response.tool_calls]}")
    else:
        logger.info("LLM decided to generate an internal response.")
    
    return {"messages": [response]}
