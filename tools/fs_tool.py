import os
import json
import string
from pathlib import Path
from typing import Optional, List
from langchain_core.tools import tool
from logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# SECURITY CONFIGURATION
# ============================================================================

# Whitelist of safe base directories - operations are restricted to these paths
# and their subdirectories only. Add more paths as needed.
SAFE_BASE_DIRS = []

# Add user profile folder
_user_profile = os.environ.get("USERPROFILE")
if _user_profile:
    SAFE_BASE_DIRS.append(Path(_user_profile))

# Add all other drives except the OS drive
_system_drive = os.environ.get("SystemDrive", "C:")
for _drive_letter in string.ascii_uppercase:
    _drive_path = f"{_drive_letter}:\\"
    if _drive_path.startswith(_system_drive):
        continue
    if os.path.exists(_drive_path):
        SAFE_BASE_DIRS.append(Path(_drive_path))

logger.info(f"Configured safe base directories: {SAFE_BASE_DIRS}")
# File extensions to block (prevent reading executable/sensitive files)
BLOCKED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".bin", ".pyc", ".pyo",
    ".class", ".jar", ".sh", ".bat", ".cmd", ".com",
    ".sys", ".drv", ".app"
}

# Maximum file size to read (in bytes) - prevents memory exhaustion
MAX_FILE_SIZE = 1024 * 1024  # 1MB

# Maximum number of results for search operations
MAX_SEARCH_RESULTS = 50

# Files/directories to skip during operations
BLOCKED_PATHS = {
    "__pycache__", ".git", ".venv", "venv", "node_modules",
    ".env", ".aws", ".ssh", ".config", "secrets", "private"
}


# ============================================================================
# SECURITY VALIDATION FUNCTIONS
# ============================================================================

def _is_path_safe(target_path: str) -> tuple[bool, str]:
    """
    Validate that the target path is within whitelisted directories
    and doesn't use path traversal tricks.
    
    Returns: (is_safe, error_message)
    """
    try:
        # Resolve the target path to its absolute form (handles .. and symlinks)
        target = Path(target_path).resolve()
        
        # Check if target is within any whitelisted directory
        for safe_dir in SAFE_BASE_DIRS:
            safe_dir = safe_dir.resolve()
            try:
                # This will raise ValueError if target is not relative to safe_dir
                target.relative_to(safe_dir)
                return True, ""
            except ValueError:
                continue
        
        safe_dirs_str = ", ".join(str(d) for d in SAFE_BASE_DIRS)
        return False, f"Path '{target_path}' is outside whitelisted directories: {safe_dirs_str}"
    
    except Exception as e:
        return False, f"Path validation error: {str(e)}"


def _is_file_readable(file_path: Path) -> tuple[bool, str]:
    """
    Check if a file is safe to read based on extension and other criteria.
    
    Returns: (is_readable, error_message)
    """
    # Check for blocked extensions
    if file_path.suffix.lower() in BLOCKED_EXTENSIONS:
        return False, f"Blocked file extension: {file_path.suffix}"
    
    # Check for blocked paths
    if any(part in BLOCKED_PATHS for part in file_path.parts):
        return False, f"File is in a blocked directory: {file_path}"
    
    # Check file size
    try:
        if file_path.stat().st_size > MAX_FILE_SIZE:
            return False, f"File is too large ({file_path.stat().st_size} bytes, max: {MAX_FILE_SIZE})"
    except Exception as e:
        return False, f"Cannot stat file: {str(e)}"
    
    return True, ""


def _is_dir_accessible(dir_path: Path) -> tuple[bool, str]:
    """
    Check if a directory is safe to list/access.
    
    Returns: (is_accessible, error_message)
    """
    # Check for blocked paths
    if any(part in BLOCKED_PATHS for part in dir_path.parts):
        return False, f"Directory is blocked for security: {dir_path}"
    
    return True, ""


# ============================================================================
# FS TOOL FUNCTIONS
# ============================================================================

@tool
def fs_list_directory(path: str = ".") -> str:
    """
    List files and directories in a given path with read-only access.
    Returns a JSON-formatted summary of contents.
    
    Args:
        path: Directory path to list (defaults to project root)
    
    Returns:
        JSON string with directory contents or error message
    """
    try:
        # Security: Validate path
        is_safe, error_msg = _is_path_safe(path)
        if not is_safe:
            return json.dumps({"error": f"Security Block: {error_msg}"})
        
        target_dir = Path(path).resolve()
        
        # Check if directory is accessible
        is_accessible, error_msg = _is_dir_accessible(target_dir)
        if not is_accessible:
            return json.dumps({"error": f"Security Block: {error_msg}"})
        
        if not target_dir.exists():
            return json.dumps({"error": f"Directory does not exist: {target_dir}"})
        
        if not target_dir.is_dir():
            return json.dumps({"error": f"Path is not a directory: {target_dir}"})
        
        # List contents
        items = {
            "directories": [],
            "files": [],
            "path": str(target_dir)
        }
        
        try:
            for item in sorted(target_dir.iterdir()):
                name = item.name
                
                # Skip blocked paths
                if name in BLOCKED_PATHS:
                    continue
                
                if item.is_dir():
                    items["directories"].append(name)
                elif item.is_file():
                    # Skip blocked extensions in listing preview
                    if item.suffix.lower() not in BLOCKED_EXTENSIONS:
                        items["files"].append({
                            "name": name,
                            "size": item.stat().st_size,
                            "readable": True
                        })
                    else:
                        items["files"].append({
                            "name": name,
                            "size": item.stat().st_size,
                            "readable": False,
                            "reason": "blocked_extension"
                        })
        except PermissionError:
            return json.dumps({"error": f"Permission denied accessing directory: {target_dir}"})
        
        logger.info(f"Listed directory: {target_dir}")
        return json.dumps(items, indent=2)
    
    except Exception as e:
        logger.error(f"Error listing directory: {str(e)}")
        return json.dumps({"error": f"Unexpected error: {str(e)}"})


