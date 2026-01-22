from typing import Dict
from backend.application.graph.GraphState import GraphState

class RouteNode:
    def run(self, state: GraphState) -> Dict:
        q = (state.get("userQuestion") or "").lower()

        payrollKeywords = [
            "연봉", "세후", "실수령", "월급", "급여", "공제", "4대보험",
            "출장비", "출장", "일비", "식대", "숙박", "교통비"
        ]

        hit = any(k.lower() in q for k in payrollKeywords)

        routeType = "PAYROLL_TRIP" if hit else "RAG_ONLY"
        return {"routeType": routeType}
