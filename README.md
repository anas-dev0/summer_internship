# FastAPI Boilerplate

A minimal, production-ready starting point for FastAPI projects: settings management, SQLAlchemy ORM, a sample CRUD resource, CORS, Docker, and tests already wired up.

## Structure

```
app/
├── main.py                # FastAPI app factory & startup
├── core/
│   └── config.py          # Pydantic settings (reads from .env)
├── db/
│   ├── base_class.py      # SQLAlchemy declarative base
│   ├── session.py         # Engine & session factory
│   └── init_db.py         # Table creation helper
├── models/
│   └── item.py            # Example SQLAlchemy model
├── schemas/
│   └── item.py            # Example Pydantic schemas
└── api/
    ├── deps.py            # Shared dependencies (DB session)
    ├── router.py          # Aggregates all route modules
    └── routes/
        ├── health.py
        └── items.py        # Example CRUD endpoints
tests/
└── test_items.py
```

## Quickstart

### 1. Local (virtualenv)

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/api/v1/docs

### 2. Docker

```bash
cp .env.example .env
docker compose up --build
```

## Configuration

All settings live in `app/core/config.py` and are loaded from environment variables / `.env`. Key ones:

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./app.db` | SQLAlchemy connection string. Swap for Postgres/MySQL as needed. |
| `BACKEND_CORS_ORIGINS` | `[]` | Comma-separated list of allowed origins. |
| `SECRET_KEY` | placeholder | Change this in production. |
| `DEBUG` | `True` | Toggles FastAPI debug mode. |

## Database

This boilerplate uses SQLAlchemy 2.0-style models and creates tables automatically on startup via `init_db()`, which is fine for prototyping.

For production, swap that out for **Alembic** migrations:

```bash
pip install alembic
alembic init alembic
# then configure alembic.ini / env.py to use app.db.base_class.Base.metadata
```

## Adding a new resource

1. Add a model in `app/models/`.
2. Add Pydantic schemas in `app/schemas/`.
3. Add a router in `app/api/routes/` (copy `items.py` as a template).
4. Register it in `app/api/router.py`.

## Testing

```bash
pytest
```

## Notes

- Switch `DATABASE_URL` to Postgres by installing `psycopg2-binary` (already listed, commented out, in `requirements.txt`) and using a URL like `postgresql://user:password@host:5432/dbname`.
- Add authentication (JWT/OAuth2) under `app/core/security.py` and a `deps.get_current_user` dependency when needed — intentionally left out to keep this boilerplate generic.
