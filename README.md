# Kortex

Kortex is a document question-answering application built around retrieval-augmented generation. Users create accounts, upload documents, and ask questions in conversations. The system extracts and chunks document content, indexes it for hybrid retrieval, connects related chunks in a graph, and uses Gemini to generate grounded answers. Long conversations use persisted, incremental context summaries while retaining the most recent messages for continuity. A React frontend provides authentication, document uploads, conversation history, and streamed chat responses.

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
    conversation_context.py  Bounded conversation history and summarization
    llm.py               Gemini client factory (v1beta API, optional rate limiting)
    observability.py     Langfuse tracing, spans and KPI scores
eval/                     Retrieval benchmark (corpus, golden set, ablations, report)
tests/                    Unit tests (pytest)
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
- `app/services/conversation_context.py` keeps model input within a token budget (counted offline with the Gemini tokenizer). It incrementally summarizes older messages with Gemini, stores the summary on the conversation, and combines that memory with recent messages and the current prompt.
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

| Variable                           | Purpose                                                              |
| ---------------------------------- | -------------------------------------------------------------------- |
| `PROJECT_NAME`                     | API/application name                                                 |
| `SECRET_KEY`                       | JWT signing secret                                                   |
| `ALGORITHM`                        | JWT signing algorithm, for example `HS256`                           |
| `BACKEND_CORS_ORIGINS`             | Comma-separated allowed frontend origins                             |
| `CONVERSATION_CONTEXT_MAX_TOKENS`  | Token budget for conversation memory + recent messages + prompt (default `32000`) |
| `CONVERSATION_SUMMARIZE_AT`        | Summarize when the context reaches this share of the budget (default `0.9`) |
| `CONVERSATION_SUMMARIZE_TO`        | ...until recent messages + prompt fit in this share (default `0.5`) |
| `CONVERSATION_SUMMARY_CHUNK_TOKENS`| Maximum history tokens sent per summarization call (default `12000`) |
| `POSTGRES_USER`                    | PostgreSQL username                                                  |
| `POSTGRES_PASSWORD`                | PostgreSQL password                                                  |
| `POSTGRES_DB`                      | PostgreSQL database name                                             |
| `POSTGRES_PORT`                    | PostgreSQL port                                                      |
| `S3_ENDPOINT`                      | SeaweedFS S3 endpoint                                                |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY`  | S3-compatible storage credentials                                    |
| `BUCKET_NAME`                      | Bucket used for uploaded documents                                   |
| `PADDLE_API_KEY`                   | PaddleOCR API key                                                    |
| `GEMENI_API_KEY`                   | Gemini API key (the spelling matches the code)                       |
| `HUGGING_FACE_TOKEN`               | Hugging Face access token                                            |
| `CHAT_MODEL`                       | Chat agent model as `provider:model` (default `google_genai:gemini-2.5-flash`; also `mistralai:…`, `groq:…`, `openai:…`) |
| `UTILITY_MODEL`                    | Model for conversation summaries and titles (default `google_genai:gemini-2.5-flash`) |
| `VERIFICATION_MODEL`               | Gemini model for ingestion verification (needs native PDF/image input, default `gemini-2.5-flash`) |
| `LLM_API_KEY` / `LLM_BASE_URL`     | Key for a non-Gemini provider; base URL for any OpenAI-compatible API |
| `LLM_RPM_LIMITS`                   | Client-side requests/minute per model, e.g. `gemini-2.5-flash=10,gemini-2.5-flash-lite=15` |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | Langfuse project keys (optional; tracing is off when empty) |
| `LANGFUSE_HOST`                    | Langfuse URL (default `https://cloud.langfuse.com`)                   |

Do not commit `.env` or real credentials. Rotate any credentials that have been exposed.

### LLM providers

Every model is created in `app/services/llm.py` from a `provider:model` string (`google_genai`, `mistralai`, `groq`, or `openai` with `LLM_BASE_URL` for any OpenAI-compatible API).

