"""
Build eval/results/REPORT.md (+ a retrieval ablation chart) from the latest
result file of every evaluation that has been run.

    docker compose exec api python -m eval.report
"""
from __future__ import annotations

import json
from typing import Any, Optional

from eval.common import RESULTS_DIR


def load(name: str) -> Optional[dict[str, Any]]:
    path = RESULTS_DIR / f"{name}_latest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def pct(v: Optional[float]) -> str:
    return "–" if v is None else f"{v * 100:.1f}%"


def num(v: Optional[float], digits: int = 3) -> str:
    return "–" if v is None else f"{v:.{digits}f}"


def ms(v: Optional[float]) -> str:
    if v is None:
        return "–"
    return f"{v / 1000:.2f} s" if v >= 1000 else f"{v:.0f} ms"


def table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def header(result: dict) -> str:
    return f"_Run {result['created_at']} · commit `{result['git_commit']}`_\n"


def retrieval_section(r: dict) -> str:
    main_rows = [x for x in r["summary"] if x["config"][:1].isdigit()]
    extra_rows = [x for x in r["summary"] if not x["config"][:1].isdigit()]

    def row(x: dict) -> list[str]:
        return [x["config"], pct(x["hit@1"]), pct(x["hit@5"]), pct(x["recall@5"]), num(x["mrr@10"]),
                num(x["ndcg@10"]), pct(x["context_recall"]), num(x["context_tokens"], 0),
                ms(x["latency_p50_ms"]), ms(x["latency_p95_ms"])]

    headers = ["Configuration", "Hit@1", "Hit@5", "Recall@5", "MRR@10", "nDCG@10",
               "Context recall", "Context tokens", "p50", "p95"]
    stats = r.get("index_stats", {})
    intro = (
        f"{main_rows[0]['questions'] if main_rows else '?'} answerable questions. A chunk counts as relevant "
        "when it contains the question's evidence quote, so different chunkings are compared fairly. "
        f"Ranking metrics use the top {r['rank_depth']}; context recall and context tokens measure what "
        f"the LLM receives (top {r['context_top_k']} chunks, plus graph neighbours in configuration 5)."
    )
    if stats:
        h, f = stats.get("hybrid_chunker", {}), stats.get("fixed_size", {})
        intro += (
            f"\n\nIndexes: hybrid chunker {h.get('chunks')} chunks (mean {num(h.get('mean_tokens'), 0)} tokens), "
            f"fixed-size {f.get('chunks')} chunks (mean {num(f.get('mean_tokens'), 0)} tokens)."
        )
    out = ["## Retrieval benchmark", header(r), intro + "\n", table(headers, [row(x) for x in main_rows])]

    deltas = []
    for prev, cur in zip(main_rows, main_rows[1:]):
        label = cur["config"].split(". ", 1)[-1]
        metric, metric_name = ("context_recall", "context recall") if "graph" in cur["config"] else ("mrr@10", "MRR@10")
        deltas.append(
            f"- **{label}**: Hit@5 {pct(prev['hit@5'])} → {pct(cur['hit@5'])} "
            f"({(cur['hit@5'] - prev['hit@5']) * 100:+.1f} pts), {metric_name} "
            f"{num(prev[metric]) if metric == 'mrr@10' else pct(prev[metric])} → "
            f"{num(cur[metric]) if metric == 'mrr@10' else pct(cur[metric])}"
        )
    if len(main_rows) >= 2:
        first, last = main_rows[0], main_rows[-1]
        deltas.append(
            f"- **Overall (1 → {len(main_rows)})**: Hit@5 {pct(first['hit@5'])} → {pct(last['hit@5'])}, "
            f"MRR@10 {num(first['mrr@10'])} → {num(last['mrr@10'])}, context recall "
            f"{pct(first['context_recall'])} → {pct(last['context_recall'])}"
        )
    if deltas:
        out += ["", "**What each stage adds**", "", *deltas]

    if extra_rows:
        out += ["", "Reference configurations:", "", table(headers, [row(x) for x in extra_rows])]

    last = main_rows[-1] if main_rows else None
    if last and last.get("by_type"):
        out += ["", f"**By question type** ({last['config']})", "",
                table(["Type", "Questions", "Hit@5", "MRR@10", "Context recall"],
                      [[t, str(v["questions"]), pct(v["hit@5"]), num(v["mrr@10"]), pct(v["context_recall"])]
                       for t, v in last["by_type"].items()])]
    if last and last.get("by_language"):
        out += ["", table(["Language", "Questions", "Hit@5", "MRR@10", "Context recall"],
                          [[t, str(v["questions"]), pct(v["hit@5"]), num(v["mrr@10"]), pct(v["context_recall"])]
                           for t, v in last["by_language"].items()])]
    if r.get("label_problems"):
        out += ["", f"_Warning: {len(r['label_problems'])} evidence quotes were not found in some index._"]
    if (RESULTS_DIR / "retrieval_ablation.png").exists():
        out += ["", "![Retrieval benchmark](retrieval_ablation.png)"]
    return "\n".join(out)


