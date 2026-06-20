import os
import logging

# Configure logging to write to a file and the terminal
log_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slack_bot.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file_path, encoding="utf-8"),
        logging.StreamHandler()  # Keeps output visible if you run it manually in a terminal
    ]
)

def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
