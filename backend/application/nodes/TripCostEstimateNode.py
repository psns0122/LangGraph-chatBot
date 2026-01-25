import logging
import re
from typing import Dict, Any, List, Optional

from application.graph.GraphState import GraphState
from domain.ChatModels import TripCostEstimate

logger = logging.getLogger("TripCostEstimateNode")


def internalFindSpans(context: str, patterns: List[str]) -> List[str]:
    spans: List[str] = []
    for pat in patterns:
        for m in re.finditer(pat, context):
            snippet = context[max(0, m.start() - 20): m.end() + 20].strip()
            if snippet and snippet not in spans:
                spans.append(snippet)
    return spans


class TripCostEstimateNode:
    def run(self, state: GraphState) -> Dict[str, Any]:
        context = (state.get("ragContext") or "").strip()
        sources = state.get("sources") or []
        sessionId = state.get("sessionId", "-")

        payrollSlots = state.get("payrollSlots") or {}
        trip = payrollSlots.get("trip") if isinstance(payrollSlots.get("trip"), dict) else {}
        location = (trip or {}).get("location")

        if not (context and location):
            return {
                "tripCostEstimate": TripCostEstimate(
                    location=location,
                    evidenceOk=False,
                    missingReason="근거 컨텍스트 또는 지역 정보 부족",
                ).model_dump()
            }

        escaped = re.escape(str(location))
        normalMatch = re.search(rf"{escaped}[^\n]*?정상[^\d]*?(\d[\d,]{2,})\s*원", context)
        cautionMatch = re.search(rf"{escaped}[^\n]*?주의[^\d]*?(\d[\d,]{2,})\s*원", context)
        anyMatch = re.search(rf"{escaped}[^\n]*?(\d[\d,]{2,})\s*원", context)

        dailyNormal = int(normalMatch.group(1).replace(",", "")) if normalMatch else None
        dailyCaution = int(cautionMatch.group(1).replace(",", "")) if cautionMatch else None
        if not dailyNormal and anyMatch:
            dailyNormal = int(anyMatch.group(1).replace(",", ""))

        lodgingMatch = re.search(r"숙박비[^\d]*?(\d[\d,]{2,})\s*원", context)
        mealMatch = re.search(r"(식대|중식|석식)[^\d]*?(\d[\d,]{2,})\s*원", context)

        lodgingCap = int(lodgingMatch.group(1).replace(",", "")) if lodgingMatch else None
        mealCap = int(mealMatch.group(2).replace(",", "")) if mealMatch else None

        evidencePatterns = [
            rf"{escaped}[^\n]*?정상[^\n]*?\d[\d,]{2,}\s*원",
            rf"{escaped}[^\n]*?주의[^\n]*?\d[\d,]{2,}\s*원",
            rf"{escaped}[^\n]*?\d[\d,]{2,}\s*원",
            r"숙박비[^\n]*?\d[\d,]{2,}\s*원",
            r"(식대|중식|석식)[^\n]*?\d[\d,]{2,}\s*원",
        ]
        evidenceSpans = internalFindSpans(context, evidencePatterns)
        sourceLabels = []
        for s in sources:
            src = (s.get("source") or "").strip()
            page = s.get("page", None)
            if src:
                label = f"{src} p.{page}" if page is not None else src
                if label not in sourceLabels:
                    sourceLabels.append(label)

        estimate = TripCostEstimate(
            location=location,
            dailyRateNormal=dailyNormal,
            dailyRateCaution=dailyCaution,
            lodgingCap=lodgingCap,
            mealCap=mealCap,
            evidenceSpans=evidenceSpans,
            sources=sourceLabels,
            evidenceOk=bool(dailyNormal or dailyCaution or lodgingCap or mealCap),
            missingReason=None if (dailyNormal or dailyCaution) else "지역 출장 수당 금액을 찾지 못함",
        )

        logger.info(
            f"[TripCostEstimateNode] sessionId={sessionId} location={location} evidenceOk={estimate.evidenceOk}"
        )

        return {"tripCostEstimate": estimate.model_dump()}