- `CHAT_MODEL` is the default chat model.
- `CHAT_MODELS` lists extra models users can pick in the chat header's model selector (`GET /api/v1/models`). Models whose provider key is missing are shown disabled.
- Each assistant message records the model that wrote it.

```env
CHAT_MODEL="google_genai:gemini-2.5-flash"
CHAT_MODELS="mistralai:mistral-small-latest,groq:openai/gpt-oss-120b"
MISTRAL_API_KEY="..."
GROQ_API_KEY="..."
UTILITY_MODEL="google_genai:gemini-2.5-flash-lite"   # summaries and titles
```

**Ollama server.** Point `OLLAMA_BASE_URL` at any Ollama server (for example one running on another machine) and list its models as `ollama:<name>`. It needs a URL, not an API key. The model name keeps its own colon (`ollama:qwen3.5:9b`), and the model must support tool calling. From inside Docker, a server on the host machine is `http://host.docker.internal:11434`. To see the names a server offers, open `<url>/api/tags`.

```env
OLLAMA_BASE_URL="http://my-gpu-box:11434"
CHAT_MODELS="ollama:qwen3.5:9b"
```

After changing `.env`, recreate the API container so it reads the new values: `docker compose up -d --no-build api`.

The chat model must support tool calling. Ingestion verification always uses Gemini, because it sends the original PDF or image to the model. Token counting uses the Gemini tokenizer; for other models the counts are approximate, which the context budget's safety margin covers.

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

The Dockerfile installs the heavy ML stack (`requirements-ml.txt`: PyTorch, Docling, transformers) and downloads the embedding models in their own layers, with a persistent pip cache. Editing `requirements.txt` afterwards only reinstalls the small packages.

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

#### Context Summarization

Both conversation message endpoints use the same bounded-context builder before calling the Gemini agent. Sizes are measured in **tokens** with the Gemini tokenizer, run locally through the SDK's `LocalTokenizer` (Gemini 2.5 shares Gemma 3's vocabulary). It costs no API call and takes about 1 ms per message, and the Docker image caches it. If it cannot load, a conservative estimate of 1 token per 3 characters is used.

Summarization uses a high and a low watermark:

1. **Trigger:** when memory + unsummarized messages + the new prompt exceed `CONVERSATION_SUMMARIZE_AT` (90%) of `CONVERSATION_CONTEXT_MAX_TOKENS`.
2. **Action:** the oldest messages are sent to the summary model in chunks and merged into the conversation's memory, until the recent messages + prompt fit in `CONVERSATION_SUMMARIZE_TO` (50%). The memory itself is capped at 25% of the budget, so the context is at most ~75% full right after summarizing.
3. The summary and the number of messages it covers are persisted. The original message history is never deleted or changed.
4. The agent receives the memory, the recent messages and the current prompt.

The gap between the watermarks means summarization runs once every several turns, not on every message. In a simulated 150-turn chat, the previous implementation called the summarizer on 146 turns. The watermark version called it on 72 turns at a comparable ~2.5k-token budget, and on 3 turns with the default 32k budget.

The budget covers the conversation only. The system prompt and the passages returned by the search tool come on top of it, which is why the default is far below Gemini 2.5 Flash's 1M-token window: very long prompts are slower and costlier, exceed free-tier tokens-per-minute limits, and models use information buried in them less reliably. The summary is stored in the `conversations.summary` column, and `conversations.summary_message_count` records how much history it covers. The summary is persisted for both synchronous requests and streaming requests, including when a streamed generation fails after the summary has been updated.

## Document Pipeline

