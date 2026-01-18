# AI Coding Agent Instructions

## Project Overview

Nova is a full-stack template:

- Backend: Python 3.14 + Litestar + Postgres + Redis
- Frontend: TypeScript + Next.js 16 + React 19
- API: REST
- Async: Celery workers + Beat

## Architecture Highlights

- Backend domains live in `backend/src/backend/apps/<domain>/`
- Frontend App Router in `frontend/src/app/`, features in
  `frontend/src/features/`
- Taskfile (`task` CLI) is the workflow source of truth

## Where rules live

- Always-on standards: `.github/instructions/*`
- Task-specific workflows: `.github/skills/*`
- Task prompts: `.github/prompts/*` (lightweight workflow entry points;
  avoid duplicating rules)

## Prompt files

- `backend-entity`: backend entity scaffolding with admin view.
- `frontend-feature`: Next.js feature + tests.
- `taskfile-workflow`: add or update Taskfile targets.

## Key files

- Backend app: `backend/src/backend/application.py`
- Settings: `backend/src/backend/config/base.py`
- Celery: `backend/src/backend/celery_app.py`
- Frontend home: `frontend/src/app/page.tsx`
- Next config: `frontend/next.config.ts`
- Taskfile: `Taskfile.yml`
- Docker: `compose.yaml`
