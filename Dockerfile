# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /code

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 1. Heavy ML stack (PyTorch/CUDA, Docling, transformers) in its own layer: it is
#    only rebuilt when requirements-ml.txt changes. The pip cache mount keeps
#    downloaded wheels between builds, so even then nothing is downloaded twice.
COPY requirements-ml.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements-ml.txt

# 2. Embedding + reranker models (depend only on layer 1).
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-reranker-base')"

# 3. Everything else: changing these requirements only reinstalls small packages.
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt

# Cache the Gemini tokenizer so token counting works offline
RUN python -c "from google.genai.local_tokenizer import LocalTokenizer; LocalTokenizer(model_name='gemini-2.5-flash')"

COPY ./app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
