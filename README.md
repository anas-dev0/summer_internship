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

| Variable               | Default              | Description                                                      |
| ---------------------- | -------------------- | ---------------------------------------------------------------- |
| `DATABASE_URL`         | `sqlite:///./app.db` | SQLAlchemy connection string. Swap for Postgres/MySQL as needed. |
| `BACKEND_CORS_ORIGINS` | `[]`                 | Comma-separated list of allowed origins.                         |
| `SECRET_KEY`           | placeholder          | Change this in production.                                       |
| `DEBUG`                | `True`               | Toggles FastAPI debug mode.                                      |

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

# RAG Chat

RAG Chat is a document question-answering application. Users create an account, upload documents, and ask questions in conversations. The backend extracts and chunks document content, stores embeddings for semantic search, expands matching results with neighboring chunks, and uses Gemini to generate grounded answers. The React frontend provides authentication, document uploads, conversation history, and streamed chat responses.

## Architecture

```text
React + Vite frontend
                    |
                    v
FastAPI API (/api/v1)
     |       |        |
     v       v        v
Postgres  SeaweedFS  Gemini / PaddleOCR
     |
     +--> ingestion --> Qdrant (vectors)
                                         FalkorDB (chunk graph)
```

### Backend

- `app/main.py` creates the FastAPI application, configures CORS, and initializes storage/database dependencies at startup.
- `app/api/routes/auth.py` provides registration, JWT login, and current-user endpoints.
- `app/api/routes/ingestion.py` uploads documents to S3-compatible storage and starts background ingestion.
- `app/api/routes/conversations.py` manages conversations, message history, synchronous replies, and SSE streaming.
- `app/services/ingestion_workflow/` downloads, classifies, OCRs/parses, verifies, cleans, chunks, and indexes documents.
- `app/services/retrieval_workflow/` searches Qdrant, expands results through FalkorDB, and runs the Gemini chat agent.

### Frontend

The Vite/React client is in `frontend/`. It stores the JWT in `localStorage`, calls the API through `frontend/src/api/`, renders assistant Markdown, and manually parses the `POST` SSE stream used by chat.

## Requirements

- Python 3.12
- Node.js and npm
- Docker Desktop with Docker Compose (recommended for PostgreSQL, SeaweedFS, FalkorDB, and Qdrant)
- Credentials for Gemini, PaddleOCR, and Hugging Face
- NVIDIA Container Toolkit/GPU support when using the Compose configuration as written

## Configuration

Copy `.env.exemple` to `.env` and replace every placeholder with a real value. The filename is intentionally `exemple` in this repository.

```bash
copy .env.exemple .env
```

Important settings:

| Variable                          | Purpose                                        |
| --------------------------------- | ---------------------------------------------- |
| `PROJECT_NAME`                    | API/application name                           |
| `SECRET_KEY`                      | JWT signing secret                             |
| `ALGORITHM`                       | JWT signing algorithm, for example `HS256`     |
| `BACKEND_CORS_ORIGINS`            | Comma-separated allowed frontend origins       |
| `POSTGRES_USER`                   | PostgreSQL username                            |
| `POSTGRES_PASSWORD`               | PostgreSQL password                            |
| `POSTGRES_DB`                     | PostgreSQL database name                       |
| `POSTGRES_PORT`                   | PostgreSQL port                                |
| `S3_ENDPOINT`                     | SeaweedFS S3 endpoint                          |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | S3-compatible storage credentials              |
| `BUCKET_NAME`                     | Bucket used for uploaded documents             |
| `PADDLE_API_KEY`                  | PaddleOCR API key                              |
| `GEMENI_API_KEY`                  | Gemini API key (the spelling matches the code) |
| `HUGGING_FACE_TOKEN`              | Hugging Face access token                      |

Do not commit `.env` or real credentials. Rotate any credentials that have been exposed.

## Run With Docker

The Compose stack starts the API and its infrastructure dependencies:

```bash
docker compose up --build
```

The API is available at `http://localhost:8000`. The frontend is not built or served by the API image, so run it separately:

```bash
cd frontend
npm install
npm run dev
```

The frontend runs at `http://localhost:5173` and proxies `/api` requests to `http://localhost:8000`.

Stop the stack with:

```bash
docker compose down
```

Add `-v` only when you intentionally want to remove the PostgreSQL, SeaweedFS, FalkorDB, Qdrant, and Hugging Face volumes.

## Run Locally

Start PostgreSQL, SeaweedFS, FalkorDB, and Qdrant separately, then install the backend dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Run the frontend in another terminal:

```bash
cd frontend
npm install
npm run dev
```

Useful frontend commands:

```bash
npm run typecheck
npm run build
npm run preview
```

## API

Interactive documentation is available at:

