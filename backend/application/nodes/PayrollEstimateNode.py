import logging
from typing import Dict, Any, Optional

from application.graph.GraphState import GraphState
from domain.ChatModels import PayrollEstimate
from application.nodes.GeneratePayrollStubNode import internalRoundWon

logger = logging.getLogger("PayrollEstimateNode")


class PayrollEstimateNode:
    def run(self, state: GraphState) -> Dict[str, Any]:
        payrollSlots = state.get("payrollSlots") or {}
        sessionId = state.get("sessionId", "-")

        annual: Optional[int] = payrollSlots.get("annualGrossWon")
        monthly: Optional[int] = payrollSlots.get("monthlyGrossWon")
        deductionHint = payrollSlots.get("monthlyDeductionHintWon")

        monthlyGross: Optional[int] = None
        if isinstance(monthly, (int, float)) and monthly and monthly > 50_000:
            monthlyGross = int(monthly)
        elif isinstance(annual, (int, float)) and annual and annual > 5_000_000:
            monthlyGross = int(round(float(annual) / 12.0))

        if not monthlyGross:
            return {"payrollEstimate": PayrollEstimate().model_dump()}

        monthlyGrossR = internalRoundWon(monthlyGross, 1000)
        if isinstance(deductionHint, (int, float)) and 0 < float(deductionHint) < 2_000_000:
            net = internalRoundWon(monthlyGross - float(deductionHint), 1000)
            netLow = net
            netHigh = net
        else:
            netLow = internalRoundWon(monthlyGross * 0.88, 1000)
            netHigh = internalRoundWon(monthlyGross * 0.92, 1000)

        estimate = PayrollEstimate(
            monthlyGross=monthlyGrossR,
            monthlyNetLow=netLow,
            monthlyNetHigh=netHigh,
            deductionHint=int(deductionHint) if isinstance(deductionHint, (int, float)) else None,
        )
        logger.info(f"[PayrollEstimateNode] sessionId={sessionId} monthlyGross={monthlyGrossR}")

        return {"payrollEstimate": estimate.model_dump()}
