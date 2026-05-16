"""
Judge agent for validating chunk relevance before generation.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from langchain_core.documents import Document


_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "with",
}


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if len(token) > 2 and token not in _STOPWORDS
    }


@dataclass
class Judgment:
    relevant_docs: list[Document]
    rejected_docs: list[Document]
    is_sufficient: bool
    best_score: float


class JudgeAgent:
    """LLM-first chunk judge used to close the retrieval loop."""

    def __init__(
        self,
        min_relevant_chunks: int = 1,
        min_token_overlap: int = 2,
        min_judge_score: float = 0.18,
        llm_enabled: bool = True,
        llm_agent=None,
    ) -> None:
        self.min_relevant_chunks = min_relevant_chunks
        self.min_token_overlap = min_token_overlap
        self.min_judge_score = min_judge_score
        self.llm_enabled = llm_enabled
        self._llm_agent = llm_agent

    def judge(self, query: str, docs: list[Document], semantic_explanation: str | None = None) -> Judgment:
        if self.llm_enabled:
            llm_judgment = self._judge_with_llm(query, docs, semantic_explanation=semantic_explanation)
            if llm_judgment is not None:
                return llm_judgment
        return self._judge_with_rules(query, docs, semantic_explanation=semantic_explanation)

    def _judge_with_rules(
        self,
        query: str,
        docs: list[Document],
        semantic_explanation: str | None = None,
    ) -> Judgment:
        query_tokens = _tokenize(query)
        explanation_tokens = _tokenize(semantic_explanation or "")
        relevant_docs: list[Document] = []
        rejected_docs: list[Document] = []
        best_score = 0.0

        for doc in docs:
            score, overlap_count = self._score_doc(
                query,
                query_tokens,
                explanation_tokens,
                doc,
                semantic_explanation=semantic_explanation,
            )
            best_score = max(best_score, score)
            meta = dict(doc.metadata or {})
            meta["judge_score"] = float(score)
            meta["judge_overlap_count"] = overlap_count
            meta["judge_method"] = "rules"
            judged_doc = Document(page_content=doc.page_content, metadata=meta)
            if score >= self.min_judge_score and overlap_count >= self.min_token_overlap:
                relevant_docs.append(judged_doc)
            else:
                rejected_docs.append(judged_doc)

        return Judgment(
            relevant_docs=relevant_docs,
            rejected_docs=rejected_docs,
            is_sufficient=len(relevant_docs) >= self.min_relevant_chunks,
            best_score=best_score,
        )

    def _judge_with_llm(
        self,
        query: str,
        docs: list[Document],
        semantic_explanation: str | None = None,
    ) -> Judgment | None:
        try:
            agent = self._get_llm_agent()
        except Exception:
            return None
        if agent is None:
            return None

        relevant_docs: list[Document] = []
        rejected_docs: list[Document] = []
        best_score = 0.0

        for doc in docs:
            try:
                result = self._judge_doc_with_llm(agent, query, doc, semantic_explanation=semantic_explanation)
            except Exception:
                return None
            score = float(result.get("score", 0.0))
            best_score = max(best_score, score)
            meta = dict(doc.metadata or {})
            meta["judge_score"] = score
            meta["judge_reason"] = result.get("reason", "")
            meta["judge_method"] = "llm"
            judged_doc = Document(page_content=doc.page_content, metadata=meta)
            if result.get("relevant") and score >= self.min_judge_score:
                relevant_docs.append(judged_doc)
            else:
                rejected_docs.append(judged_doc)

        return Judgment(
            relevant_docs=relevant_docs,
            rejected_docs=rejected_docs,
            is_sufficient=len(relevant_docs) >= self.min_relevant_chunks,
            best_score=best_score,
        )

    def _score_doc(
        self,
        query: str,
        query_tokens: set[str],
        explanation_tokens: set[str],
        doc: Document,
        semantic_explanation: str | None = None,
    ) -> tuple[float, int]:
        meta = dict(doc.metadata or {})
        haystack = "\n".join(
            [
                str(meta.get("document_title", "")),
                str(meta.get("section_title", "")),
                doc.page_content[:1200],
            ]
        )
        doc_tokens = _tokenize(haystack)
        overlap = query_tokens & doc_tokens
        explanation_overlap = explanation_tokens & doc_tokens
        overlap_score = len(overlap) / max(len(query_tokens), 1)
        explanation_score = len(explanation_overlap) / max(len(explanation_tokens), 1) if explanation_tokens else 0.0
        retrieval_score = float(
            meta.get("rerank_score")
            or meta.get("relevance_score")
            or meta.get("score")
            or 0.0
        )
        phrase_bonus = max(
            (
                0.25
                for phrase in self._query_phrases(query, semantic_explanation=semantic_explanation)
                if phrase and phrase in haystack.lower()
            ),
            default=0.0,
        )
        score = 0.55 * overlap_score + 0.15 * explanation_score + 0.2 * retrieval_score + phrase_bonus
        return score, len(overlap | explanation_overlap)

    def _get_llm_agent(self):
        if self._llm_agent is not None:
            return self._llm_agent

        from camel.agents import ChatAgent
        from camel.messages import BaseMessage
        from camel.models import ModelFactory
        from camel.types import ModelPlatformType, ModelType, RoleType

        platform = None
        model_type = None
        api_key = None
        if os.getenv("ZHIPU_API_KEY"):
            platform = ModelPlatformType.ZHIPU
            model_type = ModelType.GLM_4_AIR
            api_key = os.getenv("ZHIPU_API_KEY")
        elif os.getenv("OPENAI_API_KEY"):
            platform = ModelPlatformType.OPENAI
            model_type = ModelType.GPT_4O
            api_key = os.getenv("OPENAI_API_KEY")
        elif os.getenv("GOOGLE_API_KEY"):
            platform = ModelPlatformType.GEMINI
            model_type = ModelType.GEMINI_2_0_FLASH
            api_key = os.getenv("GOOGLE_API_KEY")

        if not api_key:
            return None

        model = ModelFactory.create(
            model_platform=platform,
            model_type=model_type,
            api_key=api_key,
        )
        system_message = BaseMessage(
            role_name="Retrieval Judge",
            role_type=RoleType.ASSISTANT,
            meta_dict=None,
            content=(
                "You judge whether a retrieved chunk is relevant to a user question. "
                "Return strict JSON only with keys relevant, score, reason. "
                "relevant must be boolean. score must be 0 to 1."
            ),
        )
        self._llm_agent = ChatAgent(system_message=system_message, model=model)
        return self._llm_agent

    def _judge_doc_with_llm(
        self,
        agent,
        query: str,
        doc: Document,
        semantic_explanation: str | None = None,
    ) -> dict:
        meta = dict(doc.metadata or {})
        prompt = (
            "Question:\n"
            f"{query}\n\n"
            "Semantic explanation (use this to disambiguate meaning):\n"
            f"{semantic_explanation or 'None provided'}\n\n"
            "Chunk metadata:\n"
            f"source={meta.get('source', '')}\n"
            f"section_title={meta.get('section_title', '')}\n\n"
            "Chunk content:\n"
            f"{doc.page_content[:1800]}\n\n"
            "Judge whether this chunk is useful for answering the question.\n"
            "Respond as JSON only, example:\n"
            '{"relevant": true, "score": 0.84, "reason": "mentions digital trade rules directly"}'
        )
        response = agent.step(prompt)
        raw = response.msg.content.strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        payload = json.loads(match.group(0) if match else raw)
        return {
            "relevant": bool(payload.get("relevant")),
            "score": max(0.0, min(1.0, float(payload.get("score", 0.0)))),
            "reason": str(payload.get("reason", ""))[:300],
        }

    @staticmethod
    def _query_phrases(query: str, semantic_explanation: str | None = None) -> list[str]:
        phrases: list[str] = [query.lower().strip()]
        for part in re.split(r"[?,]| and | or ", query.lower()):
            part = part.strip()
            if len(part.split()) >= 2:
                phrases.append(part)
        if semantic_explanation:
            for part in re.split(r"[.;\n]| and | or ", semantic_explanation.lower()):
                part = part.strip()
                if 2 <= len(part.split()) <= 8:
                    phrases.append(part)
        deduped: list[str] = []
        seen: set[str] = set()
        for phrase in phrases:
            if phrase and phrase not in seen:
                seen.add(phrase)
                deduped.append(phrase)
        return deduped
