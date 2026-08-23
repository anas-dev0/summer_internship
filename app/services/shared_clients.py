from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from falkordb import FalkorDB
from app.core.config import settings

EMBEDDING_DIM = 1024
QDRANT_COLLECTION = "documents"

embedding_model = SentenceTransformer(
    "BAAI/bge-m3", token=settings.HUGGING_FACE_TOKEN, local_files_only=True
)

qdrant_client = QdrantClient(url=getattr(settings, "QDRANT_URL", "http://qdrant:6333"))

if not qdrant_client.collection_exists(QDRANT_COLLECTION):
    qdrant_client.create_collection(
        collection_name=QDRANT_COLLECTION,
        vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
    )

falkor_db = FalkorDB(
    host=getattr(settings, "FALKORDB_HOST", "falkordb"),
    port=getattr(settings, "FALKORDB_PORT", 6379),
)
falkor_graph = falkor_db.select_graph("rag_chunks")