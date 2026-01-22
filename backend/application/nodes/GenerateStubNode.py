from typing import Dict
from backend.application.graph.GraphState import GraphState

class GenerateStubNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        h = state.get("history", []) or []
        historySize = len(h)

        draft = (
            f"(langgraph stub) 질문: {q}\n"
            f"- 히스토리 메시지 수: {historySize}\n"
            f"- 다음 Slice에서 여기 자리에 RAG/툴/분기를 붙일 거야."
        )
        return {"answerDraft": draft}