1. The uploaded object is stored in SeaweedFS.
2. Files are classified by extension and extracted text. PDFs with little extracted text use OCR; images and unknown formats use OCR as well.
3. MarkItDown or PaddleOCR produces Markdown.
4. Gemini verifies OCR/Markdown output and may correct it.
5. The Markdown is rendered to HTML (`marko`, GitHub-flavoured: headings, lists, tables; PaddleOCR's HTML tables pass through), cleaned, and chunked with Docling's `HybridChunker` and the `BAAI/bge-m3` tokenizer, using a maximum chunk size of 512 tokens. Each chunk keeps its section headings, which are prepended to the text that is embedded and reranked.
6. Chunks receive both dense `BAAI/bge-m3` embeddings and sparse `Qdrant/bm25` embeddings, then are written to the Qdrant `documents` collection.
7. FalkorDB stores document/chunk nodes plus `CONTAINS`, `NEXT`, and `PREV` relationships.

### Retrieval Pipeline

At query time, the question is encoded with both `BAAI/bge-m3` and `Qdrant/bm25`. Qdrant performs dense+sparse hybrid search using reciprocal rank fusion (RRF). The default `top_k` is five, but the retriever first keeps a candidate pool four times larger so the `BAAI/bge-reranker-base` cross-encoder can score each query/chunk pair and return the best five results. The current implementation does not apply a similarity-score threshold.

Every search is filtered on the `user_id` stored in each chunk's Qdrant payload, so users only ever retrieve their own documents. The server passes the user id to the search tool through the LangChain run config; the model cannot see or change it, and the tool returns nothing if it is missing.

For every reranked hit, FalkorDB adds the immediate `PREV` and `NEXT` chunks. Neighboring chunks are deduplicated, ordered by their original chunk index, and joined into per-document context blocks. A Gemini 2.5 Flash agent uses these passages through the `search_documents` tool and cites source document keys in its answer.

The embedding and reranker models are loaded locally (`local_files_only=True`). The Docker image preloads BGE-M3 and mounts a Hugging Face cache; ensure both required model artifacts are available locally before starting the API in an offline environment.

## Data and Migrations

The application uses PostgreSQL models for users, documents, conversations, and messages. SQLAlchemy tables are created during startup by `app/db/init_db.py`. Conversations include `summary` and `summary_message_count` fields for persisted context memory.

Alembic configuration is present in `alembic.ini`, with migration scripts under the misspelled `alambic/` directory. The Compose file mounts them into the API container and sets `ALEMBIC_DATABASE_URL` for the Docker network, so migrations can be run with:

```bash
docker compose exec api alembic upgrade head
```

The migration history does not create the initial application tables, so startup `create_all` is still required for a fresh database. `create_all` does not alter existing tables: on an existing database, run `alembic upgrade head` to add the newer columns (conversation summary, document ingestion metrics and error, message feedback and trace id). The latest migration only adds columns that are missing, so it is safe on databases created either way. Outside Docker, Alembic uses `localhost` unless `ALEMBIC_DATABASE_URL` is set.

**Documents ingested before per-user filtering** have no `user_id` in their Qdrant payload, so they are no longer returned by search. Re-upload them, or delete the Qdrant collection and FalkorDB graph and re-ingest. Their FalkorDB chunks also stored text under `text_preview` (which the retriever never read). To keep the old graph data, run this once in the FalkorDB browser: `MATCH (c:Chunk) WHERE c.text IS NULL SET c.text = c.text_preview`.

Documents move through `pending` → `prossessing` → `completed` or `failed`. A failed ingestion stores its error message on the document instead of staying in the processing state.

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

## Observability (Langfuse)

Kortex is instrumented with [Langfuse](https://langfuse.com), the open-source LLM tracing platform. With the keys empty, tracing is disabled and nothing changes. To enable it:

1. Create a free account at [cloud.langfuse.com](https://cloud.langfuse.com) (EU region; `us.cloud.langfuse.com` for the US region), then an organization and a project.
2. In the project, open **Settings → API Keys → Create new API keys** and copy the public key (`pk-lf-…`), secret key (`sk-lf-…`) and host.
3. Add them to `.env`:

   ```env
   LANGFUSE_PUBLIC_KEY="pk-lf-..."
   LANGFUSE_SECRET_KEY="sk-lf-..."
   LANGFUSE_HOST="https://cloud.langfuse.com"
   ```
4. Recreate the API container: `docker compose up -d --no-build api`. `GET /api/v1/health` now returns `"tracing": true`.
5. Chat or upload a document, then open **Tracing → Traces** in Langfuse (traces arrive within a few seconds).

Traces contain questions, retrieved passages and answers. Langfuse can also be [self-hosted](https://langfuse.com/self-hosting) to keep that data on your own infrastructure.

- **One trace per chat turn**, grouped by conversation (session) and user: the agent, each Gemini call (tokens and cost), the `search_documents` tool, and the retrieval steps (query embedding, Qdrant search, reranking, graph expansion) as nested spans.
- **One trace per ingestion**: each LangGraph node (download, classify, OCR, Gemini verification, chunking, Qdrant, FalkorDB) is a span.
- **Custom scores**: `ttft_ms` and `stream_total_ms` per answer, `summary_compression_ratio` when memory is summarized, `ingestion_success`, `ingestion_seconds`, `seconds_per_page`, `chunk_count`, `verification_corrected` per document, and `user_feedback` (👍 = 1 / 👎 = −1 from the chat UI, also stored in `messages.feedback`).

These give the runtime KPIs in the Langfuse dashboards: latency p50/p95, time to first token, token cost per answer and per document, error rate, and user satisfaction.

Feedback endpoint:

```http
POST /api/v1/conversations/{conversation_id}/messages/{message_id}/feedback
Content-Type: application/json

{ "value": 1 }
```

## Evaluation & KPIs

The `eval/` harness measures the pipeline with reproducible numbers. See [`eval/README.md`](eval/README.md) for the full workflow and metric definitions.

| Area | Metrics |
|---|---|
| Retrieval (traditional fixed-size RAG → hybrid chunker → + BM25 → + reranker → + graph) | Hit@1/5, Recall@5, MRR@10, nDCG@10, context recall, context tokens, latency p50/p95 |
| Ingestion | Success rate, seconds per page (OCR vs. text path), verification correction rate |

```bash
docker compose exec api python -m eval.build_public_corpus     # 16 Wikipedia articles -> eval/corpus/
docker compose exec -e VERIFY_EXTRACTION=false api python -m eval.ingest_corpus --reset
docker compose exec api python -m eval.export_chunks
docker compose exec api python -m eval.build_fixed_index       # fixed-size baseline
docker compose exec api python -m eval.retrieval_eval --extra  # no LLM calls
docker compose exec api python -m eval.report                  # -> eval/results/REPORT.md
```

Answer quality (generation) is not evaluated yet.

### Retrieval benchmark results

105 questions (EN + FR, written from the documents with verbatim evidence quotes) over a public corpus of 16 Wikipedia articles on overlapping topics (`eval/corpus/`). A result counts as relevant when it contains the evidence quote, so different chunking strategies are compared fairly. No LLM calls are involved. Full report: [`eval/results/REPORT.md`](eval/results/REPORT.md).

| Configuration | Hit@1 | MRR@10 | Context recall | Context tokens |
|---|---|---|---|---|
| 1. Traditional RAG: fixed-size chunks + dense | 62.9% | 0.772 | 94.3% | 2,423 |
| 2. Hybrid chunker (Docling) + dense | 77.1% | 0.857 | 98.6% | 1,608 |
| 3. + BM25 hybrid search (RRF) | 84.8% | 0.896 | 95.2% | 1,665 |
| 4. + cross-encoder reranker | 85.7% | 0.910 | 95.7% | 1,673 |
| 5. + graph context expansion (**Kortex**) | 85.7% | 0.910 | **99.0%** | 3,640 |

![Retrieval benchmark](eval/results/retrieval_ablation.png)

With 105 questions, one question is worth about 1 percentage point, so differences of 1–2 points between neighbouring rows are within noise; the overall trend (Hit@1 +22.8 points, MRR +0.138) is not.

## Tests

```bash
docker compose exec api python -m pytest      # inside the stack
pip install -r requirements-ci.txt && pytest  # or locally, light dependencies only
```

The unit tests cover the retrieval metrics, context assembly and the per-user filter, the conversation memory budget logic, report generation, and the no-op behavior of tracing. GitHub Actions runs ruff, pytest and the frontend type check on every push.
