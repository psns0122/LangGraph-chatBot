from typing import Dict
from application.graph.GraphState import GraphState

class FinalizeNode:
    def run(self, state: GraphState) -> Dict:
        draft = state.get("answerDraft", "")
        return {"finalAnswer": draft}
