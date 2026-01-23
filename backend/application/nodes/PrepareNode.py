from typing import Dict
from application.graph.GraphState import GraphState

class PrepareNode:
    def run(self, state: GraphState) -> Dict:
        userQuestion = state.get("userQuestion", "").strip()
        history = state.get("history", []) or []
        errors = state.get("errors", []) or []

        if not userQuestion:
            errors.append("Empty userQuestion")

        return {
            "userQuestion": userQuestion,
            "history": history,
            "errors": errors,
        }
