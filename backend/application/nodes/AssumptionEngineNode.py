import logging
from typing import Dict, Any, List

from application.graph.GraphState import GraphState
from domain.ChatModels import AssumptionScenario

logger = logging.getLogger("AssumptionEngineNode")


def internalIsAssumptionRequest(text: str) -> bool:
    q = (text or "")
    return any(k in q for k in ["그냥", "대충", "모르겠", "몰라", "알아서", "가정"])


class AssumptionEngineNode:
    def run(self, state: GraphState) -> Dict[str, Any]:
        q = state.get("userQuestion", "")
        sessionId = state.get("sessionId", "-")
        payrollSlots = state.get("payrollSlots") or {}
        trip = payrollSlots.get("trip") if isinstance(payrollSlots.get("trip"), dict) else {}
        tripDays = trip.get("days")

        if not internalIsAssumptionRequest(q):
            return {}

        scenarios: List[AssumptionScenario] = []
        if isinstance(tripDays, (int, float)) and int(tripDays) > 0:
            days = int(tripDays)
            nights = max(0, days - 1)
            businessDays = max(1, int(round(days / 7.0 * 5)))
            businessNights = max(0, businessDays - 1)
            scenarios.append(
                AssumptionScenario(
                    name="달력일 기준",
                    days=days,
                    nights=nights,
                    description=f"{days}일 {nights}박 가정",
                )
            )
            scenarios.append(
                AssumptionScenario(
                    name="영업일 기준",
                    days=businessDays,
                    nights=businessNights,
                    description=f"{businessDays}일 {businessNights}박 가정",
                )
            )

        if not scenarios:
            return {}

        logger.info(f"[AssumptionEngineNode] sessionId={sessionId} scenarios={len(scenarios)}")

        return {"assumptionScenarios": [s.model_dump() for s in scenarios]}
