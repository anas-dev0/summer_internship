from typing import Literal, Dict, List, Any
from typing_extensions import TypedDict, NotRequired
from app.services.s3_client import s3_client
import os
import tempfile
import asyncio
from pypdf import PdfReader
from markitdown import MarkItDown
from app.core.config import settings
from app.services.ingestion_workflow.paddle import paddle_ocr
from app.services.ingestion_workflow.verifcation import verify_markdown
from app.services.ingestion_workflow.cleaner import clean_paddle_html, markdown_to_html
from docling.document_converter import DocumentConverter
from docling.chunking import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from transformers import AutoTokenizer
from langgraph.graph import StateGraph, END
from langchain_core.runnables import RunnableConfig
from app.services.observability import span
from qdrant_client.models import PointStruct, SparseVector
import uuid
from app.db.session import AsyncSessionLocal
from app.models.documents import Document
import logging
from app.services.ingestion_workflow.table_serilizer import DedupedTableSerializerProvider
logger = logging.getLogger(__name__)
from app.services.shared_clients import (
    embedding_model,
    qdrant_client,
    falkor_graph,
    QDRANT_COLLECTION,
    sparse_model
)

QDRANT_ID_NAMESPACE = uuid.UUID("c1a5c1a5-0000-4000-8000-000000000001")  

def chunk_id_to_qdrant_id(chunk_id: str) -> str:
    return str(uuid.uuid5(QDRANT_ID_NAMESPACE, chunk_id))

# ═══════════════════════════════════════════════════════════════
# STATE
# ═══════════════════════════════════════════════════════════════

class IngestionState(TypedDict):
    document: str
    document_id: str
    user_id: str
    parsed_by: NotRequired[Literal["ocr", "non_ocr"]]
    page_count: NotRequired[int]
    verification_corrected: NotRequired[bool]
    markdown: NotRequired[str]
    local_path: NotRequired[str]
    chunks: NotRequired[List[Dict[str, Any]]]
    qdrant_status: NotRequired[str]
    falkordb_status: NotRequired[str]


# ═══════════════════════════════════════════════════════════════
# NODES
# ═══════════════════════════════════════════════════════════════

def DownloadNode(state: IngestionState) -> Dict:
    key = state["document"]
    file_name = os.path.basename(key)
    tmp_dir = tempfile.gettempdir()
    local_path = os.path.join(tmp_dir, file_name)
    if not os.path.exists(local_path):
        s3_client.download_file(settings.BUCKET_NAME, key, local_path)
    return {"local_path": local_path}


def classify_node(state: IngestionState) -> dict:
    file_path = state["local_path"]
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Temp file missing at: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()

    image_extensions = {".png", ".jpg", ".jpeg"}
    if ext in image_extensions:
        return {"parsed_by": "ocr", "page_count": 1}

    text_extensions = {".txt", ".docx"}
    if ext in text_extensions:
        return {"parsed_by": "non_ocr"}

    if ext == ".pdf":
        try:
            reader = PdfReader(file_path)
            extracted_text = ""
            char_threshold = 50
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    extracted_text += text.strip()
            return {
                "parsed_by": "non_ocr" if len(extracted_text) >= char_threshold else "ocr",
                "page_count": len(reader.pages),
            }
        except Exception:
            return {"parsed_by": "ocr"}

    return {"parsed_by": "ocr"}


def NonOcrNode(state: IngestionState) -> Dict:
    md = MarkItDown()
    doc = state["local_path"]
    markdown = md.convert(doc)
    return {"markdown": markdown.text_content}


async def OcrNode(state: IngestionState, config: RunnableConfig) -> Dict:
    doc = state["local_path"]
    trace_id = config.get("configurable", {}).get("trace_id")
    # PaddleOCR is a plain HTTP API (no LangChain callback), so trace it explicitly.
    with span("paddle_ocr", trace_id=trace_id, as_type="tool",
              input={"file": os.path.basename(doc)}) as obs:
        markdown = await paddle_ocr(doc)
        if obs is not None:
            obs.update(output={"markdown_chars": len(markdown)})
    return {"markdown": markdown}


async def VerificationNode(state: IngestionState, config: RunnableConfig) -> Dict:
    if not settings.VERIFY_EXTRACTION:
        return {"verification_corrected": None}
    file = state["local_path"]
    markdown = state["markdown"]
    result = await asyncio.to_thread(verify_markdown, file, markdown, config)
    if not result.is_correct and result.correct_markdown:
        return {"markdown": result.correct_markdown, "verification_corrected": True}
    return {"verification_corrected": False}


async def ChunkNode(state: IngestionState) -> Dict:
    markdown = state["markdown"]
    doc_id = state["document_id"]
    html = clean_paddle_html(markdown_to_html(markdown))
    key = state["document"]
    file_name = os.path.basename(key)
    tmp_dir = tempfile.gettempdir()
    name = os.path.splitext(file_name)[0].lower()
    file_path = os.path.join(tmp_dir, name + ".html")

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html)

    async with AsyncSessionLocal() as db:
        try:
            doc = await db.get(Document, doc_id)
            if doc is None:
                logger.error("failed to get the document with doc id %s", doc_id)
            else:
                doc.markdown = markdown
                await db.commit()
        except Exception:
            logger.exception("failed to save markdown for document %s", doc_id)
    converter = DocumentConverter()
    result = converter.convert(file_path)
    doc = result.document
    
    tokenizer = HuggingFaceTokenizer(
        tokenizer=AutoTokenizer.from_pretrained("BAAI/bge-m3", local_files_only=True ),
        max_tokens=512,
    )
    chunker = HybridChunker(
        tokenizer=tokenizer,
        merge_peers=True,
        repeat_table_header=True,
        serializer_provider=DedupedTableSerializerProvider()
    )

    chunks = []
    for idx, chunk in enumerate(chunker.chunk(dl_doc=doc)):
        chunk_id = f"{key}::chunk::{idx}"
        chunks.append({
            "chunk_id": chunk_id,
            "index": idx,
            "text": chunk.text,
            "embedding_input": chunker.contextualize(chunk),
            "meta": {
                "headings": chunk.meta.headings,
                "source_file": state["document"],
            }
        })
    os.remove(file_path)
    os.remove(state["local_path"])
    return {"chunks": chunks}


