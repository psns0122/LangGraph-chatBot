from typing import Dict
from application.graph.GraphState import GraphState

class VerifyRagNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        context = (state.get("ragContext") or "").strip()

        expandRound = int(state.get("expandRound") or 0)
        maxRounds = int(state.get("maxExpandRounds") or 2)

        # 근거 자체가 없으면 확장 시도
        if not context:
            if expandRound < maxRounds:
                return {"shouldExpand": True, "expandRound": expandRound + 1}
            return {"shouldExpand": False}

        # 아주 단순하지만 효과 큰 키워드 검증(지금 단계)
        mustKeywords = []
        if any(x in q for x in ["보안", "반출", "영업비밀", "대외비", "극비"]):
            mustKeywords = ["보안", "반출", "영업비밀", "대외비", "극비"]

        if mustKeywords:
            hit = any(k in context for k in mustKeywords)
            if not hit:
                if expandRound < maxRounds:
                    return {"shouldExpand": True, "expandRound": expandRound + 1}
                # 확장 끝났는데도 실패 → 근거 없음 처리
                return {
                    "shouldExpand": False,
                    "ragContext": "",
                    "sources": [],
                }

        return {"shouldExpand": False}
