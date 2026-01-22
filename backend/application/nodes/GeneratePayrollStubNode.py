from typing import Dict
from backend.application.graph.GraphState import GraphState

class GeneratePayrollStubNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        draft = (
            "(PAYROLL_TRIP stub)\n"
            f"- 질문: {q}\n"
            "- 다음 Slice에서 SlotExtract → TripPolicyLookup → Calculate로 확장할 거야."
        )
        return {"answerDraft": draft}
