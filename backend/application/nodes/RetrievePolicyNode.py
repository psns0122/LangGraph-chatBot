from typing import Dict, List
from application.graph.GraphState import GraphState
from infrastructure.rag.RagClient import RagClient

ragClient = RagClient()

class RetrievePolicyNode:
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

        context, sources = ragClient.retrieveWithDocFilter(
            question=q,
            selectedFileNames=selectedDocs,
            queryList=mergedQueries,
            k=10
        )

        return {
            "ragContext": context,
            "sources": sources,
        }
