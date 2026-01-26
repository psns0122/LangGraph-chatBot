from typing import Dict, Any, List

from application.graph.GraphState import GraphState
from application.nodes.SlotExtractNode import internalRegexFallback
from application.nodes.intent_utils import looks_like_trip_intent


def internalHasTripKeyword(text: str) -> bool:
    return looks_like_trip_intent(text)


def internalHasRecentTripIntent(history: List[Dict[str, str]]) -> bool:
    recent = history[-8:] if len(history) > 8 else history
    for item in recent:
        content = str(item.get("content") or "")
        if internalHasTripKeyword(content):
            return True
    return False


class TripExtractNode:
    def run(self, state: GraphState) -> Dict:
        q = state.get("userQuestion", "")
        history = state.get("history") or []
        baseSlots: Dict[str, Any] = state.get("payrollSlots") or {}

        hasTripIntent = internalHasTripKeyword(q) or internalHasRecentTripIntent(history)

        if not hasTripIntent:
            return {}

        merged = internalRegexFallback(q, baseSlots, forceTrip=True, history=history)
        return {"payrollSlots": merged, "tripIntent": True, "slotsUpdated": True}
