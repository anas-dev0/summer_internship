# Kortex evaluation report

## Retrieval benchmark
_Run 20261111T155635Z · commit `unknown`_

105 answerable questions. A chunk counts as relevant when it contains the question's evidence quote, so different chunkings are compared fairly. Ranking metrics use the top 10; context recall and context tokens measure what the LLM receives (top 5 chunks, plus graph neighbours in configuration 5).

Indexes: hybrid chunker 280 chunks (mean 269 tokens), fixed-size 187 chunks (mean 474 tokens).

| Configuration | Hit@1 | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Context recall | Context tokens | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| 1. Fixed-size chunks + dense | 62.9% | 93.3% | 93.3% | 0.772 | 0.826 | 94.3% | 2423 | 31 ms | 58 ms |
| 2. Hybrid chunker + dense | 77.1% | 96.2% | 95.7% | 0.857 | 0.879 | 98.6% | 1608 | 32 ms | 53 ms |
| 3. + BM25 (hybrid search) | 84.8% | 95.2% | 94.3% | 0.896 | 0.911 | 95.2% | 1665 | 32 ms | 59 ms |
| 4. + cross-encoder reranker | 85.7% | 97.1% | 95.7% | 0.910 | 0.922 | 95.7% | 1673 | 1.50 s | 1.62 s |
| 5. + graph context expansion | 85.7% | 97.1% | 95.7% | 0.910 | 0.922 | 99.0% | 3640 | 1.51 s | 1.62 s |

**What each stage adds**

- **Hybrid chunker + dense**: Hit@5 93.3% → 96.2% (+2.9 pts), MRR@10 0.772 → 0.857
- **+ BM25 (hybrid search)**: Hit@5 96.2% → 95.2% (-1.0 pts), MRR@10 0.857 → 0.896
- **+ cross-encoder reranker**: Hit@5 95.2% → 97.1% (+1.9 pts), MRR@10 0.896 → 0.910
- **+ graph context expansion**: Hit@5 97.1% → 97.1% (+0.0 pts), context recall 95.7% → 99.0%
- **Overall (1 → 5)**: Hit@5 93.3% → 97.1%, MRR@10 0.772 → 0.910, context recall 94.3% → 99.0%

Reference configurations:

| Configuration | Hit@1 | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Context recall | Context tokens | p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|
| BM25 only (hybrid chunker) | 74.3% | 89.5% | 88.1% | 0.808 | 0.833 | 89.0% | 1670 | 3 ms | 4 ms |
| Fixed-size + hybrid + reranker | 84.8% | 98.1% | 97.6% | 0.901 | 0.921 | 97.6% | 2437 | 1.69 s | 1.74 s |

**By question type** (5. + graph context expansion)

| Type | Questions | Hit@5 | MRR@10 | Context recall |
|---|---|---|---|---|
| factual | 37 | 100.0% | 0.941 | 100.0% |
| keyword | 20 | 100.0% | 1.000 | 100.0% |
| multi_chunk | 8 | 100.0% | 0.938 | 87.5% |
| paraphrase | 20 | 90.0% | 0.788 | 100.0% |
| table | 20 | 95.0% | 0.875 | 100.0% |

| Language | Questions | Hit@5 | MRR@10 | Context recall |
|---|---|---|---|---|
| en | 74 | 97.3% | 0.894 | 98.6% |
| fr | 31 | 96.8% | 0.949 | 100.0% |

![Retrieval benchmark](retrieval_ablation.png)

## Ingestion
_Run 20261111T152806Z · commit `unknown`_

| KPI | Value |
|---|---|
| Documents ingested | 16 |
| Success rate | 100.0% |
| Pages / chunks | 0 / 280 |
| Mean chunks per document | 17.5 |
| Verification correction rate | – |
| Ingestion time p50 / p95 | 11.4 s / 22.2 s |
| Seconds per page (all / OCR / text) | – / – / – |
