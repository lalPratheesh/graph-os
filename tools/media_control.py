from langchain_core.tools import tool
from logger import get_logger

logger = get_logger(__name__)

@tool
def control_media(action: str) -> str:
    """
    Controls media playback on the computer.
    Supported actions: 'playpause', 'nexttrack', 'prevtrack', 'volumemute', 'volumeup', 'volumedown'
    """
    valid_actions = ['playpause', 'nexttrack', 'prevtrack', 'volumemute', 'volumeup', 'volumedown']
    if action not in valid_actions:
        return f"Error: Invalid action '{action}'. Supported actions are: {', '.join(valid_actions)}"
        
    try:
        import pyautogui
    except ImportError:
        return "Error: pyautogui library is not installed. Please run `pip install pyautogui`."
        
    try:
        # Some platforms may require multiple presses or special handling, but basic press works on Windows
        if action == 'volumeup' or action == 'volumedown':
            # Press multiple times for noticeable volume change (e.g., 5 times = 10% change usually)
            pyautogui.press(action, presses=5)
        else:
            pyautogui.press(action)
            
        logger.info(f"Executed media control action: {action}")
        return f"Successfully executed media control action: {action}"
    except Exception as e:
        error_msg = f"Failed to execute media control action: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg
