from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance , SparseVectorParams, PayloadSchemaType
from falkordb import FalkorDB
from fastembed import SparseTextEmbedding
from app.core.config import settings

EMBEDDING_DIM = 1024
QDRANT_COLLECTION = "documents"

embedding_model = SentenceTransformer(
    "BAAI/bge-m3", token=settings.HUGGING_FACE_TOKEN, local_files_only=True
)
sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")

qdrant_client = QdrantClient(url=getattr(settings, "QDRANT_URL", "http://qdrant:6333"))

if not qdrant_client.collection_exists(QDRANT_COLLECTION):
    qdrant_client.create_collection(
        collection_name=QDRANT_COLLECTION,
        vectors_config={
            "dense": VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        },
        sparse_vectors_config={
            "sparse": SparseVectorParams(),
        },
    )

# Keyword indexes so per-user / per-document filtering stays fast as the
# collection grows (creating an index that already exists is a no-op).
for _field in ("user_id", "document_key"):
    qdrant_client.create_payload_index(
        collection_name=QDRANT_COLLECTION,
        field_name=_field,
        field_schema=PayloadSchemaType.KEYWORD,
    )

falkor_db = FalkorDB(
    host=getattr(settings, "FALKORDB_HOST", "falkordb"),
    port=getattr(settings, "FALKORDB_PORT", 6379),
)
falkor_graph = falkor_db.select_graph("rag_chunks")