def SaveToQdrantNode(state: IngestionState) -> Dict:
    chunks = state.get("chunks", [])
    if not chunks:
        return {"qdrant_status": "no_chunks"}

    texts = [c["embedding_input"] for c in chunks]
    dense_vecs = embedding_model.encode(texts, normalize_embeddings=True)
    sparse_vecs = list(sparse_model.embed(texts))

    points = []
    for chunk, dvec, svec in zip(chunks, dense_vecs, sparse_vecs):
        points.append(PointStruct(
            id=chunk_id_to_qdrant_id(chunk["chunk_id"]),  # UUID derived from chunk_id
            vector={
                "dense": dvec.tolist(),
                "sparse": SparseVector(
                    indices=svec.indices.tolist(),
                    values=svec.values.tolist(),
                ),
            },
            payload={
                "chunk_id": chunk["chunk_id"],   # <-- original string preserved here
                "contextualzed_text" : chunk["embedding_input"],
                "raw_text": chunk["text"],
                "meta": chunk["meta"],
                "document_key": state["document"],
                "user_id": str(state["user_id"]),
                "chunk_index": chunk["index"],
            }
        ))

    qdrant_client.upsert(collection_name=QDRANT_COLLECTION, points=points)
    return {"qdrant_status": f"saved_{len(points)}"}


def SaveToFalkorDBNode(state: IngestionState) -> Dict:
    """Store document topology: Document → Chunk(s) with NEXT/PREV edges."""
    chunks = state.get("chunks", [])
    doc_key = state["document"]

    if not chunks:
        return {"falkordb_status": "no_chunks"}

    # Document node (idempotent)
    falkor_graph.query(
        "MERGE (d:Document {key: $key}) SET d.user_id = $user_id RETURN d",
        {"key": doc_key, "user_id": str(state["user_id"])},
    )

    # Chunk nodes + CONTAINS edges in one batched query (instead of one round
    # trip per chunk). The text is stored as `text` because the retriever
    # reads p.text / n.text when expanding hits with their neighbours.
    rows = [
        {"cid": chunk["chunk_id"], "idx": i, "text": chunk["text"]}
        for i, chunk in enumerate(chunks)
    ]
    falkor_graph.query("""
        MATCH (d:Document {key: $doc_key})
        UNWIND $rows AS row
        MERGE (c:Chunk {id: row.cid})
        SET c.index = row.idx, c.text = row.text
        MERGE (d)-[:CONTAINS]->(c)
    """, {"doc_key": doc_key, "rows": rows})

    # Sequential NEXT/PREV edges between consecutive chunks
    pairs = [
        {"prev": chunks[i - 1]["chunk_id"], "curr": chunks[i]["chunk_id"]}
        for i in range(1, len(chunks))
    ]
    if pairs:
        falkor_graph.query("""
            UNWIND $pairs AS pair
            MATCH (prev:Chunk {id: pair.prev}), (curr:Chunk {id: pair.curr})
            MERGE (prev)-[:NEXT]->(curr)
            MERGE (curr)-[:PREV]->(prev)
        """, {"pairs": pairs})

    return {"falkordb_status": f"saved_{len(chunks)}"}


# ═══════════════════════════════════════════════════════════════
# ROUTER
# ═══════════════════════════════════════════════════════════════

def parsing_router(state: IngestionState) -> Literal["OcrNode", "NonOcrNode"]:
    return "OcrNode" if state["parsed_by"] == "ocr" else "NonOcrNode"


# ═══════════════════════════════════════════════════════════════
# GRAPH ASSEMBLY
# ═══════════════════════════════════════════════════════════════

workflow = StateGraph(IngestionState)

workflow.add_node("DownloadNode", DownloadNode)
workflow.add_node("classify_node", classify_node)
workflow.add_node("OcrNode", OcrNode)
workflow.add_node("NonOcrNode", NonOcrNode)
workflow.add_node("VerificationNode", VerificationNode)
workflow.add_node("ChunkNode", ChunkNode)
workflow.add_node("SaveToQdrantNode", SaveToQdrantNode)
workflow.add_node("SaveToFalkorDBNode", SaveToFalkorDBNode)

workflow.set_entry_point("DownloadNode")
workflow.add_edge("DownloadNode", "classify_node")

workflow.add_conditional_edges(
    "classify_node",
    parsing_router,
    {"OcrNode": "OcrNode", "NonOcrNode": "NonOcrNode"},
)

workflow.add_edge("OcrNode", "VerificationNode")
workflow.add_edge("NonOcrNode", "VerificationNode")
workflow.add_edge("VerificationNode", "ChunkNode")
workflow.add_edge("ChunkNode", "SaveToQdrantNode")
workflow.add_edge("SaveToQdrantNode", "SaveToFalkorDBNode")
workflow.add_edge("SaveToFalkorDBNode", END)

ingestion_graph = workflow.compile()