"""Shared paths, dataset loading and result writing for the evaluation scripts."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

EVAL_DIR = Path(__file__).resolve().parent
CORPUS_DIR = EVAL_DIR / "corpus"
DATA_DIR = EVAL_DIR / "data"
RESULTS_DIR = EVAL_DIR / "results"
CHUNKS_PATH = DATA_DIR / "chunks.jsonl"
GOLDEN_PATH = DATA_DIR / "golden.jsonl"

# Dedicated account that owns the evaluation corpus, so eval documents never
# mix with real users' documents (retrieval is filtered per user).
EVAL_USER_EMAIL = "eval@kortex.local"
EVAL_USER_NAME = "Kortex Evaluation"

# factual      a fact stated in one passage
# table        the answer is in a table (infobox / data table)
# paraphrase   worded differently from the document (tests semantic search)
# keyword      hinges on a rare name, code or number (tests lexical search)
# multi_chunk  needs two passages (two evidence quotes)
# unanswerable not in the corpus (skipped by the retrieval benchmark)
QUESTION_TYPES = ("factual", "table", "paraphrase", "keyword", "multi_chunk", "unanswerable")

# Qdrant collection holding the fixed-size chunking baseline (eval only).
FIXED_COLLECTION = "eval_fixed_chunks"




def quota_error_kind(error: object) -> Optional[str]:
    """
    Classify a Gemini error: "daily" when the per-day quota is exhausted (stop
    and resume tomorrow), "minute" for the per-minute limit (wait and retry),
    None for anything else.
    """
    text = str(error)
    if "RESOURCE_EXHAUSTED" not in text and "429" not in text:
        return None
    return "daily" if "PerDay" in text or "per day" in text else "minute"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_chunks() -> list[dict[str, Any]]:
    if not CHUNKS_PATH.exists():
        raise SystemExit(f"{CHUNKS_PATH} not found - run `python -m eval.export_chunks` first.")
    return read_jsonl(CHUNKS_PATH)


def doc_key_by_name(chunks: list[dict[str, Any]]) -> dict[str, str]:
    """Map original file name -> current S3 document key (keys contain a random uuid)."""
    return {c["doc_name"]: c["document_key"] for c in chunks}


def load_golden() -> list[dict[str, Any]]:
    """
    Load golden.jsonl. Each item carries `evidence` (verbatim quotes that
    answer it; relevance is judged by content, so it works for any chunking)
    and `doc_names`. `doc_keys` (current S3 keys, used for citation checks) is
    resolved through chunks.jsonl.
    """
    if not GOLDEN_PATH.exists():
        raise SystemExit(f"{GOLDEN_PATH} not found - see eval/README.md.")
    items = read_jsonl(GOLDEN_PATH)
    keys = doc_key_by_name(load_chunks())

    ids = set()
    for item in items:
        if item["id"] in ids:
            raise SystemExit(f"duplicate id {item['id']}")
        ids.add(item["id"])
        if item["type"] not in QUESTION_TYPES:
            raise SystemExit(f"{item['id']}: unknown type {item['type']!r}")
        item.setdefault("evidence", [])
        item.setdefault("doc_names", [])
        if item["type"] != "unanswerable" and not item["evidence"]:
            raise SystemExit(f"{item['id']}: answerable question without evidence")
        missing = [n for n in item["doc_names"] if n not in keys]
        if missing:
            raise SystemExit(f"{item['id']}: documents not in chunks.jsonl: {missing}")
        item["doc_keys"] = sorted(keys[n] for n in item["doc_names"])
    return items


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=EVAL_DIR, stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        return "unknown"


def save_results(name: str, payload: dict[str, Any]) -> Path:
    """Write results/<name>_<timestamp>.json and results/<name>_latest.json."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    payload = {"name": name, "created_at": stamp, "git_commit": git_commit(), **payload}
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    path = RESULTS_DIR / f"{name}_{stamp}.json"
    path.write_text(text, encoding="utf-8")
    (RESULTS_DIR / f"{name}_latest.json").write_text(text, encoding="utf-8")
    return path


def print_table(rows: list[dict[str, Any]], columns: list[str]) -> None:
    def fmt(v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.3f}"
        return "-" if v is None else str(v)

    widths = {c: max(len(c), *(len(fmt(r.get(c))) for r in rows)) for c in columns}
    print("  ".join(c.ljust(widths[c]) for c in columns))
    print("  ".join("-" * widths[c] for c in columns))
    for r in rows:
        print("  ".join(fmt(r.get(c)).ljust(widths[c]) for c in columns))
