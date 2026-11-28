# Kortex evaluation harness

Measures Kortex's retrieval with reproducible numbers, plus ingestion KPIs.
Answer quality (generation) is not evaluated yet. Every script
writes `results/<name>_<timestamp>.json` plus `results/<name>_latest.json`,
and `report.py` turns the latest results into `results/REPORT.md`.

All commands run **inside the API container**, which has the models and can
reach Qdrant, FalkorDB and PostgreSQL by hostname:

```bash
docker compose exec api python -m eval.<script>
```

## Retrieval benchmark (no LLM calls)

Compares traditional RAG with Kortex's pipeline, adding one stage at a time:

| # | Configuration | What changes |
|---|---|---|
| 1 | Fixed-size chunks + dense | 512-token windows (64 overlap) of the same extracted Markdown, BGE-M3 |
| 2 | Hybrid chunker + dense | Docling structure-aware chunks (sections, tables, headings prepended) |
| 3 | + BM25 (hybrid search) | dense + sparse BM25, fused with reciprocal rank fusion |
| 4 | + cross-encoder reranker | BGE reranker rescoring a 4× wider candidate pool |
| 5 | + graph context expansion | FalkorDB PREV/NEXT neighbours added to the context (production) |

```bash
docker compose exec api python -m eval.build_public_corpus          # 16 Wikipedia articles -> eval/corpus/*.docx
docker compose exec -e VERIFY_EXTRACTION=false api python -m eval.ingest_corpus --reset
docker compose exec api python -m eval.export_chunks                # -> data/chunks.jsonl
docker compose exec api python -m eval.build_fixed_index            # baseline index for configuration 1
docker compose exec api python -m eval.retrieval_eval --extra
docker compose exec api python -m eval.report                       # -> results/REPORT.md
```

`VERIFY_EXTRACTION=false` skips the Gemini double-check during ingestion: the
corpus consists of clean digital documents, so the whole benchmark runs without
any LLM call. All five configurations read the same extracted text.

### Corpus

`eval/corpus/` holds 16 Wikipedia articles (11 English, 5 French) about
overlapping Tunisia-related topics, converted to Word documents with
headings, lists, the infobox and data tables (`build_public_corpus.py`;
sources, revisions and the CC BY-SA licence are in `corpus/SOURCES.md`).
Overlapping topics are deliberate: the same cities, people and dates appear
in several documents, so retrieval has to beat realistic distractors.

### Golden set

`data/golden.jsonl`, one question per line:

| Field | Meaning |
|---|---|
| `id` | unique id (`q001`…) |
| `question` | what a user would ask |
| `reference_answer` | the correct answer, short |
| `evidence` | verbatim quotes from the documents that answer the question (two for `multi_chunk`, empty for `unanswerable`) |
| `doc_names` | the documents the evidence comes from |
| `type` | `factual`, `table`, `paraphrase` (worded differently from the text), `keyword` (rare names/numbers), `multi_chunk` or `unanswerable` |
| `language` | `en` or `fr` |

**Relevance is judged by content, not chunk ids:** a retrieved chunk is
relevant when it contains an evidence quote (after normalising case, accents,
punctuation and table formatting; numbers must match exactly). This is what
makes fixed-size and structure-aware chunkings comparable.
`retrieval_eval` first checks that every quote exists in both indexes and
lists any that don't (`--strict` stops instead).

The questions were written by Claude from `chunks.jsonl`, not by the Gemini
model used for generation, and should be **reviewed by hand** before quoting
the numbers.

## Report

```bash
docker compose exec api python -m eval.report   # -> results/REPORT.md + results/retrieval_ablation.png
```

`results/retrieval_before_reranker_fix.json` is the benchmark run made before
the reranker fix (MRR@10 0.795 with the reranker on), kept as evidence.

## Metric definitions

- **Recall@5**: share of the relevant chunks found in the top 5 results.
- **MRR@10**: mean of 1 / rank of the first relevant chunk.
- **nDCG@10**: ranking quality that rewards relevant chunks near the top.
- **Context recall**: share of relevant chunks present in the context the LLM
  actually receives (top 5 hits, plus graph neighbours when enabled).
