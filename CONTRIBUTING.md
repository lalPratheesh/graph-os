# Contributing to GraphOS

Thank you for your interest in contributing to GraphOS! We welcome contributions from developers of all skill levels to help improve this graph-based agent.

---

## 🛠️ Local Development Setup

To set up a local workspace for development:

1. **Fork the Repository** on GitHub.
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/graph-os.git
   cd graph-os
   ```
3. **Create a local branch** for your feature or bug fix:
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Set up a virtual environment** and install dependencies:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   pip install ruff black mypy pre-commit  # Development tools
   ```
5. **Set up local configurations**:
   ```bash
   cp .env.example .env
   cp prompt/USER.md.example prompt/USER.md
   ```

---

## 🎨 Code Style Guidelines

To keep the codebase readable and maintainable, we enforce the following rules:

### Python Styling
- Use **Black** or **Ruff** for code formatting.
- Follow **PEP 8** style guidelines.
- Add type hints to all new function signatures.
- Document classes and functions using descriptive docstrings.

### Linter & Formatter Runs
Before staging your files, format and lint your changes:
```bash
ruff check .
black .
```

---

## 💬 Commit Message Convention

We follow the **Conventional Commits** specification. Commit messages should be structured as follows:

```
<type>(<scope>): <short summary>

[optional body describing technical details]
```

### Allowed Types:
- `feat`: A new feature or capability.
- `fix`: A bug fix.
- `docs`: Documentation updates (README, docs folder).
- `style`: Changes that do not affect code logic (formatting, missing semicolons, etc.).
- `refactor`: Code changes that neither fix a bug nor add a feature.
- `test`: Adding missing tests or correcting existing tests.
- `chore`: Build tasks, package manager changes, or tooling updates.

---

## 🚀 Submitting a Pull Request (PR)

1. **Format and lint** your changes.
2. Ensure any custom tools added have corresponding unit tests.
3. Commit your changes with a conventional commit message.
4. **Push** your branch to your GitHub fork:
   ```bash
   git push origin feature/your-feature-name
   ```
5. Open a **Pull Request** from your fork to our `main` branch.
6. Provide a detailed summary of your changes and reference any related GitHub issues.
