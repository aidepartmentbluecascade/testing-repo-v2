"""
NeuralHire — RAG Service
Extracts text from CVs, chunks it, embeds it, and stores in Qdrant.
"""
from __future__ import annotations

from io import BytesIO
from typing import List
from uuid import uuid4

from docx import Document
from openai import OpenAI
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams, Filter, FieldCondition, MatchValue
from sentence_transformers import SentenceTransformer

from ..config import settings

_qdrant_client: QdrantClient | None = None
_embedding_model: SentenceTransformer | None = None
_openai_client: OpenAI | None = None


def _get_qdrant_client() -> QdrantClient:
    global _qdrant_client
    if _qdrant_client is None:
        # Older qdrant-client builds reject check_compatibility=...
        _qdrant_client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key or None,
            timeout=30,
        )
    return _qdrant_client


def _get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer(settings.embedding_model_name)
    return _embedding_model


def _get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for text-embedding models.")
        _openai_client = OpenAI(api_key=settings.openai_api_key)
    return _openai_client


def _is_openai_embedding_model() -> bool:
    model_name = (settings.embedding_model_name or "").strip().lower()
    return model_name.startswith("text-embedding-")


def _distance_from_string(distance_value: str) -> Distance:
    value = (distance_value or "Cosine").strip().lower()
    if value == "dot":
        return Distance.DOT
    if value == "euclid":
        return Distance.EUCLID
    return Distance.COSINE


def extract_cv_text(file_bytes: bytes, filename: str) -> str:
    lower_name = (filename or "").lower()
    if lower_name.endswith(".pdf"):
        reader = PdfReader(BytesIO(file_bytes))
        parts: List[str] = []
        for page in reader.pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts).strip()

    if lower_name.endswith(".docx"):
        doc = Document(BytesIO(file_bytes))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()

    # Minimal fallback for plain text-like files
    try:
        return file_bytes.decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 120) -> List[str]:
    clean = " ".join(text.split())
    if not clean:
        return []

    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        chunks.append(clean[start:end])
        if end == len(clean):
            break
        start = max(0, end - overlap)
    return chunks


def ensure_collection(vector_size: int) -> None:
    client = _get_qdrant_client()
    collection = settings.qdrant_collection
    if client.collection_exists(collection_name=collection):
        info = client.get_collection(collection_name=collection)
        vectors_cfg = info.config.params.vectors
        existing_size = None
        if isinstance(vectors_cfg, dict):
            # Can be {"size": 1536, "distance": "..."} or named vectors map.
            if "size" in vectors_cfg:
                existing_size = vectors_cfg.get("size")
            elif vectors_cfg:
                first_value = next(iter(vectors_cfg.values()))
                if isinstance(first_value, dict):
                    existing_size = first_value.get("size")
                else:
                    existing_size = getattr(first_value, "size", None)
        else:
            existing_size = getattr(vectors_cfg, "size", None)

        if existing_size is None:
            raise ValueError(
                f"Unable to determine vector size for Qdrant collection '{collection}'."
            )

        if existing_size != vector_size:
            raise ValueError(
                f"Qdrant collection '{collection}' expects vector size {existing_size}, "
                f"but current embedding produced {vector_size}. "
                "Use a matching embedding model or collection."
            )
        _ensure_payload_indexes(client, collection)
        return

    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(
            size=vector_size,
            distance=_distance_from_string(settings.qdrant_distance),
        )
    )
    _ensure_payload_indexes(client, collection)


def _ensure_payload_indexes(client: QdrantClient, collection: str) -> None:
    """
    Create payload indexes used by filter queries.
    Safe to call repeatedly.
    """
    try:
        client.create_payload_index(
            collection_name=collection,
            field_name="interviewee_id",
            field_schema="keyword",
        )
    except Exception:
        # Ignore if already exists or unsupported by server version.
        pass


def _embed_chunks(chunks: List[str]) -> List[List[float]]:
    if _is_openai_embedding_model():
        client = _get_openai_client()
        response = client.embeddings.create(
            model=settings.embedding_model_name,
            input=chunks,
        )
        return [item.embedding for item in response.data]

    model = _get_embedding_model()
    return model.encode(chunks, show_progress_bar=False).tolist()


def index_cv_chunks(
    *,
    company_id: str,
    interviewee_id: str,
    applicant_name: str,
    applicant_email: str,
    applicant_number: str | None,
    cv_filename: str,
    chunks: List[str],
) -> int:
    if not settings.qdrant_url or not settings.qdrant_collection:
        raise ValueError("Qdrant is not configured. Set QDRANT_URL and QDRANT_COLLECTION.")
    if not chunks:
        return 0

    vectors = _embed_chunks(chunks)
    vector_size = len(vectors[0]) if vectors else settings.qdrant_vector_size
    ensure_collection(vector_size=vector_size)

    points: List[PointStruct] = []
    for idx, (chunk, vector) in enumerate(zip(chunks, vectors)):
        points.append(
            PointStruct(
                id=str(uuid4()),
                vector=vector,
                payload={
                    "company_id": company_id,
                    "interviewee_id": interviewee_id,
                    "applicant_name": applicant_name,
                    "applicant_email": applicant_email,
                    "applicant_number": applicant_number,
                    "cv_filename": cv_filename,
                    "chunk_index": idx,
                    "text": chunk,
                },
            )
        )

    client = _get_qdrant_client()
    client.upsert(collection_name=settings.qdrant_collection, points=points)
    return len(points)


def get_cv_context_for_interviewee(interviewee_id: str, limit: int = 8) -> list[str]:
    """
    Fetch stored CV chunks for a specific interviewee from Qdrant.
    Returns chunk texts (latest inserted order from scroll API).
    """
    if not settings.qdrant_url or not settings.qdrant_collection:
        return []

    try:
        client = _get_qdrant_client()
        result, _ = client.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="interviewee_id",
                        match=MatchValue(value=interviewee_id),
                    )
                ]
            ),
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
    except Exception as e:
        # Client init / payload index issues must not block interview start.
        print(f"[WARN] Qdrant context lookup failed: {e}")
        return []
    texts: list[str] = []
    for point in result:
        payload = point.payload or {}
        text = payload.get("text")
        if isinstance(text, str) and text.strip():
            texts.append(text.strip())
    return texts
