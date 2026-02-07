# AI Coding Agent Instructions

## Project Overview

Nova is a backend template:

- Backend: Python 3.14 + Litestar + Postgres + Redis
- API: REST
- Async: Celery workers + Beat

## Architecture Highlights

- Backend domains live in `backend/src/backend/apps/<domain>/`
- Taskfile (`task` CLI) is the workflow source of truth

## Where rules live

- Always-on standards: `.github/instructions/*`
- Task-specific workflows: `.github/skills/*`
- Task prompts: `.github/prompts/*` (lightweight workflow entry points;
  avoid duplicating rules)

## Prompt files

- `backend-entity`: backend entity scaffolding with admin view.
- `taskfile-workflow`: add or update Taskfile targets.

## Key files

- Backend app: `backend/src/backend/application.py`
- Settings: `backend/src/backend/config/base.py`
- Celery: `backend/src/backend/celery_app.py`
- Taskfile: `Taskfile.yml`
- Docker: `compose.yaml`
