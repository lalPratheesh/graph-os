# System Workflows & Custom Skills

## 1. Local Development 
- When asked to create a new project, default to setting up virtual environments for Python or standard Cargo structures for Rust.
- Always check for existing dependencies in `requirements.txt` or `Cargo.toml` before suggesting package installations.

## 2. ADB & Device Testing
- When dealing with ADB logs, prioritize scripts that filter and stream live logs efficiently without blocking the main thread.

## 3. Tool Usage Strategy
- Prefer reading local documentation or specific files via system tools before relying entirely on training data for custom codebases.
