from app.services.retrieval_workflow.context_builder import (
    RetrievedChunk,
    build_query_filter,
    collect_context_chunks,
    format_context,
)


def chunk(doc: str, idx: int, score: float = 1.0) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{doc}::chunk::{idx}", document_key=doc, index=idx, text=f"{doc}-{idx}", score=score
    )


def fake_graph(n_chunks: int):
    """Neighbour lookup for a document with chunks 0..n_chunks-1."""
    def fetch(chunk_id: str) -> dict:
        doc, _, idx = chunk_id.rpartition("::chunk::")
        idx = int(idx)
        out = {}
        if idx > 0:
            out["prev"] = {"chunk_id": f"{doc}::chunk::{idx - 1}", "text": f"{doc}-{idx - 1}", "index": idx - 1}
        if idx < n_chunks - 1:
            out["next"] = {"chunk_id": f"{doc}::chunk::{idx + 1}", "text": f"{doc}-{idx + 1}", "index": idx + 1}
        return out
    return fetch


def test_filter_always_scopes_to_user():
    f = build_query_filter("user-1")
    assert [(c.key, c.match.value) for c in f.must] == [("user_id", "user-1")]

    f = build_query_filter("user-1", "doc.pdf")
    assert [(c.key, c.match.value) for c in f.must] == [("user_id", "user-1"), ("document_key", "doc.pdf")]

    assert build_query_filter(None) is None


def test_collect_without_graph_keeps_only_hits():
    by_doc = collect_context_chunks([chunk("d", 3), chunk("d", 7)])
    assert by_doc == {"d": {3: "d-3", 7: "d-7"}}


def test_collect_with_graph_adds_neighbours_and_dedupes():
    by_doc = collect_context_chunks([chunk("d", 3), chunk("d", 4)], fake_graph(10))
    # 3 -> {2,3,4}, 4 -> {3,4,5}: overlapping windows collapse
    assert sorted(by_doc["d"]) == [2, 3, 4, 5]


def test_collect_handles_document_edges_and_missing_text():
    def fetch(chunk_id):
        return {"next": {"chunk_id": "x", "text": None, "index": 1}}

    by_doc = collect_context_chunks([chunk("d", 0)], fetch)
    # A neighbour without text (e.g. old graph data stored under another
    # property) must not be added as an empty passage.
    assert by_doc == {"d": {0: "d-0"}}

    by_doc = collect_context_chunks([chunk("d", 0)], fake_graph(1))
    assert by_doc == {"d": {0: "d-0"}}


def test_format_context_joins_runs_and_marks_gaps():
    text = format_context({"doc.pdf": {5: "five", 1: "one", 2: "two"}, "b.txt": {0: "zero"}})
    assert text == (
        "### Source: doc.pdf\none\ntwo\n\n[...]\n\nfive"
        "\n\n---\n\n"
        "### Source: b.txt\nzero"
    )
