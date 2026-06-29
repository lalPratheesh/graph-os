import json
from langchain_core.utils.function_calling import convert_to_openai_tool
from logger import get_logger

logger = get_logger(__name__)

from tools.internet_search import internet_search
from tools.weather import get_weather
from tools.calculator import calculator
from tools.shell_executor import execute_shell_command, get_battery_status
from tools.fs_tool import fs_list_directory, fs_search_files, fs_get_file_info, fs_read_file
from tools.screenshot import take_screenshot
from tools.media_control import control_media
from tools.plan_tool import create_task_plan, update_task_plan

TOOLS = [
    internet_search,
    get_weather,
    calculator,
    execute_shell_command,
    get_battery_status,
    fs_list_directory,
    fs_search_files,
    fs_get_file_info,
    fs_read_file,
    take_screenshot,
    control_media,
    create_task_plan,
    update_task_plan
]

# Generate a formatted JSON schema string for all available tools
# This will be injected into the system prompt.
AVAILABLE_TOOLS_JSON_SCHEMA = json.dumps([convert_to_openai_tool(t) for t in TOOLS], indent=2)

# logger.debug(f"Available Tools JSON Schema:\n{AVAILABLE_TOOLS_JSON_SCHEMA}")