def ingestion_section(r: dict) -> str:
    s = r["summary"]
    rows = [
        ["Documents ingested", str(s["documents"])],
        ["Success rate", pct(s["success_rate"])],
        ["Pages / chunks", f"{s['total_pages']} / {s['total_chunks']}"],
        ["Mean chunks per document", num(s["mean_chunks_per_document"], 1)],
        ["Verification correction rate", pct(s["verification_correction_rate"])],
        ["Ingestion time p50 / p95", f"{num(s['seconds_p50'], 1)} s / {num(s['seconds_p95'], 1)} s"],
        ["Seconds per page (all / OCR / text)",
         f"{num(s['mean_seconds_per_page'], 1)} / {num(s['ocr_path']['mean_seconds_per_page'], 1)} / "
         f"{num(s['text_path']['mean_seconds_per_page'], 1)}"],
    ]
    return "\n".join(["## Ingestion", header(r), table(["KPI", "Value"], rows)])


def chart(r: dict) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    rows = [x for x in r["summary"] if x["config"][:1].isdigit()] or r["summary"]
    names = [x["config"].replace(". ", ".\n", 1).replace(" + ", "\n+ ") for x in rows]
    metrics = [("hit@1", "Hit@1"), ("mrr@10", "MRR@10"), ("context_recall", "Context recall")]
    colors = ["#2a78d6", "#1aa39a", "#e3a008"]
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)
    width = 0.8 / len(metrics)
    for i, ((key, label), color) in enumerate(zip(metrics, colors)):
        xs = [x + (i - 1) * width for x in range(len(names))]
        values = [x[key] or 0 for x in rows]
        bars = ax.bar(xs, values, width, label=label, color=color)
        ax.bar_label(bars, labels=[f"{v:.2f}" for v in values], fontsize=7, padding=2)
    ax.set_xticks(range(len(names)), names, fontsize=7)
    ax.set_ylim(0, 1.1)
    ax.set_ylabel("score")
    ax.set_title("Retrieval benchmark: traditional RAG to Kortex", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, ncols=3, loc="upper left")
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "retrieval_ablation.png")
    plt.close(fig)


def main() -> None:
    sections = []
    builders = [
        ("retrieval", retrieval_section),
        ("ingestion", ingestion_section),
    ]
    retrieval = load("retrieval")
    if retrieval:
        chart(retrieval)
    for name, build in builders:
        result = load(name)
        if result:
            sections.append(build(result))
    if not sections:
        raise SystemExit(f"No results in {RESULTS_DIR}; run an evaluation first.")

    report = "# Kortex evaluation report\n\n" + "\n\n".join(sections) + "\n"
    path = RESULTS_DIR / "REPORT.md"
    path.write_text(report, encoding="utf-8")
    print(report)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
