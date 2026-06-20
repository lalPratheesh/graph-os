import json
import os
import uuid
from typing import Any, Mapping, Sequence

import requests
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

load_dotenv()

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "~openai/gpt-latest"


def _get_required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ValueError(f"{name} environment variable is not set.")
    return value


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text" and block.get("text") is not None:
                    parts.append(str(block["text"]))
                elif "text" in block and block.get("text") is not None:
                    parts.append(str(block["text"]))
        return "\n".join(part for part in parts if part)
    return "" if content is None else str(content)


def _messages_to_openrouter(messages: Sequence[Any]) -> list[dict[str, Any]]:
    openrouter_messages = []

    for message in messages:
        content = _content_to_text(getattr(message, "content", None))

        if isinstance(message, SystemMessage):
            openrouter_messages.append({"role": "system", "content": content})
        elif isinstance(message, HumanMessage):
            openrouter_messages.append({"role": "user", "content": content})
        elif isinstance(message, ToolMessage):
            openrouter_messages.append({
                "role": "tool",
                "tool_call_id": message.tool_call_id,
                "content": content,
            })
        elif isinstance(message, AIMessage):
            tool_calls = getattr(message, "tool_calls", []) or []
            assistant_message: dict[str, Any] = {"role": "assistant", "content": content}
            if tool_calls:
                assistant_message["tool_calls"] = [
                    {
                        "id": tool_call.get("id") or str(uuid.uuid4()),
                        "type": "function",
                        "function": {
                            "name": tool_call.get("name", ""),
                            "arguments": json.dumps(tool_call.get("args", {})),
                        },
                    }
                    for tool_call in tool_calls
                ]
            openrouter_messages.append(assistant_message)

    return openrouter_messages


def _tools_to_openrouter(tools: Sequence[Any]) -> list[dict[str, Any]]:
    return [convert_to_openai_tool(tool) for tool in tools]


def _parse_tool_calls(raw_tool_calls: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    parsed_tool_calls = []

    for raw_tool_call in raw_tool_calls:
        function = raw_tool_call.get("function", {}) or {}
        arguments = function.get("arguments") or "{}"
        try:
            parsed_args = json.loads(arguments)
        except json.JSONDecodeError:
            parsed_args = {"raw_arguments": arguments}

        parsed_tool_calls.append({
            "id": raw_tool_call.get("id") or str(uuid.uuid4()),
            "type": "tool_call",
            "name": function.get("name", ""),
            "args": parsed_args,
        })

    return parsed_tool_calls


def create_openrouter_chat_completion(
    system_prompt_text: str,
    messages: Sequence[Any],
    tools: Sequence[Any] | None = None,
    model: str | None = None,
) -> AIMessage:
    api_key = _get_required_env("OPENROUTER_API_KEY")
    selected_model = model or os.environ.get("OPENROUTER_MODEL", DEFAULT_MODEL)
    timeout = int(os.environ.get("OPENROUTER_TIMEOUT", "60"))

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": os.environ.get("OPENROUTER_HTTP_REFERER", ""),
        "X-OpenRouter-Title": os.environ.get("OPENROUTER_APP_TITLE", "LangGraph ChatAgent"),
    }
    headers = {key: value for key, value in headers.items() if value}

    payload: dict[str, Any] = {
        "model": selected_model,
        "messages": [
            {"role": "system", "content": system_prompt_text},
            *_messages_to_openrouter(messages),
        ],
    }

    openrouter_tools = _tools_to_openrouter(tools or [])
    if openrouter_tools:
        payload["tools"] = openrouter_tools

    response = requests.post(
        OPENROUTER_API_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    )

    if not response.ok:
        raise RuntimeError(
            f"OpenRouter API request failed with status {response.status_code}: {response.text}"
        )

    response_json = response.json()
    choices = response_json.get("choices") or []
    if not choices:
        raise RuntimeError(f"OpenRouter API returned no choices: {response_json}")

    assistant_message = choices[0].get("message") or {}
    content = assistant_message.get("content") or ""
    tool_calls = _parse_tool_calls(assistant_message.get("tool_calls") or [])

    return AIMessage(content=content, tool_calls=tool_calls)
