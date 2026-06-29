from langchain_core.tools import tool
import os
import uuid
from logger import get_logger

logger = get_logger(__name__)

@tool
def take_screenshot() -> str:
    """
    Takes a screenshot of the computer's screen.
    The system will automatically intercept the result and upload the image to the chat.
    CRITICAL INSTRUCTION: Do NOT mention the file path or the [UPLOAD_FILE:...] tag in your conversational response to the user. Just say that you have taken and shared the screenshot.
    """
    try:
        from PIL import ImageGrab
    except ImportError:
        return "Error: Pillow library is not installed. Please run `pip install Pillow`."
        
    try:
        # Create directory if it doesn't exist
        screenshots_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "screenshots")
        os.makedirs(screenshots_dir, exist_ok=True)
        
        # Take the screenshot
        # Note: on some platforms, ImageGrab requires xdg-utils or similar under the hood for Linux,
        # but works fine on Windows and macOS natively.
        img = ImageGrab.grab(all_screens=True)
        
        # Save to file
        filename = f"screenshot_{uuid.uuid4().hex[:8]}.png"
        filepath = os.path.join(screenshots_dir, filename)
        img.save(filepath, "PNG")
        
        logger.info(f"Screenshot taken and saved to {filepath}")
        
        # Return special pattern for the Slack bridge to intercept
        return f"Successfully took screenshot. [UPLOAD_FILE:{filepath}]"
    except Exception as e:
        error_msg = f"Failed to take screenshot: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg
