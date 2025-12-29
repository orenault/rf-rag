from rf_rag.embeddings.dummy import DummyEmbedder
from rf_rag.embeddings.pipeline import KeywordEmbeddingPipeline
from rf_rag.index.documents import KeywordDocument


def test_keyword_embedding_pipeline_with_dummy_embedder():
    embedder = DummyEmbedder()
    pipeline = KeywordEmbeddingPipeline(embedder)

    docs = [
        KeywordDocument(
            id="kw-1",
            content="My Keyword",
            metadata={"type": "keyword"},
        )
    ]

    result = pipeline.embed(docs)

    assert len(result) == 1
    assert result[0].embedding == []
