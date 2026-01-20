---
name: install-backend-dependency
description: Install a backend Python dependency with uv.
---

Task:

- From `backend/`, run `uv add <dependency>` (use `--dev` for dev
  dependencies) so it targets `backend/.venv`.
- Ensure `backend/pyproject.toml` and the lockfile are updated by the command.
- Run `uv sync` only if needed to install into the venv.

Constraints:

- Keep changes minimal and scoped.

Output:

- List files changed.
- Include any Taskfile commands used.
