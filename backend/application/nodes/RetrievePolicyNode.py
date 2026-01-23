from typing import Dict, List, Optional

from application.graph.GraphState import GraphState
from infrastructure.rag.RagClient import RagClient
from infrastructure.AppContainer import appContainer


class RetrievePolicyNode:
    def __init__(self, ragClient: Optional[RagClient] = None) -> None:
        # DI 우선, 없으면 AppContainer 싱글 인스턴스 사용
        self.ragClient = ragClient or appContainer.getRagClient()

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        selectedDocs: List[str] = state.get("selectedDocs") or []
        docQueries = state.get("docQueries") or {}

        # 문서별 쿼리를 합쳐서 검색 품질 올림
        mergedQueries: List[str] = []
        for fn in selectedDocs:
            qs = docQueries.get(fn) or []
            mergedQueries.extend(qs[:5])

        # fallback: 질문 그대로
        if not mergedQueries:
            mergedQueries = [q]

        context, sources = self.ragClient.retrieveWithDocFilter(
            question=q,
            selectedFileNames=selectedDocs,
            queryList=mergedQueries,
            k=10,
        )

        return {
            "ragContext": context,
            "sources": sources,
        }
