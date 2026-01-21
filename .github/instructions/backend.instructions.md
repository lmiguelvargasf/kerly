---
applyTo: "backend/**/*, Taskfile.yml, compose.yaml"
---

# Backend instructions

## Scope boundary

- Keep all backend logic within `backend/`. Do not import from `frontend/`.
- Cross-repo changes are allowed only when required by the task.
- `.env.example` / README updates when backend env vars or workflows change.

## Technology stack & standards

- Framework: Litestar (`litestar[standard]`). Prefer `async def` handlers for
   IO.
- ORM: SQLAlchemy via Advanced Alchemy (async, Postgres via `asyncpg`).
- Python: `>=3.14` (modern typing; keep type hints accurate for `ty`).
- Settings/validation: `pydantic-settings` (Pydantic v2).
- Package manager: `uv` (`uv.lock` exists). Do not add packages without explicit
   permission.

## Conventions

- Follow existing Litestar conventions and project structure.
- Avoid drive-by refactors; change only what the task requires.

## Database & migrations

- Do not manually change DB schema/state outside the migration workflow.
- Any SQLAlchemy model/table change requires a migration and a note on how to
   apply it.
- Never generate migrations manually. Always generate migrations by running the
   Taskfile command `backend:migrate:make`.
- To revert the latest migration, run `task backend:revert-migration`.
- Prefer Taskfile workflows. If a required workflow is missing
   (e.g., “create a migration”), add a Task target rather than documenting
   multi-step manual commands as the official process.

## REST endpoints (Litestar controllers)

- REST endpoints live in `backend/src/backend/apps/**/controllers.py` and should
   use Litestar `Controller` classes.
- Prefer `msgspec.Struct` for request/response bodies (Pydantic only for
   settings).
- Keep handlers thin; move non-trivial logic into `services.py`.
- Pagination (lists):
  - Prefer cursor/keyset pagination over offsets.
  - Use Litestar’s `AbstractAsyncCursorPaginator` and return
    `{ items: [...], page: { next_cursor, limit, has_next } }`.
  - If a filter/sort changes, clients must reset pagination (drop `cursor`).
      Reusing a cursor with different filters should return 400.

## Backend entity definition (when creating a new entity)

### Naming conventions

| Layer            | Pattern             | Example         |
| ---------------- | ------------------- | --------------- |
| Model (ORM)      | `{Entity}Model`     | `UserModel`     |
| Service          | `{Entity}Service`   | `UserService`   |
| Admin View       | `{Entity}AdminView` | `UserAdminView` |
| Table name       | lowercase singular  | `"user"`        |

### File structure

```text
backend/src/backend/
├── apps/{app_name}/
│   ├── __init__.py
│   ├── models.py           # SQLAlchemy models
│   ├── services.py         # Service + Repository
└── admin/views/
    ├── __init__.py         # ADMIN_VIEWS registry
    └── {entity}.py         # Admin view for entity
```

### Required steps

1. Model (`models.py`)
   - Inherit from `IdentityAuditBase`.
   - Use `Mapped[]` with `mapped_column()`.
   - Set `__tablename__` to lowercase singular.
2. Service (`services.py`)
   - Inherit from `SQLAlchemyAsyncRepositoryService[EntityModel]`.
   - Define nested `Repo` with `model_type`.
3. REST list pagination (when adding REST list endpoints)
   - Use cursor pagination with `limit` + optional `cursor` and the
     `{ items, page }` response envelope.
4. Admin view (`backend/src/backend/admin/views/{entity}.py`): inherit from
   `ModelView`, set label/name/identity, and export `view`.
5. Admin registration (`backend/src/backend/admin/views/__init__.py`): add the
   new view to `ADMIN_VIEWS`.
6. Migration: generate and apply a migration using Taskfile targets (review
   the generated file).

## Validation workflow

Before declaring a backend task complete:

- Run `task backend:format`, `task backend:lint`, `task backend:typecheck`,
  `task backend:test`.
