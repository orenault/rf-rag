from rf_rag.embeddings.dummy import DummyEmbedder
from rf_rag.embeddings.testcase_pipeline import TestCaseEmbeddingPipeline
from rf_rag.index.documents import TestCaseDocument


def test_testcase_embedding_pipeline_with_dummy_embedder():
    embedder = DummyEmbedder()
    pipeline = TestCaseEmbeddingPipeline(embedder)

    docs = [
        TestCaseDocument(
            name="TC-1",
            content="Test case content",
            source=None,
        )
    ]

    result = pipeline.embed(docs)

    assert len(result) == 1
    assert result[0].embedding == []
