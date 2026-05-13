from langchain_core.documents import Document

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.judge_agent import JudgeAgent


def test_judge_agent_filters_irrelevant_chunks():
    judge = JudgeAgent(min_relevant_chunks=1)
    docs = [
        Document(
            page_content="This section covers digital trade and cross-border data flows.",
            metadata={"chunk_id": "good", "section_title": "Digital Trade"},
        ),
        Document(
            page_content="This annex lists agricultural tariffs and crop quotas.",
            metadata={"chunk_id": "bad", "section_title": "Agriculture"},
        ),
    ]

    judgment = judge.judge("What are the digital trade rules for data flows?", docs)

    assert judgment.is_sufficient is True
    assert [doc.metadata["chunk_id"] for doc in judgment.relevant_docs] == ["good"]
    assert [doc.metadata["chunk_id"] for doc in judgment.rejected_docs] == ["bad"]


def test_judge_agent_requests_retry_when_no_relevant_chunks():
    judge = JudgeAgent(min_relevant_chunks=1)
    docs = [
        Document(
            page_content="Macroeconomic forecasts for commodity exports.",
            metadata={"chunk_id": "none", "section_title": "Forecasts"},
        )
    ]

    judgment = judge.judge("What are the digital trade rules for data flows?", docs)

    assert judgment.is_sufficient is False
    assert judgment.relevant_docs == []
    assert len(judgment.rejected_docs) == 1


def test_judge_agent_uses_llm_when_available():
    class StubResponse:
        def __init__(self, content):
            self.msg = type("Msg", (), {"content": content})()

    class StubAgent:
        def step(self, prompt):
            if "section_title=Agriculture" in prompt:
                return StubResponse('{"relevant": false, "score": 0.10, "reason": "off topic"}')
            return StubResponse('{"relevant": true, "score": 0.91, "reason": "directly addresses the question"}')

    judge = JudgeAgent(min_relevant_chunks=1, llm_agent=StubAgent())
    docs = [
        Document(
            page_content="This section covers digital trade and cross-border data flows.",
            metadata={"chunk_id": "good", "section_title": "Digital Trade"},
        ),
        Document(
            page_content="This annex lists agricultural tariffs and crop quotas.",
            metadata={"chunk_id": "bad", "section_title": "Agriculture"},
        ),
    ]

    judgment = judge.judge("What are the digital trade rules for data flows?", docs)

    assert judgment.is_sufficient is True
    assert [doc.metadata["chunk_id"] for doc in judgment.relevant_docs] == ["good"]
    assert judgment.relevant_docs[0].metadata["judge_method"] == "llm"


def test_alpha_schedule_and_round_queries_expand_progressively():
    pipeline = object.__new__(EnhancedRAGPipeline)
    class StubExpander:
        def expand_query(self, query: str, method: str = "combined", max_expansions: int = 5):
            if method == "decomposition":
                return [query, "digital trade", "data flows"]
            return [query, f"{query} privacy", f"{query} cross-border data"]
    pipeline._query_expander = StubExpander()

    schedule = EnhancedRAGPipeline._build_alpha_schedule(0.5, 4)
    round_1 = pipeline._build_round_queries("digital trade rules", 1)
    round_2 = pipeline._build_round_queries("digital trade rules", 2)
    round_3 = pipeline._build_round_queries("digital trade rules", 3)

    assert schedule == [0.5, 0.25, 0.75, 0.2]
    assert round_1 == ["digital trade rules"]
    assert len(round_2) > 1
    assert "digital trade" in round_3
