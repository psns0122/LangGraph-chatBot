from typing import Dict, Any, List

from application.graph.GraphState import GraphState
from application.nodes.SlotExtractNode import internalRegexFallback


TRIP_KEYWORDS = ["출장", "출장비", "출장 수당", "출장수당", "일비", "여비", "숙박비", "교통비", "사이트비"]


def internalHasTripKeyword(text: str) -> bool:
    return any(k in (text or "") for k in TRIP_KEYWORDS)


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

        merged = internalRegexFallback(q, baseSlots, forceTrip=True)
        return {"payrollSlots": merged, "tripIntent": True}
