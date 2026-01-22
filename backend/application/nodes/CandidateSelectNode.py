from typing import Dict
import os

from application.graph.GraphState import GraphState
from infrastructure.catalog.DocCardStore import DocCardStore

cardStore = DocCardStore()

class CandidateSelectNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        expandRound = int(state.get("expandRound") or 0)

        # 라운드마다 후보 폭 확장
        base = 8
        step = 8
        topN = min(40, base + (expandRound * step))

        candidates = cardStore.searchCandidates(q, topN=topN)

        print("[CandidateSelectNode] cwd =", os.getcwd())
        print("[CandidateSelectNode] returning candidateDocs =", len(candidates))


        return {
            "candidateDocs": candidates,
            "maxExpandRounds": state.get("maxExpandRounds", 2),
        }
