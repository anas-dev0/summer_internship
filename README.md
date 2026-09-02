# Kortex

Kortex is a document question-answering application built around retrieval-augmented generation. Users create accounts, upload documents, and ask questions in conversations. The system extracts and chunks document content, indexes it for hybrid retrieval, connects related chunks in a graph, and uses Gemini to generate grounded answers. A React frontend provides authentication, document uploads, conversation history, and streamed chat responses.

## Project Structure

```text
app/
  main.py                 FastAPI application and startup lifecycle
  api/                    API dependencies, security, router, and route handlers
    routes/             Authentication, health, ingestion, and conversations
  core/                   Application configuration
  db/                     Async SQLAlchemy engine, sessions, and initialization
  models/                 Users, documents, conversations, and messages
  schemas/                API request and response schemas
  services/
    ingestion_workflow/ Document extraction, OCR, cleaning, verification, and indexing
    retrieval_workflow/ Hybrid retrieval, reranking, graph expansion, and Gemini agent
    s3_client.py         S3-compatible document storage client
    create_title.py      Conversation title generation
frontend/
  src/                    Vite, React, and TypeScript client
    api/                 Backend API clients
    components/          Chat, login, sidebar, composer, and message views
    context/             Authentication state
alambic/                    Alembic environment and database revisions
docker-compose.yml           PostgreSQL and supporting service definitions
Dockerfile                   Backend container image
requirements.txt             Python dependencies
```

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
- `app/services/retrieval_workflow/` performs hybrid dense+sparse retrieval in Qdrant, reranks candidates with a BGE cross-encoder, expands results through FalkorDB, and runs the Gemini chat agent.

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
6. Chunks receive both dense `BAAI/bge-m3` embeddings and sparse `Qdrant/bm25` embeddings, then are written to the Qdrant `documents` collection.
7. FalkorDB stores document/chunk nodes plus `CONTAINS`, `NEXT`, and `PREV` relationships.

### Retrieval Pipeline

At query time, the question is encoded with both `BAAI/bge-m3` and `Qdrant/bm25`. Qdrant performs dense+sparse hybrid search using reciprocal rank fusion (RRF). The default `top_k` is five, but the retriever first keeps a candidate pool four times larger so the `BAAI/bge-reranker-base` cross-encoder can score each query/chunk pair and return the best five results. The current implementation does not apply a similarity-score threshold.

For every reranked hit, FalkorDB adds the immediate `PREV` and `NEXT` chunks. Neighboring chunks are deduplicated, ordered by their original chunk index, and joined into per-document context blocks. A Gemini 2.5 Flash agent uses these passages through the `search_documents` tool and cites source document keys in its answer.

The embedding and reranker models are loaded locally (`local_files_only=True`). The Docker image preloads BGE-M3 and mounts a Hugging Face cache; ensure both required model artifacts are available locally before starting the API in an offline environment.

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
- `fastembed` is imported by the hybrid ingestion and retrieval code but is not currently listed in `requirements.txt`; install it separately or add it to the dependency file before setting up a fresh environment.
- The Compose API command uses `API_PORT` for the container bind while the port mapping targets container port `8000`; keep `API_PORT=8000` unless the Compose command is adjusted too.
- There is no backend test suite or frontend test script in the repository. Frontend type checking and production builds are available through npm scripts.
