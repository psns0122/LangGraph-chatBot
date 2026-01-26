import re
from typing import Dict
from application.graph.GraphState import GraphState


def internalEscapeTildeRanges(text: str) -> str:
    return re.sub(r"(\d)\s*~\s*(\d)", r"\1\\~\2", text)


class FinalizeNode:
    def run(self, state: GraphState) -> Dict:
        draft = state.get("answerDraft", "")
        return {"finalAnswer": internalEscapeTildeRanges(draft)}