@tool
def fs_search_files(pattern: str, search_dir: str = ".", file_type: Optional[str] = None) -> str:
    """
    Search for files matching a pattern (glob-style) within whitelisted directories.
    
    Args:
        pattern: File name pattern to search (e.g., "*.py", "config*", "README*")
        search_dir: Directory to search in (defaults to project root)
        file_type: Optional filter by extension (e.g., ".py", ".txt", ".json")
    
    Returns:
        JSON string with matching files or error message
    """
    try:
        # Security: Validate search directory
        is_safe, error_msg = _is_path_safe(search_dir)
        if not is_safe:
            return json.dumps({"error": f"Security Block: {error_msg}"})
        
        search_path = Path(search_dir).resolve()
        
        # Check if directory is accessible
        is_accessible, error_msg = _is_dir_accessible(search_path)
        if not is_accessible:
            return json.dumps({"error": f"Security Block: {error_msg}"})
        
        if not search_path.exists() or not search_path.is_dir():
            return json.dumps({"error": f"Invalid search directory: {search_path}"})
        
        # Perform search
        matches = []
        try:
            for match in search_path.rglob(pattern):
                # Skip blocked paths
                if any(part in BLOCKED_PATHS for part in match.parts):
                    continue
                
                # Filter by file_type if provided
                if file_type and match.suffix.lower() != file_type.lower():
                    continue
                
                # Skip blocked extensions
                if match.suffix.lower() in BLOCKED_EXTENSIONS:
                    continue
                
                if match.is_file():
                    matches.append({
                        "path": str(match.relative_to(search_path)),
                        "full_path": str(match),
                        "size": match.stat().st_size,
                        "extension": match.suffix
                    })
                    
                    # Limit results
                    if len(matches) >= MAX_SEARCH_RESULTS:
                        break
        except PermissionError:
            return json.dumps({"error": f"Permission denied searching: {search_path}"})
        
        result = {
            "pattern": pattern,
            "search_dir": str(search_path),
            "file_type_filter": file_type,
            "results_count": len(matches),
            "matches": matches
        }
        
        logger.info(f"Searched files with pattern '{pattern}' in {search_path}: found {len(matches)} matches")
        return json.dumps(result, indent=2)
    
    except Exception as e:
        logger.error(f"Error searching files: {str(e)}")
        return json.dumps({"error": f"Unexpected error: {str(e)}"})


@tool
def fs_get_file_info(file_path: str) -> str:
    """
    Get metadata about a file without reading its contents.
    
    Args:
        file_path: Path to the file
    
    Returns:
        JSON string with file metadata or error message
    """
    try:
        # Security: Validate path
        is_safe, error_msg = _is_path_safe(file_path)
        if not is_safe:
            return json.dumps({"error": f"Security Block: {error_msg}"})
        
        target_file = Path(file_path).resolve()
        
        if not target_file.exists():
            return json.dumps({"error": f"File does not exist: {target_file}"})
        
        stat_info = target_file.stat()
        info = {
            "path": str(target_file),
            "name": target_file.name,
            "extension": target_file.suffix,
            "size_bytes": stat_info.st_size,
            "is_file": target_file.is_file(),
            "is_dir": target_file.is_dir(),
            "is_symlink": target_file.is_symlink(),
            "created_timestamp": stat_info.st_ctime,
            "modified_timestamp": stat_info.st_mtime,
            "accessed_timestamp": stat_info.st_atime,
            "permissions_mode": stat_info.st_mode,
            "owner_uid": stat_info.st_uid,
            "group_gid": stat_info.st_gid,
            "readable": True
        }
        
        # Check if readable
        if target_file.is_file():
            is_readable, _ = _is_file_readable(target_file)
            info["readable"] = is_readable
        
        logger.info(f"Got file info: {target_file}")
        return json.dumps(info, indent=2)
    
    except Exception as e:
        logger.error(f"Error getting file info: {str(e)}")
        return json.dumps({"error": f"Unexpected error: {str(e)}"})


@tool
def fs_read_file(file_path: str) -> str:
    """
    Read the contents of a file with read-only access and security restrictions.
    Only text files and safe formats are supported.
    
    Args:
        file_path: Path to the file to read
    
    Returns:
        File contents as string or error message
    """
    try:
        # Security: Validate path
        is_safe, error_msg = _is_path_safe(file_path)
        if not is_safe:
            return f"Security Block: {error_msg}"
        
        target_file = Path(file_path).resolve()
        
        if not target_file.exists():
            return f"File does not exist: {target_file}"
        
        if not target_file.is_file():
            return f"Path is not a file: {target_file}"
        
        # Security: Check if file is readable
        is_readable, error_msg = _is_file_readable(target_file)
        if not is_readable:
            return f"Security Block: {error_msg}"
        
        # Read file with encoding detection
        try:
            with open(target_file, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(target_file, 'r', encoding='latin-1') as f:
                    content = f.read()
            except Exception as e:
                return f"Cannot read file (encoding issue): {str(e)}"
        
        logger.info(f"Read file: {target_file}")
        return content
    
    except Exception as e:
        logger.error(f"Error reading file: {str(e)}")
        return f"Unexpected error: {str(e)}"