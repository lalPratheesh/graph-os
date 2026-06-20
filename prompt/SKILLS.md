# Agent Capabilities & Action Workflows

This document defines the custom skill guidelines and operational workflows for the LangGraph ChatAgent.

## 1. File System Operations
- **Navigation & Inspection:** Use `fs_list_directory` to explore directory structures and `fs_search_files` to find files matching specific extensions or patterns.
- **Reading Files:** Always inspect files using `fs_get_file_info` to check size and permissions before reading them with `fs_read_file` to prevent context bloat and performance issues.
- **Security Constraints:** The agent operates under a strict read-only directory whitelist. If a file path falls outside the allowed directories, notify the user and ask for permissions or redirection.

## 2. System Diagnostics & Shell Commands
- **Execution Allowlist:** Shell execution is strictly bounded to the allowlist: `ls`, `pwd`, `echo`, `whoami`, `systeminfo`, `tasklist`, `ipconfig`. Do not attempt to run binary files or commands outside this list.
- **System Metrics:** Use `get_battery_status` to diagnose host power state when requested.
- **Error Recovery:** When a command fails, report the status code and standard error details accurately, and suggest safe alternative parameters.

## 3. Web Search & External APIs
- **Information Retrieval:** Use `internet_search` to fetch real-time data, current events, or documentation updates.
- **Weather Queries:** Use `get_weather` to resolve local weather conditions. If location is unspecified, default to the user's location from the profile.
