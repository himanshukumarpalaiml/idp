from __future__ import annotations

import hashlib
import re
from collections import Counter
from functools import lru_cache
from typing import Protocol

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse
from app.core.config import settings
from app.models import DocumentChunk

TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:['’-][a-z0-9]+)*", re.IGNORECASE)


class EmbeddingModel(Protocol):
    def get_sentence_embedding_dimension(self) -> int: ...

    def encode(self, sentences: list[str], **kwargs) -> object: ...


@lru_cache(maxsize=1)
def embedding_model() -> EmbeddingModel:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "The embedding runtime is not installed. Install CPU PyTorch, then run "
            "`.venv/bin/pip install -r requirements-embeddings.txt`."
        ) from exc
    model = SentenceTransformer(settings.embedding_model)
    dimensions = model.get_sentence_embedding_dimension()
    if dimensions != settings.embedding_dimensions:
        raise ValueError(
            f"Embedding model has {dimensions} dimensions, but "
            f"EMBEDDING_DIMENSIONS is {settings.embedding_dimensions}."
        )
    return model


def qdrant_client() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=30)


def ensure_collection(client: QdrantClient, dimensions: int) -> None:
    collection = settings.qdrant_collection
    if not client.collection_exists(collection):
        try:
            client.create_collection(
                collection_name=collection,
                vectors_config={
                    "dense": models.VectorParams(size=dimensions, distance=models.Distance.COSINE),
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
                },
            )
        except UnexpectedResponse:
            if not client.collection_exists(collection):
                raise

    info = client.get_collection(collection)
    dense = info.config.params.vectors
    if not isinstance(dense, dict) or "dense" not in dense:
        raise ValueError(f"Qdrant collection {collection!r} exists without the required named dense vector.")
    if dense["dense"].size != dimensions:
        raise ValueError(
            f"Qdrant collection {collection!r} uses {dense['dense'].size}-dimensional vectors; "
            f"the configured embedding model produces {dimensions}."
        )
    sparse = info.config.params.sparse_vectors or {}
    if "sparse" not in sparse:
        raise ValueError(f"Qdrant collection {collection!r} exists without the required sparse vector.")

    for field_name, field_schema in (
        ("document_id", models.PayloadSchemaType.INTEGER),
        ("user_id", models.PayloadSchemaType.INTEGER),
        ("page_number", models.PayloadSchemaType.INTEGER),
        ("file_name", models.PayloadSchemaType.KEYWORD),
    ):
        client.create_payload_index(
            collection_name=collection,
            field_name=field_name,
            field_schema=field_schema,
            wait=True,
        )


def sparse_vector(text: str, average_length: int = 128) -> models.SparseVector:
    frequencies = Counter(token.casefold() for token in TOKEN_PATTERN.findall(text))
    document_length = sum(frequencies.values())
    average_length = max(average_length, 1)
    k1 = 1.2
    b = 0.75
    length_factor = k1 * (1 - b + b * document_length / average_length)
    weighted_terms: dict[int, float] = {}
    for token, count in sorted(frequencies.items()):
        digest = hashlib.blake2s(token.encode("utf-8"), digest_size=4).digest()
        index = int.from_bytes(digest, byteorder="big", signed=False)
        term_weight = count * (k1 + 1) / (count + length_factor)
        weighted_terms[index] = weighted_terms.get(index, 0.0) + term_weight
    indices = sorted(weighted_terms)
    values = [weighted_terms[index] for index in indices]
    return models.SparseVector(indices=indices, values=values)


def build_points(
    chunks: list[DocumentChunk],
    user_id: int,
    dense_vectors: list[list[float]],
) -> list[models.PointStruct]:
    if len(chunks) != len(dense_vectors):
        raise ValueError("The number of embeddings does not match the number of chunks.")
    points = []
    for chunk, dense in zip(chunks, dense_vectors, strict=True):
        if len(dense) != settings.embedding_dimensions:
            raise ValueError(
                f"Embedding for chunk {chunk.id} has {len(dense)} dimensions; "
                f"expected {settings.embedding_dimensions}."
            )
        points.append(
            models.PointStruct(
                id=chunk.id,
                vector={
                    "dense": dense,
                    "sparse": sparse_vector(chunk.content_text),
                },
                payload={
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "user_id": user_id,
                    "page_number": chunk.page_number,
                    "content_text": chunk.content_text,
                    "parent_text": chunk.parent_text,
                    "token_count": chunk.token_count,
                    "bounding_box": chunk.bounding_box,
                    "header_hierarchy": chunk.header_hierarchy,
                    "file_name": chunk.file_name,
                },
            )
        )
    return points


def index_chunks(chunks: list[DocumentChunk], user_id: int) -> int:
    if not chunks:
        raise ValueError("No chunks are available to index.")
    model = embedding_model()
    dimensions = model.get_sentence_embedding_dimension()
    if dimensions != settings.embedding_dimensions:
        raise ValueError(
            f"Embedding model has {dimensions} dimensions, but "
            f"EMBEDDING_DIMENSIONS is {settings.embedding_dimensions}."
        )

    client = qdrant_client()
    try:
        ensure_collection(client, dimensions)
        embeddings = model.encode(
            [chunk.content_text for chunk in chunks],
            batch_size=32,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        dense_vectors = embeddings.tolist()
        points = build_points(chunks, user_id, dense_vectors)
        client.upsert(collection_name=settings.qdrant_collection, points=points, wait=True)
        return len(points)
    finally:
        client.close()


def delete_document_vectors(document_id: int) -> None:
    client = qdrant_client()
    try:
        if client.collection_exists(settings.qdrant_collection):
            client.delete(
                collection_name=settings.qdrant_collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="document_id",
                                match=models.MatchValue(value=document_id),
                            )
                        ]
                    )
                ),
                wait=True,
            )
    finally:
        client.close()
