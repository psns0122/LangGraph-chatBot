from typing import Dict
from backend.application.graph.GraphState import GraphState

class GenerateRagStubNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        draft = (
            "(RAG_ONLY stub)\n"
            f"- 질문: {q}\n"
            "- 다음 Slice에서 여기서 RAG 검색 호출(RetrievePolicyNode) 붙일 거야."
        )
        return {"answerDraft": draft}