- Swagger UI: `http://localhost:8000/api/v1/docs`
- ReDoc: `http://localhost:8000/api/v1/redoc`
- OpenAPI JSON: `http://localhost:8000/api/v1/openapi.json`

### Health

```http
GET /api/v1/health
```

### Authentication

Register with JSON:

```http
POST /api/v1/auth/register
Content-Type: application/json
```

```json
{
  "full_name": "Ada Lovelace",
  "email": "ada@example.com",
  "password": "secret"
}
```

Log in using OAuth2 form data. The email must be sent as `username`:

```http
POST /api/v1/auth/token
Content-Type: application/x-www-form-urlencoded
```

```text
username=ada@example.com&password=secret
```

Use the returned token on protected routes:

```http
Authorization: Bearer <access_token>
```

The current user endpoint is `GET /api/v1/auth/users/me/`.

### Documents

Upload a document with a multipart field named `file`:

```http
POST /api/v1/documents/upload
Authorization: Bearer <access_token>
Content-Type: multipart/form-data
```

The response is returned after the object is stored and ingestion is scheduled. Processing continues in a FastAPI background task.

### Conversations

| Method | Endpoint                                     | Description                           |
| ------ | -------------------------------------------- | ------------------------------------- |
| `POST` | `/api/v1/conversations`                      | Create a conversation                 |
| `GET`  | `/api/v1/conversations`                      | List the current user's conversations |
| `GET`  | `/api/v1/conversations/{id}/messages`        | Read message history                  |
| `POST` | `/api/v1/conversations/{id}/messages`        | Generate a complete reply             |
| `POST` | `/api/v1/conversations/{id}/messages/stream` | Stream a reply as SSE                 |

Send a message as JSON:

```json
{ "content": "Summarize the uploaded document" }
```

The streaming endpoint emits `tool_start`, `tool_end`, `token`, `error`, and `done` events. The frontend uses this endpoint because the request is a `POST`, which is not supported by the browser `EventSource` API.

## Document Pipeline

1. The uploaded object is stored in SeaweedFS.
2. Files are classified by extension and extracted text. PDFs with little extracted text use OCR; images and unknown formats use OCR as well.
3. MarkItDown or PaddleOCR produces Markdown.
4. Gemini verifies OCR/Markdown output and may correct it.
5. Content is cleaned and chunked with Docling and the `BAAI/bge-m3` tokenizer, using a maximum chunk size of 512 tokens.
6. Chunks are embedded and written to the Qdrant `documents` collection.
7. FalkorDB stores document/chunk nodes plus `CONTAINS`, `NEXT`, and `PREV` relationships.

At query time, BGE-M3 embeds the question, Qdrant returns up to five matches above a `0.5` similarity threshold, and FalkorDB adds adjacent chunks. A Gemini 2.5 Flash agent uses the resulting passages through the `search_documents` tool and cites source document keys in its answer.

## Data and Migrations

The application uses PostgreSQL models for users, documents, conversations, and messages. SQLAlchemy tables are created during startup by `app/db/init_db.py`.

Alembic configuration is present in `alembic.ini`, with migration scripts under the misspelled `alambic/` directory:

```bash
alembic upgrade head
```

The current migration history does not create the initial application tables, so startup `create_all` is currently required for a fresh database. Also note that the application connects to the Docker hostname `postgres`, while the Alembic URL is configured for `localhost`; run migrations from the appropriate network context.

## Repository Layout

```text
app/
    api/                 FastAPI dependencies, routers, and security
    core/                Settings
    db/                  Async SQLAlchemy engine and startup initialization
    models/              User, document, conversation, and message models
    schemas/             Request/response schemas
    services/            S3, title generation, ingestion, and retrieval workflows
alambic/               Alembic environment and revisions
frontend/              Vite React TypeScript application
docker-compose.yml     Local infrastructure stack
Dockerfile             Python 3.12 API image
requirements.txt       Backend dependencies
```

## Current Limitations

- Document status values include the implementation spelling `prossessing`; ingestion failures can leave documents in that state.
- There are no document list, status, download, or delete endpoints. The frontend tracks uploads only for the current browser session.
- Document retrieval is not currently filtered by authenticated user, so indexed content is globally searchable.
- The `documents.html` column exists but is not populated by the ingestion workflow.
- The API container reserves an NVIDIA GPU and the Docker build downloads the BGE-M3 model, which can make setup unsuitable for CPU-only or offline environments without adjustment.
- The Compose API command uses `API_PORT` for the container bind while the port mapping targets container port `8000`; keep `API_PORT=8000` unless the Compose command is adjusted too.
- There is no backend test suite or frontend test script in the repository. Frontend type checking and production builds are available through npm scripts.
