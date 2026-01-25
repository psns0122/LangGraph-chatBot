import logging
from typing import Dict, Any, Optional, List

from application.graph.GraphState import GraphState
from domain.ChatModels import AggregatedEstimate

logger = logging.getLogger("AggregateEstimateNode")


class AggregateEstimateNode:
    def run(self, state: GraphState) -> Dict[str, Any]:
        tripCostEstimate = state.get("tripCostEstimate") or {}
        payrollEstimate = state.get("payrollEstimate") or {}
        assumptionScenarios = state.get("assumptionScenarios") or []
        sessionId = state.get("sessionId", "-")
        payrollSlots = state.get("payrollSlots") or {}
        trip = payrollSlots.get("trip") if isinstance(payrollSlots.get("trip"), dict) else {}
        tripDays = trip.get("days")

        dailyRate = tripCostEstimate.get("dailyRateNormal") or tripCostEstimate.get("dailyRateCaution")
        if not isinstance(dailyRate, (int, float)):
            return {"aggregatedEstimate": AggregatedEstimate().model_dump()}

        def internalScenarioDays() -> List[int]:
            daysList = []
            for s in assumptionScenarios:
                try:
                    daysVal = int(s.get("days"))
                    if daysVal > 0:
                        daysList.append(daysVal)
                except Exception:
                    continue
            return daysList

        daysCandidates = internalScenarioDays()
        if not daysCandidates and isinstance(tripDays, (int, float)) and int(tripDays) > 0:
            daysCandidates = [int(tripDays)]
        if not daysCandidates:
            return {"aggregatedEstimate": AggregatedEstimate().model_dump()}

        tripTotals = [int(dailyRate) * int(days) for days in daysCandidates]
        tripMin = min(tripTotals)
        tripMax = max(tripTotals)

        monthlyGross = payrollEstimate.get("monthlyGross")
        netLow = payrollEstimate.get("monthlyNetLow")
        netHigh = payrollEstimate.get("monthlyNetHigh")

        if not isinstance(monthlyGross, (int, float)):
            return {"aggregatedEstimate": AggregatedEstimate().model_dump()}

        grossMin = int(monthlyGross) + tripMin
        grossMax = int(monthlyGross) + tripMax
        aggNetMin: Optional[int] = None
        aggNetMax: Optional[int] = None
        if isinstance(netLow, (int, float)) and isinstance(netHigh, (int, float)):
            aggNetMin = int(netLow) + tripMin
            aggNetMax = int(netHigh) + tripMax

        estimate = AggregatedEstimate(
            grossMin=grossMin,
            grossMax=grossMax,
            netMin=aggNetMin,
            netMax=aggNetMax,
        )

        logger.info(f"[AggregateEstimateNode] sessionId={sessionId} grossMin={grossMin} grossMax={grossMax}")

        return {"aggregatedEstimate": estimate.model_dump()}
