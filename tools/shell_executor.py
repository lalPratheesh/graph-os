import subprocess
import re
import shlex
from langchain_core.tools import tool

try:
    import psutil
except ImportError:
    psutil = None

# List of dangerous commands/executables to block
DANGEROUS_TOKENS = {
    "rm", "rmdir", "rd", "del", "erase", "remove-item",
    "format", "diskpart", "vssadmin", "bcdedit",
    "reg", "regedit", "icacls", "takeown", "attrib",
    "set-executionpolicy", "stop-process", "kill", "taskkill",
    "shutdown", "restart-computer"
}

def _is_safe_command(command: str) -> tuple[bool, str]:
    """Check if the command contains any forbidden keywords."""
    # Tokenize the command by spaces, pipes, ampersands, semicolons, and quotes
    tokens = re.split(r'[\s|&;"\']+', command.lower())
    for token in tokens:
        if token in DANGEROUS_TOKENS:
            return False, token
    return True, ""


# 1. POSITIVE SECURITY MODEL (ALLOWLIST)
# Instead of guessing what is dangerous, explicitly define what is allowed.
# Only these exact base executables will be permitted to run.
ALLOWED_EXECUTABLES = {
    "ls", "pwd", "echo", "whoami",
    "systeminfo", "tasklist", "ipconfig"
}

@tool
def execute_shell_command(command_string: str) -> str:
    """
    Executes an allowed shell command on the local machine and returns the output.
    """
    if not command_string or not command_string.strip():
        return "Error: Command string is empty."

    try:
        # 2. SAFE PARSING
        # shlex.split securely breaks the string into a list of arguments, 
        # handling quotes correctly, just like a shell would, BUT without 
        # interpreting dangerous operators like pipes (|), redirects (>), or ANDs (&&).
        # NOTE: posix=False is REQUIRED for Windows to preserve backslashes in paths.
        is_posix = False
        parsed_command = shlex.split(command_string, posix=is_posix)
    except ValueError as e:
        # Catches missing closing quotes and syntax errors
        return f"Error parsing command string: {str(e)}"

    if not parsed_command:
        return "Error: No valid command parsed."

    base_executable = parsed_command[0].lower()

    # 3. ENFORCE THE ALLOWLIST
    if base_executable not in ALLOWED_EXECUTABLES:
        return f"Security Block: The command '{base_executable}' is not permitted. Allowed executables are: {', '.join(ALLOWED_EXECUTABLES)}. Please stop retrying forbidden commands."

    try:
        # 4. SECURE EXECUTION (shell=False)
        # By passing a list and keeping shell=False, the OS directly executes the 
        # binary and treats everything else strictly as arguments, NOT as chained commands.
        result = subprocess.run(
            parsed_command,
            shell=False,       # CRITICAL: Disables system shell evaluation
            text=True,
            capture_output=True,
            timeout=60
        )
        
        output = []
        if result.stdout:
            output.append(f"STDOUT:\n{result.stdout.strip()}")
        if result.stderr:
            output.append(f"STDERR:\n{result.stderr.strip()}")
            
        if result.returncode != 0:
            output.insert(0, f"Command failed with exit code {result.returncode}.")
            
        return "\n".join(output) if output else "Command executed successfully with no output."
        
    except subprocess.TimeoutExpired:
        return "Command execution timed out after 60 seconds."
    except FileNotFoundError:
        return f"Error: The executable '{base_executable}' was not found on the system."
    except Exception as e:
        return f"An unexpected error occurred: {str(e)}"


@tool
def get_battery_status() -> str:
    """
    Returns the current battery charge percentage, power status, and estimated remaining time.
    """
    if psutil is None:
        return "Error: Battery status is unavailable because the psutil package is not installed."

    try:
        battery = psutil.sensors_battery()
    except Exception as e:
        return f"Error reading battery status: {str(e)}"

    if battery is None:
        return "Battery information is unavailable. This system may not have a battery sensor."

    power_plugged = battery.power_plugged is True or battery.power_plugged == 2
    percent = int(round(battery.percent))
    secs_left = battery.secsleft
    status = "charging" if power_plugged and percent < 100 else "full" if power_plugged else "discharging"

    lines = [
        f"Battery level: {percent}%",
        f"Power plugged in: {'yes' if power_plugged else 'no'}",
        f"Battery status: {status}",
    ]

    if secs_left == psutil.POWER_TIME_UNLIMITED:
        lines.append("Estimated time remaining: unavailable while on AC power")
    elif secs_left == psutil.POWER_TIME_UNKNOWN or secs_left < 0:
        lines.append("Estimated time remaining: unavailable")
    else:
        hours, minutes = divmod(int(secs_left), 3600)
        minutes //= 60
        if hours:
            lines.append(f"Estimated time remaining: {hours}h {minutes}m")
        else:
            lines.append(f"Estimated time remaining: {minutes}m")

    return "\n".join(lines)
