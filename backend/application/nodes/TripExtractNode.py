from typing import Dict, Any

from application.graph.GraphState import GraphState
from application.nodes.SlotExtractNode import internalRegexFallback


class TripExtractNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        baseSlots: Dict[str, Any] = state.get("payrollSlots") or {}

        hasTripIntent = any(k in (q or "") for k in ["출장", "출장비", "일비", "숙박비", "교통비"])

        if not hasTripIntent:
            return {}

        merged = internalRegexFallback(q, baseSlots)
        return {"payrollSlots": merged, "tripIntent": True}
