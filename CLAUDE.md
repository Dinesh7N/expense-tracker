# Expense Tracker

Local-first personal finance tool. Parse bank and credit card PDF statements, categorize transactions, and visualize spending.

## Tech Stack

- **Backend:** Python 3.14, FastAPI, SQLAlchemy, PostgreSQL, Alembic
- **Frontend:** React 19, TypeScript, Vite, TailwindCSS 4, Recharts
- **Package managers:** uv (backend), bun (frontend)
- **Linting:** ruff (backend), biome (frontend)
- **Containerization:** Docker Compose (postgres + backend + frontend)

## Quick Start

```bash
docker-compose up           # Start everything
# OR run locally:
cd backend && uv run alembic upgrade head && uv run uvicorn app.main:app --reload --port 8000
cd frontend && bun install && bun run dev
```

## Common Commands

### Backend (run from `backend/`)

```bash
uv run uvicorn app.main:app --reload --port 8000   # Dev server
uv run alembic upgrade head                          # Apply migrations
uv run alembic revision --autogenerate -m "msg"      # Create migration
uv run pytest                                        # Run tests
uv run ruff check .                                  # Lint
uv run ruff check --fix .                            # Lint + auto-fix
uv run python -m app.scripts.seed_categories         # Seed default categories
uv run python -m app.scripts.bulk_ingest statements/ --config config/bulk_ingest.yaml
```

### Frontend (run from `frontend/`)

```bash
bun run dev       # Vite dev server at http://localhost:5173
bun run build     # Production build
bun run lint      # Biome lint check
bun run format    # Biome format (writes files)
```

## Project Structure

```
backend/
  app/
    main.py                     # FastAPI app, CORS, router registration
    config.py                   # Env loading (DATABASE_URL, UPLOAD_DIR)
    database.py                 # SQLAlchemy engine + session
    models/                     # SQLAlchemy ORM models
      account.py                #   accounts table
      transaction.py            #   transactions table (indexes on date, account, category)
      category.py               #   categories + category_rules tables
      upload.py                 #   uploads table (tracks ingested PDFs by file_hash)
      transfer_link.py          #   links between transfer transactions
    routers/                    # FastAPI route handlers
      accounts.py               #   CRUD /api/accounts, /api/accounts/holders
      uploads.py                #   POST /api/uploads/preview, /confirm, /ingest
      transactions.py           #   GET/PATCH /api/transactions, bulk update
      dashboard.py              #   Analytics endpoints (summary, trend, comparison)
      categories.py             #   CRUD /api/categories, /api/categories/rules
    schemas/                    # Pydantic request/response models
    services/
      analytics.py              #   Dashboard query logic (dynamic per-holder)
      categorizer.py            #   Rule-based + LLM auto-categorization
      llm_client.py             #   OpenAI/Anthropic LLM abstraction
      parser_registry.py        #   Registry of statement parsers by source_type
      parsers/
        base.py                 #   BaseStatementParser ABC, ParsedTransaction, ParseResult
        hdfc_cc.py              #   HDFC credit card (new + old PDF formats, multi-holder)
        hdfc_bank.py            #   HDFC bank savings
        sbi_bank.py             #   SBI bank savings
        kotak_bank.py           #   Kotak bank savings (table-based extraction)
    scripts/
      seed_categories.py        #   Seed default categories and keyword rules
      bulk_ingest.py            #   Config-driven bulk PDF ingestion
  tests/
  alembic/                      # Database migrations
frontend/
  src/
    App.tsx                     # Routes: /, /upload, /accounts, /transactions, /categories
    lib/api.ts                  # API client (all fetch calls)
    types/index.ts              # Shared TypeScript interfaces
    pages/
      DashboardPage.tsx         # Charts, filters, summary cards
      UploadPage.tsx            # PDF upload with preview → confirm flow
      AccountsPage.tsx          # Account CRUD management
      TransactionsPage.tsx      # Transaction table with bulk categorization
      CategoriesPage.tsx        # Category + rule management
```

## Architecture Notes

### Statement Parsing Flow

1. User uploads PDF via `/api/uploads/preview` with `source_type` and optional `password`
2. Parser (looked up from `parser_registry`) extracts transactions into sections
3. Preview response includes auto-categorization suggestions (rule-based, then LLM fallback)
4. User confirms via `/api/uploads/confirm` — transactions are persisted with dedup via `file_hash`

### Holder/Account Model

- Accounts are user-configured via the UI or API (holder_name, bank_name, account_type)
- Bank parsers accept `holder_name` at parse time (defaults to "Primary")
- HDFC CC parser auto-detects multiple holders from PDF section headers
- Analytics queries (monthly trend, card comparison) are dynamic — they group by whatever holders exist in the database, not hardcoded names

### Adding a New Bank Parser

1. Create `backend/app/services/parsers/new_bank.py` extending `BaseStatementParser`
2. Set `source_type = "new_bank"`
3. Implement `parse()` returning a `ParseResult` with sections
4. Register in `parser_registry.py`
5. Add source_type to `SOURCE_ACCOUNT_DEFAULTS` in `routers/uploads.py`
6. Add to `SourceType` union in `frontend/src/types/index.ts`

## Code Style

### Backend
- ruff with rules: E, F, I, UP — line length 100
- Type hints on all function signatures
- SQLAlchemy 2.0 style (mapped_column, Mapped)
- Pydantic v2 with `model_config = {"from_attributes": True}`

### Frontend
- Biome with recommended rules, double quotes, semicolons, 2-space indent
- Path alias: `@/` → `src/`
- Functional components only, hooks for state

## Environment Variables

See `backend/.env.example`:
- `DATABASE_URL` — PostgreSQL connection string
- `LLM_PROVIDER` — `openai`, `anthropic`, `ollama`, or `openrouter`
- `LLM_MODEL` — model name for categorization
- `LLM_API_KEY` — API key (optional; rule-based categorization works without it)

## Sensitive Data

- Never commit `backend/.env`, statement PDFs, or `config/bulk_ingest.yaml`
- These are covered by `.gitignore`
- `config/bulk_ingest.example.yaml` is the template for bulk ingestion config
