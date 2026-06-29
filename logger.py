import os
import logging
import time
from logging.handlers import RotatingFileHandler

# Define the logs directory
LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")

# Create logs directory if it doesn't exist
if not os.path.exists(LOGS_DIR):
    os.makedirs(LOGS_DIR)

class DayAndSizeRotatingFileHandler(RotatingFileHandler):
    def __init__(self, filename_template, mode='a', maxBytes=0, backupCount=0, encoding=None, delay=False):
        self.filename_template = os.path.abspath(filename_template)
        super().__init__(self._get_daily_filename(), mode, maxBytes, backupCount, encoding, delay)

    def _get_daily_filename(self):
        dir_name = os.path.dirname(self.filename_template)
        base_name = os.path.basename(self.filename_template)
        name, ext = os.path.splitext(base_name)
        date_str = time.strftime("%Y-%m-%d")
        return os.path.abspath(os.path.join(dir_name, f"{name}_{date_str}{ext}"))

    def shouldRollover(self, record):
        current_daily_filename = self._get_daily_filename()
        if self.baseFilename != current_daily_filename:
            return 1
        return super().shouldRollover(record)
        
    def doRollover(self):
        current_daily_filename = self._get_daily_filename()
        if self.baseFilename != current_daily_filename:
            if self.stream:
                self.stream.close()
                self.stream = None
            self.baseFilename = current_daily_filename
            return
        super().doRollover()

# Configure logging
log_file_template = os.path.join(LOGS_DIR, "slack_bot.log")

file_handler = DayAndSizeRotatingFileHandler(
    filename_template=log_file_template, 
    maxBytes=10 * 1024 * 1024, # 10 MB
    backupCount=30,            # Keep up to 30 size-rotated backups per day
    encoding="utf-8"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        file_handler,
        logging.StreamHandler()  # Keeps output visible if you run it manually in a terminal
    ]
)

def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
