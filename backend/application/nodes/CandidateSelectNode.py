from typing import Dict, Optional

from application.graph.GraphState import GraphState
from infrastructure.catalog.DocCardStore import DocCardStore
from infrastructure.AppContainer import appContainer


class CandidateSelectNode:
    def __init__(self, cardStore: Optional[DocCardStore] = None) -> None:
        # DI 우선, 없으면 AppContainer 싱글 인스턴스 사용
        self.cardStore = cardStore or appContainer.getCardStore()

    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        expandRound = int(state.get("expandRound") or 0)

        # 라운드마다 후보 폭 확장
        base = 8
        step = 8
        topN = min(40, base + (expandRound * step))

        candidates = self.cardStore.searchCandidates(q, topN=topN)

        return {
            "candidateDocs": candidates,
            "maxExpandRounds": state.get("maxExpandRounds", 2),
        }
