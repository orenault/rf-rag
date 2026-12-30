from rf_rag.embeddings import testcase_pipeline
from rf_rag.embeddings.dummy import DummyEmbedder
from rf_rag.index import documents


def test_testcase_embedding_pipeline_with_dummy_embedder():
    embedder = DummyEmbedder()
    pipeline = testcase_pipeline.TestCaseEmbeddingPipeline(embedder)

    docs = [
        documents.TestCaseDocument(
            name="TC-1",
            content="Test case content",
            source=None,
        )
    ]

    result = pipeline.embed(docs)

    assert len(result) == 1
    assert result[0].embedding == []
