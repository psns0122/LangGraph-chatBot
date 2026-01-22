from typing import Dict
from application.graph.GraphState import GraphState
from infrastructure.rag.RagClient import RagClient

# 프로세스 단위 싱글톤(재로드 시 다시 만들어질 수는 있지만, 요청마다 rebuild는 안 함)
ragClient = RagClient()

class RetrievePolicyNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        context, sources = ragClient.retrieve(q, k=5)

        return {
            "ragContext": context,
            "sources": sources,
        }
