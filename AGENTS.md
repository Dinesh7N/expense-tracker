# Agents Guide

Instructions for AI agents working on this codebase.

## Orientation

Read `CLAUDE.md` first for project structure, commands, and conventions.

## Before Making Changes

1. **Read before editing.** Understand the file you're modifying. Check how it's imported and used.
2. **Run the linter** after backend changes: `cd backend && uv run ruff check --fix .`
3. **Run tests** after backend changes: `cd backend && uv run pytest`
4. **Run build** after frontend changes: `cd frontend && bun run build`
5. **Check for regressions.** If you change an API response shape, update both the backend schema and `frontend/src/types/index.ts`.

## Key Constraints

### No Hardcoded Personal Data

This is a generic tool. Never hardcode user-specific values (names, account numbers, passwords) in application code. All user data flows through:
- The **accounts API** (`/api/accounts`) for holder/bank configuration
- The **config file** (`config/bulk_ingest.yaml`) for bulk ingestion rules
- The **database** for categories, rules, and transactions

### API Contract

Backend and frontend communicate through typed contracts:
- Backend: Pydantic schemas in `backend/app/schemas/`
- Frontend: TypeScript interfaces in `frontend/src/types/index.ts`

When changing an endpoint's response shape, update **both sides** and verify with `bun run build`.

### Database Changes

- Always create Alembic migrations for schema changes: `uv run alembic revision --autogenerate -m "description"`
- Never modify migration files after they've been applied
- The app auto-creates tables on startup (`Base.metadata.create_all` in `main.py`), but Alembic is the source of truth for production

### Parser Interface

All statement parsers must:
- Extend `BaseStatementParser` from `parsers/base.py`
- Accept `holder_name`, `holders`, `account_identifier` kwargs (use them or ignore, but accept them)
- Return a `ParseResult` with populated `sections` dict and `file_hash`
- Handle `password` for encrypted PDFs
- Default `card_holder` to `holder_name or "Primary"` — never to a specific person's name

### Analytics Queries

Dashboard analytics (`backend/app/services/analytics.py`) must remain dynamic:
- `monthly_trend()` returns `by_holder: dict` keyed by actual holder names from the DB
- `card_comparison()` returns `by_holder: list[HolderComparison]` — works for any number of holders
- Never use `case(Account.holder_name == "SomeName")` — group by `Account.holder_name` instead

## Common Tasks

### Adding a New Statement Parser

1. Create `backend/app/services/parsers/{bank}_{type}.py`
2. Class with `source_type = "{bank}_{type}"`, extends `BaseStatementParser`
3. Implement `parse()` — extract text/tables from PDF, return `ParseResult`
4. Register in `backend/app/services/parser_registry.py`
5. Add to `SOURCE_ACCOUNT_DEFAULTS` in `backend/app/routers/uploads.py`
6. Add to `SourceType` in `frontend/src/types/index.ts`
7. Add to source dropdown in `frontend/src/pages/UploadPage.tsx`
8. Write a test in `backend/tests/test_parsers.py`

### Adding a Dashboard Widget

1. Add the query function in `backend/app/services/analytics.py`
2. Add the route in `backend/app/routers/dashboard.py`
3. Add response type in `frontend/src/types/index.ts`
4. Add API call in `frontend/src/lib/api.ts`
5. Add the component in `frontend/src/pages/DashboardPage.tsx`

### Adding a New Category Rule

Category rules are managed via the UI or API (`/api/categories/rules`). To add defaults that ship with the project, edit `DEFAULT_RULES` in `backend/app/scripts/seed_categories.py`.

## File Sensitivity

These files must **never** be committed:
- `backend/.env` (API keys)
- `config/bulk_ingest.yaml` (statement passwords, account details)
- `*.pdf` at project root (personal statements)
- `dinesh-statements/` or any `statements/` directory

Safe to commit:
- `backend/.env.example` (template, no secrets)
- `config/bulk_ingest.example.yaml` (placeholder data)

## Testing

- Backend tests live in `backend/tests/`
- Tests use SQLite in-memory (`sqlite://`) — see test fixtures
- Use generic names (Alice, Bob) in test data, not real names
- Run: `cd backend && uv run pytest -v`
